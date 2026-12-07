"""Offline conformance tests for the RDAP domain lookup playbook script (§26).

No live network: every HTTP boundary is replaced with a fake, and the
``assert_safe_url`` resolver is stubbed where a real https URL would be dialled.
The tests cover discovery, the observable-type gate, domain validation, the
success summary, structured enrichment, failure notes, and the SSRF/allowlist
guards.
"""

from __future__ import annotations

import urllib.error

import pytest

from automation.executor import ActionError, UnsafeURLError
from automation.scripts import rdap_domain_lookup as rdap
from automation.scripts_loader import discover_scripts, reset_cache, script_names

pytestmark = pytest.mark.django_db

BOOTSTRAP = {
    "services": [
        [["com"], ["https://rdap.example.test/com/v1/"]],
        [["org"], ["http://insecure.example.test/org/"]],
    ]
}

RDAP_OK = {
    "objectClassName": "domain",
    "status": ["client transfer prohibited", "client delete prohibited"],
    "events": [
        {"eventAction": "registration", "eventDate": "1995-08-14T04:00:00Z"},
        {"eventAction": "expiration", "eventDate": "2026-08-13T04:00:00Z"},
    ],
    "entities": [
        {
            "roles": ["registrar"],
            "vcardArray": [
                "vcard",
                [["version", {}, "text", "4.0"], ["fn", {}, "text", "Example Registrar, Inc."]],
            ],
        }
    ],
}


class _Response:
    """Minimal context-manager response for the network-boundary tests."""

    def __init__(self, payload: bytes) -> None:
        self._payload = payload

    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *args: object) -> bool:
        return False

    def read(self, size: int = -1) -> bytes:
        return self._payload[:size] if size and size > 0 else self._payload


@pytest.fixture(autouse=True)
def _fresh_discovery() -> object:
    reset_cache()
    yield
    reset_cache()


@pytest.fixture
def safe_resolver(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stub DNS so a syntactically safe https URL does not leave the process."""
    monkeypatch.setattr(rdap, "assert_safe_url", lambda url: url)


def _fake_http(document: object) -> object:
    def _fake(url: str, *, allowed_hosts: set[str]) -> object:
        return BOOTSTRAP if url == rdap.BOOTSTRAP_URL else document

    return _fake


def test_script_is_discovered() -> None:
    assert "rdap_domain_lookup" in script_names()
    info = discover_scripts()["rdap_domain_lookup"]
    assert info.load_error is None
    assert info.trigger_hint == "observable.created"
    assert callable(info.run)


def test_default_org_seeds_an_inactive_rdap_playbook() -> None:
    from automation.models import Playbook

    playbook = Playbook.objects.get(name="RDAP domain lookup")
    assert playbook.is_active is False, "the seed must start inactive for an operator to enable"
    assert playbook.trigger_event == "observable.created"
    assert playbook.config == {"action": "python", "action_path": "rdap_domain_lookup"}


def test_interpolation_values_include_observable_and_playbook_org(make_observable) -> None:
    """The enrichment write path depends on the run carrying the row UUID and the playbook org."""
    from types import SimpleNamespace

    from automation.tasks import _interpolation_values

    observable = make_observable(data="example.com", data_type="domain")
    run = SimpleNamespace(
        id="00000000-0000-0000-0000-000000000000",
        playbook_name="RDAP domain lookup",
        playbook=SimpleNamespace(owner_org_id=observable.owner_org_id),
        triggered_by_observable_id=observable.id,
        triggered_by_observable=observable,
        case_id=None,
    )

    values = _interpolation_values(run)
    assert values["observable_id"] == str(observable.id)
    assert values["playbook_org_id"] == str(observable.owner_org_id)
    assert values["observable"] == "example.com"
    assert values["observable_type"] == "domain"


def test_non_domain_observable_is_skipped_without_network(
    monkeypatch: pytest.MonkeyPatch, make_observable
) -> None:
    observable = make_observable(data="example.com", data_type="domain")

    def _boom(*args: object, **kwargs: object) -> object:
        raise AssertionError("non-domain observables must not touch the network")

    monkeypatch.setattr(rdap, "_http_get_json", _boom)
    output = rdap.run(
        observable="example.com",
        observable_type="fqdn",
        observable_id=str(observable.id),
    )

    observable.refresh_from_db()
    assert observable.enrichment_data == {}
    assert "skipped" in output
    assert "fqdn" in output


def test_success_summary(monkeypatch: pytest.MonkeyPatch) -> None:
    written: list[tuple[str, dict[str, object]]] = []
    monkeypatch.setattr(
        rdap, "_store_enrichment", lambda oid, payload, **kwargs: written.append((oid, payload))
    )
    monkeypatch.setattr(rdap, "_http_get_json", _fake_http(RDAP_OK))

    output = rdap.run(observable="Example.COM.", observable_type="domain", observable_id="obs-1")

    assert "RDAP example.com" in output
    assert "Registrar: Example Registrar, Inc." in output
    assert "Created: 1995-08-14T04:00:00Z" in output
    assert "Expires: 2026-08-13T04:00:00Z" in output
    assert "Status: client transfer prohibited, client delete prohibited" in output
    assert "Age: " in output and " days" in output

    assert written[0][0] == "obs-1"
    assert written[0][1]["ok"] is True
    assert written[0][1]["registrar"] == "Example Registrar, Inc."


def test_success_writes_structured_enrichment(
    monkeypatch: pytest.MonkeyPatch, make_observable
) -> None:
    observable = make_observable(
        data="example.com", data_type="domain", enrichment_data={"vt": {"score": 0}}
    )
    monkeypatch.setattr(rdap, "_http_get_json", _fake_http(RDAP_OK))

    rdap.run(
        observable="example.com",
        observable_type="domain",
        observable_id=str(observable.id),
        playbook_org_id=str(observable.owner_org_id),
    )

    observable.refresh_from_db()
    data = observable.enrichment_data
    # Existing enrichment is preserved; the RDAP block is merged in.
    assert data["vt"] == {"score": 0}
    assert data["rdap"]["ok"] is True
    assert data["rdap"]["domain"] == "example.com"
    assert data["rdap"]["registrar"] == "Example Registrar, Inc."
    assert data["rdap"]["created"] == "1995-08-14T04:00:00Z"
    assert data["rdap"]["expires"] == "2026-08-13T04:00:00Z"
    assert data["rdap"]["status"] == ["client transfer prohibited", "client delete prohibited"]
    assert data["rdap"]["checked_at"].endswith("Z")


def test_cross_org_observable_is_not_enriched(
    monkeypatch: pytest.MonkeyPatch, make_observable, default_org
) -> None:
    """Defense-in-depth: a run whose observable is in another org must not write to it."""
    from identity.models import Organisation

    other = Organisation.objects.create(name="OtherOrgForRdap")
    observable = make_observable(org=other, data="example.com", data_type="domain")
    monkeypatch.setattr(rdap, "_http_get_json", _fake_http(RDAP_OK))

    output = rdap.run(
        observable="example.com",
        observable_type="domain",
        observable_id=str(observable.id),
        playbook_org_id=str(default_org.id),
    )

    observable.refresh_from_db()
    assert observable.enrichment_data == {}, "a cross-org write must be refused"
    assert "RDAP example.com" in output  # the summary is still returned to the run


def test_failure_saves_note_and_enrichment(
    monkeypatch: pytest.MonkeyPatch, make_observable
) -> None:
    observable = make_observable(data="example.com", data_type="domain")

    def _fake(url: str, *, allowed_hosts: set[str]) -> object:
        if url == rdap.BOOTSTRAP_URL:
            return BOOTSTRAP
        raise ActionError("rdap_domain_lookup: RDAP request failed from rdap.example.test: timeout")

    monkeypatch.setattr(rdap, "_http_get_json", _fake)
    output = rdap.run(
        observable="example.com",
        observable_type="domain",
        observable_id=str(observable.id),
        playbook_org_id=str(observable.owner_org_id),
    )

    observable.refresh_from_db()
    payload = observable.enrichment_data["rdap"]
    assert payload["ok"] is False
    assert "RDAP request failed" in payload["error"]
    assert payload["checked_at"].endswith("Z")
    assert "lookup failed" in output


def test_bootstrap_filters_plain_http_and_allowlists_https_hosts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(rdap, "_http_get_json", lambda *args, **kwargs: BOOTSTRAP)
    bases, hosts = rdap._rdap_bases()

    assert bases == {"com": "https://rdap.example.test/com/v1/"}
    assert "rdap.example.test" in hosts
    assert "insecure.example.test" not in hosts, "plain-HTTP bootstrap entry must not be trusted"


def test_no_rdap_service_for_tld(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rdap, "_http_get_json", lambda *args, **kwargs: BOOTSTRAP)
    with pytest.raises(ActionError, match=r"no RDAP service published for \.net"):
        rdap._lookup("example.net")


def test_malformed_rdap_response_returns_failure_note(monkeypatch: pytest.MonkeyPatch) -> None:
    written: list[dict[str, object]] = []
    monkeypatch.setattr(
        rdap, "_store_enrichment", lambda oid, payload, **kwargs: written.append(payload)
    )
    monkeypatch.setattr(rdap, "_http_get_json", _fake_http({}))

    output = rdap.run(observable="example.com", observable_type="domain")

    assert "lookup failed" in output
    assert "no usable fields" in output
    assert written and written[0]["ok"] is False


def test_non_object_rdap_response_returns_failure_note(monkeypatch: pytest.MonkeyPatch) -> None:
    written: list[dict[str, object]] = []
    monkeypatch.setattr(
        rdap, "_store_enrichment", lambda oid, payload, **kwargs: written.append(payload)
    )
    monkeypatch.setattr(rdap, "_http_get_json", _fake_http(None))

    output = rdap.run(observable="example.com", observable_type="domain")

    assert "lookup failed" in output
    assert "returned no object" in output
    assert written and written[0]["ok"] is False


def test_rdap_error_document_returns_failure_note(monkeypatch: pytest.MonkeyPatch) -> None:
    written: list[dict[str, object]] = []
    monkeypatch.setattr(
        rdap, "_store_enrichment", lambda oid, payload, **kwargs: written.append(payload)
    )
    monkeypatch.setattr(
        rdap, "_http_get_json", _fake_http({"errorCode": 404, "title": "Not Found"})
    )

    output = rdap.run(observable="example.com", observable_type="domain")

    assert "lookup failed" in output
    assert "Not Found" in output
    assert written and written[0]["ok"] is False


def test_network_failure_returns_failure_note(monkeypatch: pytest.MonkeyPatch) -> None:
    written: list[dict[str, object]] = []
    monkeypatch.setattr(
        rdap, "_store_enrichment", lambda oid, payload, **kwargs: written.append(payload)
    )

    def _fake(url: str, *, allowed_hosts: set[str]) -> object:
        if url == rdap.BOOTSTRAP_URL:
            return BOOTSTRAP
        raise ActionError("rdap_domain_lookup: RDAP request failed from rdap.example.test: timeout")

    monkeypatch.setattr(rdap, "_http_get_json", _fake)
    output = rdap.run(observable="example.com", observable_type="domain")

    assert "lookup failed" in output
    assert "RDAP request failed" in output
    assert written and written[0]["ok"] is False


@pytest.mark.parametrize(
    ("value", "needle"),
    [
        ("1.2.3.4", "IP address"),
        ("2001:db8::1", "bare domain"),
        ("example.com/path", "bare domain"),
        ("-bad.com", "invalid label"),
        ("localhost", "registrable"),
        ("", "no observable"),
    ],
)
def test_invalid_domain_values_are_refused(value: str, needle: str) -> None:
    with pytest.raises(ActionError, match=needle):
        rdap._normalize_domain(value)


def test_http_scheme_is_refused(safe_resolver: None) -> None:
    with pytest.raises(ActionError, match="non-HTTPS"):
        rdap._http_get_json("http://data.iana.org/rdap/dns.json", allowed_hosts={"data.iana.org"})


def test_host_outside_allowlist_is_refused(safe_resolver: None) -> None:
    with pytest.raises(ActionError, match="not in the RDAP allowlist"):
        rdap._http_get_json("https://evil.example/x", allowed_hosts={"data.iana.org"})


def test_credentials_in_url_are_refused(safe_resolver: None) -> None:
    # Assembled, not literal: a committed `user:pass@host` string is a secret-scan finding even in a
    # fixture (see tests/unit/test_secret_scan.py for the same convention).
    credential_url = "https://" + "analyst" + ":" + "hunter2" + "@data.iana.org/x"
    with pytest.raises(ActionError, match="credentials"):
        rdap._http_get_json(credential_url, allowed_hosts={"data.iana.org"})


def test_unsafe_url_message_does_not_leak_resolved_address(
    safe_resolver: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The surfaced error names the (public) host, never the resolver's private answer."""

    def _refuse(url: str) -> None:
        raise UnsafeURLError(f"{url} resolves to 10.1.2.3 (private)")

    monkeypatch.setattr(rdap, "assert_safe_url", _refuse)
    with pytest.raises(ActionError) as excinfo:
        rdap._http_get_json("https://data.iana.org/x", allowed_hosts={"data.iana.org"})

    message = str(excinfo.value)
    assert "10.1.2.3" not in message
    assert "resolves to" not in message
    assert "data.iana.org" in message


def test_redirects_are_refused(safe_resolver: None, monkeypatch: pytest.MonkeyPatch) -> None:
    def _fake_open(request: object, *, timeout: float) -> object:
        raise urllib.error.HTTPError(
            "https://data.iana.org/x", 302, "Found", {"Location": "https://evil.example/"}, None
        )

    monkeypatch.setattr(rdap, "_urlopen", _fake_open)
    with pytest.raises(ActionError, match="redirect refused"):
        rdap._http_get_json("https://data.iana.org/x", allowed_hosts={"data.iana.org"})


def test_oversized_response_is_refused(
    safe_resolver: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = b"x" * (rdap.MAX_BODY_BYTES + 1)
    monkeypatch.setattr(rdap, "_urlopen", lambda request, *, timeout: _Response(payload))
    with pytest.raises(ActionError, match="exceeded"):
        rdap._http_get_json("https://data.iana.org/x", allowed_hosts={"data.iana.org"})


def test_invalid_json_response_is_refused(
    safe_resolver: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rdap, "_urlopen", lambda request, *, timeout: _Response(b"not json"))
    with pytest.raises(ActionError, match="not valid JSON"):
        rdap._http_get_json("https://data.iana.org/x", allowed_hosts={"data.iana.org"})
