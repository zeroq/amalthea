"""RDAP domain lookup playbook script (ADR-011).

Triggered by ``observable.created`` for a ``domain`` observable, this performs an
HTTPS RDAP lookup and returns a bounded plain-text registration summary. The
result flows through the existing ``AutomationRun.output_log`` feedback loop, so
there is no schema, API, or UI change.

Safety posture (see §26 of the delivery TODO):

* The only hosts contacted are the fixed IANA bootstrap host and the RDAP base
  hosts *published by that bootstrap document*. The observable's value is never
  used as a URL host, so it cannot redirect the request to an internal address.
* HTTPS only, no credentials, no redirects, bounded timeout and response body.
* Every script is deploy-only; this file contains no secret and reads no config.
"""

from __future__ import annotations

import ipaddress
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from typing import Any

from django.core.exceptions import ValidationError

from automation.executor import ActionError, UnsafeURLError, assert_safe_url

NAME = "rdap_domain_lookup"
DESCRIPTION = "Look up a domain's RDAP registration summary (registrar, dates, status)."
TRIGGER_HINT = "observable.created"

#: Public IANA bootstrap document. Fixed; never taken from a playbook or telemetry.
BOOTSTRAP_URL = "https://data.iana.org/rdap/dns.json"
BOOTSTRAP_HOST = "data.iana.org"

TIMEOUT_SECONDS = 10.0
MAX_BODY_BYTES = 512 * 1024
MAX_STATUSES = 6

_LABEL_RE = re.compile(r"^(?!-)[a-z0-9-]{1,63}(?<!-)$")
_MAX_DOMAIN_LEN = 253


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse every redirect; a hop could leave the allowlisted host set."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _urlopen(request: urllib.request.Request, *, timeout: float) -> Any:
    """Indirection so tests can replace the network boundary without touching urllib."""
    return _OPENER.open(request, timeout=timeout)


def _normalize_domain(raw: object) -> str:
    """Return the lowercase IDNA (ASCII) form, or raise ActionError for a non-domain value."""
    name = str(raw or "").strip().lower().rstrip(".")
    if not name:
        raise ActionError("rdap_domain_lookup: no observable value to look up")
    if len(name) > _MAX_DOMAIN_LEN:
        raise ActionError("rdap_domain_lookup: domain is longer than 253 characters")
    if "/" in name or "@" in name or ":" in name or " " in name or "?" in name or "#" in name:
        raise ActionError(f"rdap_domain_lookup: {name!r} is not a bare domain name")

    try:
        ipaddress.ip_address(name)
    except ValueError:
        pass
    else:
        raise ActionError(f"rdap_domain_lookup: {name!r} is an IP address, not a domain")

    labels = name.split(".")
    if len(labels) < 2:
        raise ActionError(f"rdap_domain_lookup: {name!r} is not a registrable domain")
    for label in labels:
        if not _LABEL_RE.match(label):
            raise ActionError(f"rdap_domain_lookup: {name!r} has an invalid label {label!r}")

    try:
        ascii_name = name.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise ActionError(f"rdap_domain_lookup: {name!r} is not a valid IDNA domain") from exc
    return ascii_name


def _http_get_json(url: str, *, allowed_hosts: set[str]) -> Any:
    """Fetch JSON over HTTPS from an allowlisted host, refusing redirects and oversized bodies."""
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme.lower() != "https":
        raise ActionError("rdap_domain_lookup: refusing a non-HTTPS URL")
    if parsed.username or parsed.password:
        raise ActionError("rdap_domain_lookup: refusing a URL carrying credentials")
    host = (parsed.hostname or "").lower()
    if host not in allowed_hosts:
        raise ActionError(f"rdap_domain_lookup: refusing host {host!r}: not in the RDAP allowlist")

    try:
        assert_safe_url(url)
    except UnsafeURLError as exc:
        raise ActionError(f"rdap_domain_lookup: unsafe URL refused for host {host}") from exc

    request = urllib.request.Request(  # noqa: S310 - URL is allowlisted and scheme-checked above.
        url,
        headers={
            "Accept": "application/rdap+json, application/json",
            "User-Agent": "Amalthea-rdap/1.0",
        },
    )
    try:
        with _urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            payload = response.read(MAX_BODY_BYTES + 1)
    except urllib.error.HTTPError as exc:
        if 300 <= exc.code < 400:
            raise ActionError(
                f"rdap_domain_lookup: redirect refused ({exc.code}) from {host}"
            ) from exc
        raise ActionError(
            f"rdap_domain_lookup: RDAP request failed ({exc.code}) from {host}"
        ) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ActionError(f"rdap_domain_lookup: RDAP request failed from {host}: {exc}") from exc

    if len(payload) > MAX_BODY_BYTES:
        raise ActionError(f"rdap_domain_lookup: response exceeded {MAX_BODY_BYTES} bytes")
    try:
        return json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ActionError(f"rdap_domain_lookup: response from {host} was not valid JSON") from exc


def _rdap_bases() -> tuple[dict[str, str], set[str]]:
    """Return ``{tld: base_url}`` and the set of allowlisted HTTPS hosts from the IANA bootstrap."""
    document = _http_get_json(BOOTSTRAP_URL, allowed_hosts={BOOTSTRAP_HOST})
    services = document.get("services") if isinstance(document, dict) else None
    if not isinstance(services, list):
        raise ActionError("rdap_domain_lookup: IANA RDAP bootstrap has no services list")

    by_tld: dict[str, str] = {}
    hosts: set[str] = set()
    for entry in services:
        if not isinstance(entry, list) or len(entry) < 2:
            continue
        tlds, urls = entry[0], entry[1]
        if not isinstance(tlds, list) or not isinstance(urls, list):
            continue
        https_urls = [
            url
            for url in urls
            if isinstance(url, str) and urllib.parse.urlsplit(url).scheme.lower() == "https"
        ]
        if not https_urls:
            continue
        for url in https_urls:
            host = (urllib.parse.urlsplit(url).hostname or "").lower()
            if host:
                hosts.add(host)
        for tld in tlds:
            if isinstance(tld, str) and tld:
                by_tld.setdefault(tld.lower(), https_urls[0])
    if not by_tld or not hosts:
        raise ActionError("rdap_domain_lookup: IANA RDAP bootstrap published no HTTPS services")
    return by_tld, hosts


def _registrar_name(document: dict[str, Any]) -> str:
    entities = document.get("entities")
    if not isinstance(entities, list):
        return ""
    for entity in entities:
        if not isinstance(entity, dict):
            continue
        roles = entity.get("roles")
        if not isinstance(roles, list) or "registrar" not in {str(r).lower() for r in roles}:
            continue
        vcard = entity.get("vcardArray")
        if not isinstance(vcard, list) or len(vcard) < 2 or not isinstance(vcard[1], list):
            continue
        for field in vcard[1]:
            if isinstance(field, list) and len(field) >= 4 and field[0] == "fn":
                return str(field[3]).strip()
    return ""


def _event_date(document: dict[str, Any], action: str) -> str:
    events = document.get("events")
    if not isinstance(events, list):
        return ""
    for event in events:
        if isinstance(event, dict) and str(event.get("eventAction", "")).lower() == action:
            return str(event.get("eventDate") or "")
    return ""


def _age_days(created: str) -> int | None:
    try:
        moment = datetime.fromisoformat(created.replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return max(0, (datetime.now(UTC) - moment).days)


def _checked_at() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _render_summary(domain: str, document: Any) -> tuple[str, dict[str, Any]]:
    if not isinstance(document, dict):
        raise ActionError(f"rdap_domain_lookup: RDAP lookup for {domain} returned no object")
    if document.get("errorCode"):
        detail = document.get("title") or document.get("description") or document["errorCode"]
        raise ActionError(f"rdap_domain_lookup: RDAP lookup for {domain} failed: {detail}")
    if not any(key in document for key in ("objectClassName", "events", "entities", "status")):
        raise ActionError(f"rdap_domain_lookup: RDAP lookup for {domain} returned no usable fields")

    registrar = _registrar_name(document)
    created = _event_date(document, "registration")
    expires = _event_date(document, "expiration")
    age = _age_days(created) if created else None
    statuses = document.get("status")
    status_list = (
        [str(status) for status in statuses[:MAX_STATUSES]] if isinstance(statuses, list) else []
    )

    lines = [
        f"RDAP {domain}",
        f"Registrar: {registrar or 'unknown'}",
        f"Created: {created or 'unknown'}",
    ]
    if age is not None:
        lines.append(f"Age: {age} days")
    lines.append(f"Expires: {expires or 'unknown'}")
    lines.append(f"Status: {', '.join(status_list) or 'unknown'}")

    enrichment = {
        "ok": True,
        "domain": domain,
        "registrar": registrar or None,
        "created": created or None,
        "expires": expires or None,
        "age_days": age,
        "status": status_list,
        "checked_at": _checked_at(),
    }
    return "\n".join(lines), enrichment


def _lookup(domain: str) -> tuple[str, dict[str, Any]]:
    ascii_name = _normalize_domain(domain)
    tld = ascii_name.rsplit(".", 1)[-1]
    bases, hosts = _rdap_bases()
    base = bases.get(tld)
    if not base:
        raise ActionError(f"rdap_domain_lookup: no RDAP service published for .{tld}")

    url = base.rstrip("/") + "/domain/" + urllib.parse.quote(ascii_name, safe="")
    document = _http_get_json(url, allowed_hosts=hosts)
    return _render_summary(ascii_name, document)


def _store_enrichment(
    observable_id: str, payload: dict[str, Any], *, expected_org_id: str = ""
) -> None:
    """Merge this lookup under `enrichment_data["rdap"]` on the triggering observable.

    The id comes from the run, not the playbook, so this cannot target another row. As
    defense-in-depth the row's org must match the playbook's org; a mismatch, a missing row, or a
    deleted row is a no-op rather than a failed run.
    """
    if not observable_id:
        return
    from observables.models import Observable

    try:
        observable = Observable.objects.filter(pk=observable_id).first()
    except (ValidationError, ValueError):
        return
    if observable is None:
        return
    if expected_org_id and str(observable.owner_org_id) != expected_org_id:
        return
    data = dict(observable.enrichment_data or {})
    data["rdap"] = payload
    observable.enrichment_data = data
    observable.save(update_fields=["enrichment_data"])


def run(**values: object) -> str:
    """Entry point. Skips non-domain observables; failures are saved as notes, not raised."""
    kind = str(values.get("observable_type") or "").lower()
    if kind != "domain":
        return (
            f"rdap_domain_lookup: skipped (observable_type={kind or 'unknown'}, expected 'domain')"
        )

    observable_id = str(values.get("observable_id") or "")
    expected_org_id = str(values.get("playbook_org_id") or "")
    domain = str(values.get("observable") or "")
    try:
        summary, enrichment = _lookup(domain)
    except ActionError as exc:
        # Q5: a failed lookup is a note on the observable/timeline, not a failed run. The returned
        # text becomes the `AutomationRun.output_log` and therefore the case-timeline entry.
        _store_enrichment(
            observable_id,
            {
                "ok": False,
                "domain": domain or None,
                "error": str(exc),
                "checked_at": _checked_at(),
            },
            expected_org_id=expected_org_id,
        )
        return f"rdap_domain_lookup: lookup failed for {domain or '(no domain)'}: {exc}"

    _store_enrichment(observable_id, enrichment, expected_org_id=expected_org_id)
    return summary
