"""Case-template payload rendering."""

from __future__ import annotations

import json
from datetime import timedelta

import pytest
from django.utils import timezone

from alerts.models import Alert
from cases import template_defaults as td
from tests.conformance.case_template_helpers import (
    SENTINEL,
    TOKEN,
    TRUNCATION,
    _mk_alert,
    _mk_case,
    _mk_org,
)
from ui.markdown import render_markdown

# ---------------------------------------------------------------------------
# Rendering helper
# ---------------------------------------------------------------------------


def test_no_token_returns_description_byte_for_byte(db: None) -> None:
    org = _mk_org("Org")
    case = _mk_case(org)
    _mk_alert(org, case=case, raw_payload={"x": 1})

    description = "No token here.\n\nJust prose."
    assert td.render_source_alert_payload(description, case) == description


def test_no_alert_falls_back_without_sentinel(db: None) -> None:
    org = _mk_org("Org")
    case = _mk_case(org)

    rendered = td.render_source_alert_payload(f"Payload: {TOKEN}", case)

    assert "No alert linked to this case yet" in rendered
    assert SENTINEL not in rendered
    assert TRUNCATION not in rendered


def test_token_at_end_appends_one_sentinel_on_its_own_line(db: None) -> None:
    org = _mk_org("Org")
    case = _mk_case(org)
    _mk_alert(org, case=case, raw_payload={"user": "analyst@example.net"})

    rendered = td.render_source_alert_payload(f"Payload: {TOKEN}", case)

    assert '"user": "analyst@example.net"' in rendered
    assert rendered.count(SENTINEL) == 1
    assert rendered.splitlines()[-1] == SENTINEL
    assert td.has_source_payload_sentinel(rendered)


def test_trailing_prose_does_not_render_the_sentinel_visibly(db: None) -> None:
    """Regression for the P0: the sentinel used to be appended inside the token replacement."""
    org = _mk_org("Org")
    case = _mk_case(org)
    _mk_alert(org, case=case, raw_payload={"user": "analyst@example.net"})

    rendered = td.render_source_alert_payload(f"Payload: {TOKEN} trailing words", case)
    html = render_markdown(rendered)

    assert "trailing words" in rendered
    assert rendered.splitlines()[-1] == SENTINEL
    assert "amalthea:source-alert-payload" not in html
    assert "[//]" not in html


def test_token_followed_by_newline_and_prose_keeps_sentinel_last(db: None) -> None:
    org = _mk_org("Org")
    case = _mk_case(org)
    _mk_alert(org, case=case, raw_payload={"x": 1})

    rendered = td.render_source_alert_payload(f"{TOKEN}\n\nAfter the block.", case)

    assert "After the block." in rendered
    assert rendered.splitlines()[-1] == SENTINEL
    assert "amalthea:source-alert-payload" not in render_markdown(rendered)


def test_two_tokens_still_append_only_one_sentinel(db: None) -> None:
    org = _mk_org("Org")
    case = _mk_case(org)
    _mk_alert(org, case=case, raw_payload={"x": 1})

    rendered = td.render_source_alert_payload(f"A {TOKEN} B {TOKEN} C", case)

    assert rendered.count(SENTINEL) == 1
    assert rendered.splitlines()[-1] == SENTINEL


def test_sentinel_detection_requires_an_own_line(db: None) -> None:
    assert td.has_source_payload_sentinel(SENTINEL)
    assert td.has_source_payload_sentinel(f"prefix {SENTINEL} suffix") is False
    assert td.has_source_payload_sentinel(f"`{SENTINEL}`") is False
    assert td.has_source_payload_sentinel("") is False


def test_existing_sentinel_is_not_duplicated(db: None) -> None:
    org = _mk_org("Org")
    case = _mk_case(org)
    _mk_alert(org, case=case, raw_payload={"x": 1})

    rendered = td.render_source_alert_payload(f"{TOKEN}\n\n{SENTINEL}", case)

    assert rendered.count(SENTINEL) == 1


def test_large_payload_is_capped_fenced_and_marked(db: None) -> None:
    org = _mk_org("Org")
    case = _mk_case(org)
    _mk_alert(org, case=case, raw_payload={"x": "a" * 70_000})

    rendered = td.render_source_alert_payload(f"{TOKEN}", case)

    assert TRUNCATION in rendered
    assert rendered.count("```") == 2  # one opening and one closing fence
    assert rendered.splitlines()[-1] == SENTINEL


def test_multibyte_truncation_never_splits_a_character(db: None) -> None:
    text = "abcdé"
    truncated, was_truncated = td._truncate_utf8_bytes(text, 5)

    assert was_truncated is True
    assert truncated == "abcd"
    assert len(truncated.encode("utf-8")) <= 5
    assert "\ufffd" not in truncated


def test_empty_payload_renders_a_closed_fence(db: None) -> None:
    org = _mk_org("Org")
    case = _mk_case(org)
    _mk_alert(org, case=case, raw_payload={})

    rendered = td.render_source_alert_payload(f"{TOKEN}", case)

    assert "```json\n{}\n```" in rendered
    assert rendered.count("```") == 2


def test_earliest_alert_ties_break_on_created_at(db: None) -> None:
    org = _mk_org("Org")
    case = _mk_case(org)
    date = timezone.now()
    first = _mk_alert(org, case=case, ref="first", date=date)
    second = _mk_alert(org, case=case, ref="second", date=date)
    Alert.objects.filter(pk=first.pk).update(created_at=date - timedelta(seconds=1))
    Alert.objects.filter(pk=second.pk).update(created_at=date)

    assert td.earliest_alert_for_case(case) == first


def test_earliest_alert_ignores_cross_org_alerts(db: None) -> None:
    org = _mk_org("Org1")
    other = _mk_org("Org2")
    case = _mk_case(org)
    own = _mk_alert(org, case=case, ref="own", date=timezone.now())
    _mk_alert(other, case=case, ref="other", date=timezone.now() - timedelta(days=1))

    assert td.earliest_alert_for_case(case) == own


def test_format_full_payload_compacts_when_pretty_exceeds_cap(
    db: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    org = _mk_org("Org")
    alert = _mk_alert(org, raw_payload={"a": "x" * 10})
    compact = json.dumps(
        alert.raw_payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True
    )
    pretty = json.dumps(alert.raw_payload, ensure_ascii=False, indent=2, sort_keys=True)
    assert len(compact) < len(pretty)
    monkeypatch.setattr(td, "MAX_FULL_PAYLOAD_BYTES", len(compact))

    assert td.format_full_payload(alert) == compact


def test_format_full_payload_refuses_oversize_compact(
    db: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    org = _mk_org("Org")
    alert = _mk_alert(org, raw_payload={"a": "x" * 100})
    monkeypatch.setattr(td, "MAX_FULL_PAYLOAD_BYTES", 10)

    assert "too large to display" in td.format_full_payload(alert)


def test_format_full_payload_skips_pretty_when_estimate_exceeds_cap(
    db: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """M2: do not allocate a pretty string that a conservative estimate says is too big."""
    org = _mk_org("Org")
    alert = _mk_alert(org, raw_payload={"a": "x" * 50})
    compact = json.dumps(
        alert.raw_payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True
    )
    pretty = json.dumps(alert.raw_payload, ensure_ascii=False, indent=2, sort_keys=True)
    # The cap admits the pretty form, but the 2x estimate does not.
    assert len(compact) < len(pretty)
    assert len(compact) * 2 > len(pretty)
    monkeypatch.setattr(td, "MAX_FULL_PAYLOAD_BYTES", len(pretty))

    assert td.format_full_payload(alert) == compact
