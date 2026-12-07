"""§12.12-sort-config — per-source scalar-list order preservation for fuzzy hashes.

Acceptance criteria (from the §12.12 decisions):

* AC-1 (b): rules are per-JSON-path, stored under
  ``mapping_config["canonicalization"]["preserve_scalar_list_paths"]``.
* AC-2 (default): absent/empty config keeps current behavior — scalar lists are
  sorted, so their order does not affect ``payload_ssdeep``.
* AC-3 (backfill): a source whose rules changed must be recomputed with
  ``backfill_alert_ssdeep --source <slug>``; other sources are untouched.
* AC-4 (scope): only alerts created from an ``IngestionSource`` use per-source
  rules. API/imported alerts (no source) always use the default.

Failure modes proven here:
* If preservation is ignored, a reordered scalar list still hashes identically
  (``test_preserve_keeps_order_sensitive_hash`` fails).
* If the default silently preserves, reordering would change the default hash
  (``test_default_sorts_scalar_lists`` / ``..._and_backfill_uses_source_rules``).
* If ``--source`` leaks, a non-target source gets recomputed (fails).
* If invalid paths are accepted at save time, the validator test fails.
"""

from __future__ import annotations

import io

import pytest
from django.core.management import call_command

from alerts.hashing import (
    canonicalize_payload,
    compute_payload_ssdeep,
    is_supported_preserve_path,
    preserve_scalar_list_paths_from_config,
)
from alerts.models import Alert, AlertStatus
from identity.models import Organisation
from ingest.mapping import validate_config
from ingest.models import IngestionSource
from ingest.pipeline import store_ingested_alert

pytestmark = pytest.mark.django_db

PAYLOAD = {
    "title": "Ordered list",
    "summary": "list order is meaningful for this feed",
    "src_ips": ["198.51.100.7", "10.0.0.5", "192.0.2.9"],
}

REORDERED = dict(PAYLOAD, src_ips=list(reversed(PAYLOAD["src_ips"])))

PRESERVE_CONFIG = {
    "version": 2,
    "fields": {},
    "canonicalization": {"preserve_scalar_list_paths": ["$.src_ips"]},
}


def _source(org: Organisation, slug: str, mapping_config: dict) -> IngestionSource:
    return IngestionSource.objects.create(
        organisation=org,
        slug=slug,
        name=slug,
        mapping_config=mapping_config,
    )


def _pre_feature_alert(source: IngestionSource, ref: str, payload: dict) -> Alert:
    status, _ = AlertStatus.objects.get_or_create(value="New", defaults={"stage": "New"})
    return Alert.objects.create(
        title="T",
        description="",
        summary=str(payload.get("summary") or ""),
        type="generic",
        source=source.slug,
        source_ref=ref,
        status=status,
        raw_payload=dict(payload),
        ingestion_source=source,
        owner_org=source.organisation,
        payload_ssdeep="",
    )


# ---------------------------------------------------------------------------
# AC-2 — default sorts scalar lists (existing behavior)
# ---------------------------------------------------------------------------


def test_default_sorts_scalar_lists_and_ignores_order() -> None:
    assert compute_payload_ssdeep("s", PAYLOAD) == compute_payload_ssdeep("s", REORDERED)
    # The canonical text is sorted, so a preserved run is what makes order visible.
    assert '"src_ips":["10.0.0.5","192.0.2.9","198.51.100.7"]' in canonicalize_payload(PAYLOAD)


def test_preserve_config_reader_is_top_level_only() -> None:
    assert preserve_scalar_list_paths_from_config(PRESERVE_CONFIG) == ("$.src_ips",)
    assert preserve_scalar_list_paths_from_config({}) == ()
    assert preserve_scalar_list_paths_from_config(None) == ()
    # A legacy-shaped config still carries the section.
    legacy = {"canonicalization": {"preserve_scalar_list_paths": ["$.src_ips"]}}
    assert preserve_scalar_list_paths_from_config(legacy) == ("$.src_ips",)


# ---------------------------------------------------------------------------
# AC-1 — preserving a path makes order-sensitive list hash order-sensitively
# ---------------------------------------------------------------------------


def test_preserve_keeps_order_sensitive_hash() -> None:
    preserve = ("$.src_ips",)
    a = compute_payload_ssdeep("s", PAYLOAD, preserve_scalar_list_paths=preserve)
    b = compute_payload_ssdeep("s", REORDERED, preserve_scalar_list_paths=preserve)
    # Order now matters: the two hashes differ (while the default hashes matched).
    assert a != ""
    assert b != ""
    assert a != b


def test_preserve_matches_under_matching_path_syntax() -> None:
    # `['key']` and `.key` address the same list.
    preserve = ("$['src_ips']",)
    a = compute_payload_ssdeep("s", PAYLOAD, preserve_scalar_list_paths=preserve)
    b = compute_payload_ssdeep("s", REORDERED, preserve_scalar_list_paths=preserve)
    assert a != b


def test_is_supported_preserve_path_accepts_subset_and_rejects_rest() -> None:
    for ok in ("$.a", "$.a.b", "$['k']", "$[*]", "$.a[*].b", "$.*"):
        assert is_supported_preserve_path(ok), ok
    for bad in ("", "a.b", "$.a..b", "$[0]", "$..a", "src_ips"):
        assert not is_supported_preserve_path(bad), bad


# ---------------------------------------------------------------------------
# Save-time validation (both shapes, top-level only)
# ---------------------------------------------------------------------------


def test_validate_config_accepts_preserve_paths() -> None:
    assert validate_config(PRESERVE_CONFIG) == []
    legacy = {"canonicalization": {"preserve_scalar_list_paths": ["$.src_ips"]}}
    assert validate_config(legacy) == []


def test_validate_config_rejects_bad_preserve_paths() -> None:
    def errors(preserve):
        return validate_config(
            {
                "version": 2,
                "fields": {},
                "canonicalization": {"preserve_scalar_list_paths": preserve},
            }
        )

    assert any("must start with $" in e for e in errors(["src_ips"]))
    assert any("not a supported JSONPath" in e for e in errors(["$.a..b"]))
    assert any("must be a list" in e for e in errors("$.src_ips"))
    assert any("must be a non-empty string" in e for e in errors([""]))


def test_validate_config_rejects_canonicalization_in_submapping() -> None:
    config = {
        "version": 2,
        "fields": {},
        "submappings": {"phish": {"version": 2, "fields": {}}, "k": {}},
    }
    config["submappings"] = {
        "phish": {
            "version": 2,
            "fields": {},
            "canonicalization": {"preserve_scalar_list_paths": ["$.a"]},
        }
    }
    assert any(
        "canonicalization is only allowed at the top level" in e for e in validate_config(config)
    )


# ---------------------------------------------------------------------------
# AC-4 — ingestion-source alerts use the source's rules; API alerts do not
# ---------------------------------------------------------------------------


def test_ingest_uses_source_preserve_rules(default_org: Organisation) -> None:
    source = _source(default_org, "ordered-feed", PRESERVE_CONFIG)
    stored = store_ingested_alert(
        wire_source="ordered-feed",
        alert_type="generic",
        payload=PAYLOAD,
        title="T",
        summary=str(PAYLOAD["summary"]),
        ingestion_source=source,
        owner_org=default_org,
        mapping_config=source.mapping_config,
    )
    expected = compute_payload_ssdeep(
        str(PAYLOAD["summary"]), PAYLOAD, preserve_scalar_list_paths=("$.src_ips",)
    )
    default = compute_payload_ssdeep(str(PAYLOAD["summary"]), PAYLOAD)
    assert stored.alert.payload_ssdeep == expected
    assert stored.alert.payload_ssdeep != default


def test_ingest_without_source_uses_default(default_org: Organisation) -> None:
    stored = store_ingested_alert(
        wire_source="api",
        alert_type="generic",
        payload=PAYLOAD,
        title="T",
        summary=str(PAYLOAD["summary"]),
        owner_org=default_org,
    )
    assert stored.alert.payload_ssdeep == compute_payload_ssdeep(str(PAYLOAD["summary"]), PAYLOAD)


# ---------------------------------------------------------------------------
# AC-3 — --source backfill recomputes only that feed, with its own rules
# ---------------------------------------------------------------------------


def test_backfill_source_recomputes_only_that_source(default_org: Organisation) -> None:
    ordered = _source(default_org, "ordered", PRESERVE_CONFIG)
    plain = _source(default_org, "plain", {"version": 2, "fields": {}})

    ordered_alert = _pre_feature_alert(ordered, "o-1", PAYLOAD)
    plain_alert = _pre_feature_alert(plain, "p-1", PAYLOAD)

    out = io.StringIO()
    call_command("backfill_alert_ssdeep", "--source", ordered.slug, stdout=out, no_color=True)

    ordered_alert.refresh_from_db()
    plain_alert.refresh_from_db()

    assert ordered_alert.payload_ssdeep == compute_payload_ssdeep(
        str(PAYLOAD["summary"]), PAYLOAD, preserve_scalar_list_paths=("$.src_ips",)
    )
    # The other feed was not part of the run and stays unhashed.
    assert plain_alert.payload_ssdeep == ""
    assert "Updated:   1" in out.getvalue()


def test_backfill_source_resolves_uuid(default_org: Organisation) -> None:
    source = _source(default_org, "by-uuid", PRESERVE_CONFIG)
    alert = _pre_feature_alert(source, "u-1", PAYLOAD)

    out = io.StringIO()
    call_command("backfill_alert_ssdeep", "--source", str(source.pk), stdout=out, no_color=True)

    alert.refresh_from_db()
    assert alert.payload_ssdeep != ""


def test_backfill_without_source_honours_each_feeds_rules(default_org: Organisation) -> None:
    ordered = _source(default_org, "ordered2", PRESERVE_CONFIG)
    plain = _source(default_org, "plain2", {"version": 2, "fields": {}})

    ordered_alert = _pre_feature_alert(ordered, "o-2", PAYLOAD)
    plain_alert = _pre_feature_alert(plain, "p-2", PAYLOAD)

    call_command("backfill_alert_ssdeep", stdout=io.StringIO(), no_color=True)

    ordered_alert.refresh_from_db()
    plain_alert.refresh_from_db()

    assert ordered_alert.payload_ssdeep == compute_payload_ssdeep(
        str(PAYLOAD["summary"]), PAYLOAD, preserve_scalar_list_paths=("$.src_ips",)
    )
    assert plain_alert.payload_ssdeep == compute_payload_ssdeep(str(PAYLOAD["summary"]), PAYLOAD)


def test_backfill_unknown_source_errors(default_org: Organisation) -> None:
    from django.core.management.base import CommandError

    with pytest.raises(CommandError):
        call_command("backfill_alert_ssdeep", "--source", "nope", stdout=io.StringIO())
