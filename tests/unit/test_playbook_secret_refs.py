"""M3 unit coverage for playbook secret references (plan T3.1)."""

from __future__ import annotations

import importlib
from types import SimpleNamespace
from typing import Any

import pytest

from automation.executor import ActionError
from automation.secret_refs import (
    MASK,
    SECRET_FIELDS_KEY,
    collect_resolved_secrets,
    get_path,
    has_legacy_literal_secrets,
    is_secret_ref,
    mask_config,
    normalize_secret_fields,
    parse_secret_ref,
    redact_secrets,
    resolve_secret_value,
    secret_field_paths,
    set_path,
    validate_secret_fields,
    with_secret_fields,
)


def test_valid_ref_parses_and_resolves_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VT_API_KEY", "resolved-value")
    assert is_secret_ref("${env:VT_API_KEY}")
    assert parse_secret_ref("${env:VT_API_KEY}") == "VT_API_KEY"
    assert validate_secret_fields({"action": "http", "url": "${env:VT_API_KEY}"}) == {}
    assert resolve_secret_value("${env:VT_API_KEY}", field_name="headers.X") == "resolved-value"
    assert resolve_secret_value("literal", field_name="headers.X") == "literal"


@pytest.mark.parametrize(
    "value",
    ["${vault:VT_KEY}", "${env:lower}", "${env:1BAD}", "${env:}"],
)
def test_invalid_reference_forms_are_refused_at_write_time(value: str) -> None:
    errors = validate_secret_fields(
        {
            "action": "http",
            "url": "https://example.com",
            SECRET_FIELDS_KEY: ["headers.Authorization"],
            "headers": {"Authorization": value},
        }
    )
    assert "headers.Authorization" in errors
    assert "must use ${env:UPPER_SNAKE_VAR}" in errors["headers.Authorization"][0]


def test_a_missing_environment_value_fails_closed_without_leaking(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("MISSING_PLAYBOOK_KEY", raising=False)
    with pytest.raises(ActionError) as excinfo:
        resolve_secret_value("${env:MISSING_PLAYBOOK_KEY}", field_name="headers.Authorization")
    assert "headers.Authorization" in str(excinfo.value)
    assert "MISSING_PLAYBOOK_KEY" not in str(excinfo.value)


def test_masking_keeps_refs_and_unrelated_fields_visible() -> None:
    config = {
        "action": "http",
        "url": "https://example.com/{observable}",
        "headers": {
            "Authorization": "Bearer literal-token",
            "X-Client": "analyst-visible",
            "X-Api-Key": "${env:X_API_KEY}",
        },
    }
    masked = mask_config(config)

    assert masked["url"] == "https://example.com/{observable}"
    assert masked["headers"]["Authorization"] == MASK
    assert masked["headers"]["X-Api-Key"] == "${env:X_API_KEY}"
    assert masked["headers"]["X-Client"] == "analyst-visible"


def test_masking_infers_credential_headers_without_metadata() -> None:
    config = {
        "action": "http",
        "url": "https://example.com",
        "headers": {"authorization": "token", "x-custom": "visible"},
    }
    assert secret_field_paths(config) == ["headers.authorization"]
    assert mask_config(config)["headers"] == {"authorization": MASK, "x-custom": "visible"}


def test_header_names_with_dots_round_trip_through_paths() -> None:
    config = {
        "headers": {"X.Auth.Token": "literal"},
        SECRET_FIELDS_KEY: ["headers.X.Auth.Token"],
    }
    path = "headers.X.Auth.Token"
    assert get_path(config, path) == "literal"
    set_path(config, path, "${env:DOTTED_KEY}")
    assert config["headers"]["X.Auth.Token"] == "${env:DOTTED_KEY}"
    assert mask_config(config)["headers"]["X.Auth.Token"] == "${env:DOTTED_KEY}"


def test_with_secret_fields_records_concrete_paths_and_restores_masks() -> None:
    existing = {
        "action": "http",
        "url": "https://example.com/{observable}",
        "headers": {"Authorization": "Bearer stored", "X-Custom": "value"},
    }
    posted = {
        "action": "http",
        "url": "https://example.com/{observable}",
        "headers": {"Authorization": MASK, "X-Custom": "value"},
    }

    prepared = with_secret_fields(posted, existing=existing)

    assert prepared["headers"]["Authorization"] == "Bearer stored"
    assert prepared[SECRET_FIELDS_KEY] == ["headers.Authorization"]
    assert has_legacy_literal_secrets(prepared)
    assert mask_config(prepared)["headers"]["Authorization"] == MASK


def test_with_secret_fields_drops_stale_metadata() -> None:
    prepared = with_secret_fields(
        {
            "action": "http",
            "url": "https://example.com",
            SECRET_FIELDS_KEY: ["headers.Authorization"],
        }
    )
    assert SECRET_FIELDS_KEY not in prepared


def test_declared_body_and_url_are_masked_even_when_not_inferred() -> None:
    config = {
        "action": "http",
        "url": "https://example.com/secret-path",
        "body": "token=literal",
        SECRET_FIELDS_KEY: ["url", "body"],
    }
    assert secret_field_paths(config) == ["url", "body"]
    masked = mask_config(config)
    assert masked["url"] == MASK
    assert masked["body"] == MASK


def test_normalize_rejects_unsupported_paths() -> None:
    with pytest.raises(ValueError):
        normalize_secret_fields({SECRET_FIELDS_KEY: ["action"]})
    with pytest.raises(ValueError):
        normalize_secret_fields({SECRET_FIELDS_KEY: "headers.Authorization"})


def test_redaction_removes_resolved_values_and_collection_is_env_backed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("REDACT_ME", "super-secret-value")
    config = {
        "action": "http",
        "url": "https://example.com",
        "headers": {"Authorization": "${env:REDACT_ME}"},
    }
    secrets = collect_resolved_secrets(config)
    assert secrets == ["super-secret-value"]
    assert (
        redact_secrets("failed with super-secret-value", secrets) == "failed with <redacted-secret>"
    )


# ---------------------------------------------------------------------------
# Migration 0009: conservative conversion / rotation flagging
# ---------------------------------------------------------------------------


class _FakeQuerySet:
    def __init__(self, rows: list[SimpleNamespace]) -> None:
        self._rows = rows

    def only(self, *fields: str) -> _FakeQuerySet:
        return self

    def iterator(self) -> Any:
        return iter(self._rows)

    def filter(self, pk: Any) -> _FakeQuerySet:
        return _FakeQuerySet([row for row in self._rows if row.pk == pk])

    def update(self, config: dict[str, Any]) -> None:
        for row in self._rows:
            row.config = config


class _FakeApps:
    def __init__(self, rows: list[SimpleNamespace]) -> None:
        self._model = SimpleNamespace(objects=_FakeQuerySet(rows))

    def get_model(self, app_label: str, model_name: str) -> Any:
        return self._model


def _run_migration(config: dict[str, Any]) -> dict[str, Any]:
    migration = importlib.import_module("automation.migrations.0009_playbook_secret_refs")
    row = SimpleNamespace(pk="00000000-0000-0000-0000-000000000001", config=config)
    migration._mark_and_convert(_FakeApps([row]), None)
    return row.config


def test_migration_converts_a_literal_that_matches_exactly_one_env_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MIGRATED_PLAYBOOK_KEY", "literal-value-for-migration")
    config = _run_migration(
        {
            "action": "http",
            "url": "https://example.com",
            "headers": {"Authorization": "literal-value-for-migration"},
        }
    )
    assert config["headers"]["Authorization"] == "${env:MIGRATED_PLAYBOOK_KEY}"
    assert config["__secretFields"] == ["headers.Authorization"]
    assert has_legacy_literal_secrets(config) is False


def test_migration_marks_a_literal_for_rotation_when_env_does_not_match(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setenv("SOME_OTHER_KEY", "a-different-value")
    config = _run_migration(
        {
            "action": "http",
            "url": "https://example.com",
            "headers": {"X-Api-Key": "unmatched-literal-secret"},
        }
    )
    assert config["headers"]["X-Api-Key"] == "unmatched-literal-secret"
    assert config["__secretFields"] == ["headers.X-Api-Key"]
    assert has_legacy_literal_secrets(config) is True
    assert "unmatched-literal-secret" not in caplog.text


def test_migration_marks_high_confidence_token_in_body_without_guessing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GH_TOKEN", raising=False)
    token = "ghp_" + "a" * 30
    config = _run_migration(
        {"action": "http", "url": "https://example.com", "body": f'{{"token": "{token}"}}'}
    )
    assert config["body"] == f'{{"token": "{token}"}}'
    assert config["__secretFields"] == ["body"]


def test_migration_keeps_already_declared_references(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALREADY_REF_KEY", "x" * 24)
    config = _run_migration(
        {
            "action": "http",
            "url": "https://example.com",
            "headers": {"Authorization": "${env:ALREADY_REF_KEY}"},
        }
    )
    assert config["headers"]["Authorization"] == "${env:ALREADY_REF_KEY}"
    assert config["__secretFields"] == ["headers.Authorization"]
