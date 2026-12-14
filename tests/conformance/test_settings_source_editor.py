"""Mapping editor conformance (AC11-AC14)."""

from __future__ import annotations

import json

import pytest
from django.urls import reverse

from identity.models import AuditLog
from ingest.models import IngestionSource
from tests.conformance.source_mapping_helpers import (
    MAPPING,
    _FeedFixture,
    _mk_org,
    _mk_source,
    _mk_user,
    _post_from_page,
    _table_post,
    _ui_client,
)

pytestmark = pytest.mark.django_db

# --- AC11-AC14: the mapping editor ------------------------------------------


class TestTheTableWritesTheMapping(_FeedFixture):
    """AC11 — the table is a writer: it validates, persists and records what it changed."""

    def test_a_valid_save_stores_v2_and_audits_the_changed_keys(self, feed) -> None:
        org, admin, source = feed
        updated_before = source.updated_at

        response = _ui_client(admin).post(
            self._url(source),
            _table_post(
                title=("$.name\n$.display_name", "str", ""),
                severity=("$.severity", "severity_score", "3"),
            ),
        )

        assert response.status_code == 302, "a successful save is PRG, so a reload cannot re-post"

        source.refresh_from_db()
        assert source.mapping_config == {
            "version": 2,
            "fields": {
                "title": {"paths": ["$.name", "$.display_name"]},
                "severity": {
                    "paths": ["$.severity"],
                    "transform": "severity_score",
                    "default": 3,
                    # Not rendered by the table, so it must not be lost: a hand-tuned score band.
                    "bands": [[80, 4], [0, 2]],
                },
            },
        }
        assert source.updated_at > updated_before

        log = AuditLog.objects.get(action="ingestion_source.updated")
        assert log.target_type == "IngestionSource"
        assert log.target_id == str(source.id)
        assert log.target_org_id == org.pk
        assert log.actor_id == admin.pk
        assert log.details["changed"] == [
            "fields.severity.default",
            "fields.title.paths",
            # The stored config spelled out `"transform": "str"` and the table omits the engine's own
            # default — a real key change, reported even though the rule behaves identically.
            "fields.title.transform",
        ]
        assert "$.name" not in str(log.details), "the audit records keys, never mapping values"

    def test_the_success_message_names_the_rule_count(self, feed) -> None:
        _, admin, source = feed

        response = _ui_client(admin).post(
            self._url(source),
            # A real edit: re-posting the rendered rows would be the AC12 no-op below.
            _table_post(
                title=("$.display_name\n$.name", "str", ""),
                severity=("$.severity", "severity_score", ""),
            ),
            follow=True,
        )

        assert "Mapping saved — 2 rules." in response.content.decode()

    def test_clearing_every_row_says_what_that_means(self, feed) -> None:
        _, admin, source = feed

        response = _ui_client(admin).post(self._url(source), _table_post(), follow=True)

        source.refresh_from_db()
        assert source.mapping_config == {}
        assert "payload literal keys are used" in response.content.decode()

    def test_an_invalid_path_is_a_200_that_echoes_the_input_and_writes_nothing(self, feed) -> None:
        """The reason the rejected save is a render and not a redirect: the operator's own text has to
        come back, or they have to retype a JSONPath to find out it was still wrong."""
        _, admin, source = feed
        updated_before = source.updated_at

        response = _ui_client(admin).post(self._url(source), _table_post(title=("name", "str", "")))
        body = response.content.decode()

        assert response.status_code == 200, "a rejected save must keep the input, not redirect"
        assert "name</textarea>" in body, "the submitted paths must be echoed back"
        assert "must start with $" in body

        source.refresh_from_db()
        assert source.mapping_config == MAPPING
        assert source.updated_at == updated_before
        assert not AuditLog.objects.exists(), (
            "a rejected save must not leave a write or an audit row"
        )

    def test_a_refused_severity_default_is_reported_on_its_row(self, feed) -> None:
        _, admin, source = feed

        response = _ui_client(admin).post(
            self._url(source), _table_post(severity=("$.severity", "severity_int", "High"))
        )

        assert response.status_code == 200
        assert "whole number 1-4" in response.content.decode()
        source.refresh_from_db()
        assert source.mapping_config == MAPPING

    def test_a_legacy_config_is_warned_about_before_it_is_converted(self, feed) -> None:
        """AC11's "announced, never silent" half: the page says what a save will do to a flat config."""
        org, admin, _ = feed
        legacy = _mk_source(
            org, slug="legacy-feed", name="Legacy", mapping_config={"title": "$.name"}
        )

        body = _ui_client(admin).get(self._url(legacy)).content.decode()

        assert "older flat form" in body
        assert "stop being tried" in body

    def test_a_legacy_config_saved_through_the_table_becomes_v2(self, feed) -> None:
        org, admin, _ = feed
        legacy = _mk_source(
            org, slug="legacy2", name="Legacy 2", mapping_config={"title": "$.name"}
        )

        response = _ui_client(admin).post(
            self._url(legacy), _table_post(title=("$.name", "str", ""))
        )

        assert response.status_code == 302
        legacy.refresh_from_db()
        assert legacy.mapping_config == {
            "version": 2,
            "fields": {"title": {"paths": ["$.name"]}},
        }
        log = AuditLog.objects.get(action="ingestion_source.updated")
        assert log.details["changed"] == ["fields", "title", "version"]


class TestTheNoOpSave(_FeedFixture):
    """AC12 — submitting what is already stored must not write, audit or bump `updated_at`."""

    def test_saving_the_rendered_page_unchanged_is_a_no_op(self, feed) -> None:
        _, admin, source = feed
        updated_before = source.updated_at

        response = _ui_client(admin).post(self._url(source), _post_from_page(MAPPING), follow=True)

        assert "No changes to save." in response.content.decode()

        source.refresh_from_db()
        assert source.mapping_config == MAPPING, "the column must not be rewritten"
        assert source.updated_at == updated_before
        assert not AuditLog.objects.exists()

    def test_an_equivalent_spelling_is_still_a_no_op(self, feed) -> None:
        """`{"paths": […], "transform": "str"}` and `{"paths": […"]}` are the same rule to the engine,
        so normalising one into the other is not an edit worth an audit row."""
        _, admin, source = feed
        stored = {"version": 2, "fields": {"title": {"paths": ["$.name"]}}}
        source.mapping_config = stored
        source.save(update_fields=["mapping_config", "updated_at"])
        updated_before = source.updated_at

        response = _ui_client(admin).post(
            self._url(source),
            _table_post(title=("$.name", "str", "")),
            follow=True,
        )

        assert "No changes to save." in response.content.decode()
        source.refresh_from_db()
        assert source.mapping_config == stored
        assert source.updated_at == updated_before
        assert not AuditLog.objects.exists()

    def test_a_real_edit_is_not_swallowed_as_a_no_op(self, feed) -> None:
        """The other half of AC12: the check must not be so eager that it drops a genuine change."""
        _, admin, source = feed

        response = _ui_client(admin).post(
            self._url(source),
            _table_post(
                title=("$.display_name", "str", ""),
                severity=("$.severity", "severity_score", ""),
            ),
        )

        assert response.status_code == 302
        source.refresh_from_db()
        assert source.mapping_config["fields"]["title"] == {"paths": ["$.display_name"]}


class TestTheAdvancedJsonBox(_FeedFixture):
    """AC13 — the escape hatch: the box accepts what the table cannot express, and refuses the rest."""

    def _post(self, source: IngestionSource, text: str):
        return reverse("ui-settings-source-detail", kwargs={"source_id": source.id}), {
            "form": "json",
            "mapping_json": text,
        }

    def test_a_valid_config_is_stored_verbatim(self, feed) -> None:
        _, admin, source = feed
        wanted = {
            "version": 2,
            "fields": {"title": {"paths": ["$.name"], "transform": "str"}},
            "value_maps": {"severity": {"Suspicious": 2}},
        }

        url, data = self._post(source, json.dumps(wanted))
        response = _ui_client(admin).post(url, data)

        assert response.status_code == 302
        source.refresh_from_db()
        assert source.mapping_config == wanted
        log = AuditLog.objects.get(action="ingestion_source.updated")
        assert "value_maps" in log.details["changed"]

    def test_an_empty_object_clears_the_mapping(self, feed) -> None:
        _, admin, source = feed

        url, data = self._post(source, "{}")

        assert _ui_client(admin).post(url, data).status_code == 302
        source.refresh_from_db()
        assert source.mapping_config == {}
        assert AuditLog.objects.get(action="ingestion_source.updated").details["changed"] == [
            "fields",
            "version",
        ]

    def test_an_empty_box_is_refused_rather_than_read_as_clear(self, feed) -> None:
        _, admin, source = feed
        updated_before = source.updated_at

        url, data = self._post(source, "")
        response = _ui_client(admin).post(url, data)

        assert response.status_code == 200
        assert "{} to clear the mapping" in response.content.decode()
        source.refresh_from_db()
        assert source.mapping_config == MAPPING
        assert source.updated_at == updated_before
        assert not AuditLog.objects.exists()

    def test_invalid_json_keeps_the_text_and_names_the_position(self, feed) -> None:
        _, admin, source = feed

        url, data = self._post(source, '{"version": 2,\n "fields": }')
        response = _ui_client(admin).post(url, data)
        body = response.content.decode()

        assert response.status_code == 200
        assert "Not valid JSON" in body and "line 2" in body
        assert "fields&quot;: }" in body, "the pasted text must survive the re-render"
        source.refresh_from_db()
        assert source.mapping_config == MAPPING

    def test_a_rule_level_failure_is_visible_on_the_json_card(self, feed) -> None:
        """A JSON config can fail on one rule; an error the operator cannot see is one they cannot fix,
        so the JSON card renders every message, not only the page-level ones."""
        _, admin, source = feed

        url, data = self._post(source, '{"version": 2, "fields": {"title": {"paths": ["name"]}}}')
        response = _ui_client(admin).post(url, data)

        assert response.status_code == 200
        assert "must start with $" in response.content.decode()
        source.refresh_from_db()
        assert source.mapping_config == MAPPING


class TestTheEditorGatesHoldOnPost(_FeedFixture):
    """AC14 — the write path is gated exactly like the read path (ADR-006 + ADR-009)."""

    def test_an_analyst_cannot_write_the_mapping(self, feed) -> None:
        org, _, source = feed
        analyst = _mk_user("edit-analyst", org, role="analyst")
        updated_before = source.updated_at

        response = _ui_client(analyst).post(
            self._url(source), _table_post(title=("$.name", "str", ""))
        )

        assert response.status_code == 404
        source.refresh_from_db()
        assert source.mapping_config == MAPPING
        assert source.updated_at == updated_before
        assert not AuditLog.objects.exists()

    def test_another_orgs_admin_cannot_write_the_mapping(self, feed) -> None:
        _, _, source = feed
        outsider = _mk_user("edit-outsider", _mk_org("Other Org"), role="admin")

        response = _ui_client(outsider).post(
            self._url(source), _table_post(title=("$.name", "str", ""))
        )

        assert response.status_code == 404
        source.refresh_from_db()
        assert source.mapping_config == MAPPING
        assert not AuditLog.objects.exists()

    def test_a_superadmin_can_write_across_orgs_and_the_row_says_so(self, feed) -> None:
        """ADR-004 Q5: the break-glass path is never silent — the audit carries both organisations."""
        _, _, source = feed
        home = _mk_org("Super Org")
        superadmin = _mk_user("edit-super", home, role="superAdmin")

        response = _ui_client(superadmin).post(
            self._url(source), _table_post(title=("$.name", "str", ""))
        )

        assert response.status_code == 302
        log = AuditLog.objects.get(action="ingestion_source.updated")
        assert log.actor_org_id == home.pk
        assert log.target_org_id == source.organisation_id
