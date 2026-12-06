"""M3 conformance: masked playbook reads, round-trip safety, reveal, executor no-leak."""

from __future__ import annotations

import json
from typing import Any

import pytest
from django.test import Client
from django.urls import reverse
from rest_framework.test import APIClient

from automation.executor import ActionError, UnsafeURLError, execute, run_http_action
from automation.models import AutomationRun, Playbook
from identity.models import AuditLog, Organisation, User

pytestmark = pytest.mark.django_db

LITERAL = "literal-secret-value-123"
REF_ENV = "M3_API_KEY"


@pytest.fixture
def org(db: None) -> Organisation:
    return Organisation.objects.create(name="M3 Org")


def _user(org: Organisation, login: str, role: str = "analyst") -> User:
    return User.objects.create(
        login=login,
        username=login,
        email=f"{login}@example.net",
        org=org,
        role=role,
        is_active=True,
    )


@pytest.fixture
def analyst(org: Organisation) -> User:
    return _user(org, "m3-analyst")


@pytest.fixture
def admin(org: Organisation) -> User:
    return _user(org, "m3-admin", role="admin")


@pytest.fixture
def superadmin(org: Organisation) -> User:
    return _user(org, "m3-super", role="superAdmin")


@pytest.fixture
def viewer(org: Organisation) -> User:
    return _user(org, "m3-viewer", role="viewer")


def _api(user: User) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _ui(user: User) -> Client:
    client = Client()
    client.force_login(user)
    return client


def _playbook(org: Organisation, config: dict[str, Any], name: str = "m3-playbook") -> Playbook:
    return Playbook.objects.create(
        owner_org=org,
        name=name,
        trigger_event="observable.created",
        is_active=True,
        config=config,
    )


HTTP_CONFIG = {
    "action": "http",
    "url": "https://example.com/lookup",
    "headers": {"Authorization": LITERAL, "X-Custom": "visible"},
}


# ---------------------------------------------------------------------------
# API: masking and round-trip preservation
# ---------------------------------------------------------------------------


def test_api_create_masks_literal_and_flags_rotation(analyst: User) -> None:
    response = _api(analyst).post(
        "/api/v1/playbook",
        {"name": "m3-create", "triggerEvent": "observable.created", "config": HTTP_CONFIG},
        format="json",
    )
    assert response.status_code == 201, response.content
    body = response.json()

    assert body["config"]["headers"]["Authorization"] == "<redacted>"
    assert body["config"]["headers"]["X-Custom"] == "visible"
    assert body["secretsNeedRotation"] is True
    assert LITERAL not in response.content.decode()

    stored = Playbook.objects.get(pk=body["_id"])
    assert stored.config["headers"]["Authorization"] == LITERAL
    assert stored.config["__secretFields"] == ["headers.Authorization"]


def test_api_refs_stay_visible_and_are_not_flagged(analyst: User, monkeypatch: Any) -> None:
    monkeypatch.setenv(REF_ENV, "runtime-value")
    response = _api(analyst).post(
        "/api/v1/playbook",
        {
            "name": "m3-ref",
            "triggerEvent": "observable.created",
            "config": {
                "action": "http",
                "url": "https://example.com/lookup",
                "headers": {"Authorization": "${env:M3_API_KEY}"},
            },
        },
        format="json",
    )
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["config"]["headers"]["Authorization"] == "${env:M3_API_KEY}"
    assert body["secretsNeedRotation"] is False


def test_api_list_and_detail_never_return_raw_literal(analyst: User, org: Organisation) -> None:
    playbook = _playbook(org, HTTP_CONFIG)
    client = _api(analyst)

    for url in ("/api/v1/playbook", f"/api/v1/playbook/{playbook.id}"):
        response = client.get(url)
        assert response.status_code == 200
        assert LITERAL not in response.content.decode()
    assert (
        client.get(f"/api/v1/playbook/{playbook.id}").json()["config"]["headers"]["X-Custom"]
        == "visible"
    )


def test_api_patch_of_a_masked_read_preserves_the_stored_literal(
    analyst: User, org: Organisation
) -> None:
    playbook = _playbook(org, HTTP_CONFIG)
    client = _api(analyst)
    masked = client.get(f"/api/v1/playbook/{playbook.id}").json()["config"]

    response = client.patch(f"/api/v1/playbook/{playbook.id}", {"config": masked}, format="json")
    assert response.status_code == 204, response.content

    playbook.refresh_from_db()
    assert playbook.config["headers"]["Authorization"] == LITERAL


def test_api_invalid_reference_is_rejected_and_not_persisted(
    analyst: User, org: Organisation
) -> None:
    response = _api(analyst).post(
        "/api/v1/playbook",
        {
            "name": "m3-bad-ref",
            "triggerEvent": "observable.created",
            "config": {
                "action": "http",
                "url": "https://example.com",
                "headers": {"Authorization": "${vault:KEY}"},
            },
        },
        format="json",
    )
    assert response.status_code == 400
    assert not Playbook.objects.filter(owner_org=org, name="m3-bad-ref").exists()


def test_api_python_config_cannot_declare_secret_fields(analyst: User, org: Organisation) -> None:
    response = _api(analyst).post(
        "/api/v1/playbook",
        {
            "name": "m3-python-meta",
            "triggerEvent": "observable.created",
            "config": {
                "action": "python",
                "action_path": "enrichment_probe",
                "__secretFields": ["action_path"],
            },
        },
        format="json",
    )
    assert response.status_code == 400
    assert not Playbook.objects.filter(owner_org=org, name="m3-python-meta").exists()


# ---------------------------------------------------------------------------
# UI: masked form/detail, no-op preservation, reveal authz + audit
# ---------------------------------------------------------------------------


def test_ui_edit_and_detail_show_masked_values(admin: User, org: Organisation) -> None:
    playbook = _playbook(org, HTTP_CONFIG)
    client = _ui(admin)

    edit = client.get(reverse("ui-playbook-edit", kwargs={"playbook_id": str(playbook.id)}))
    assert edit.status_code == 200
    content = edit.content.decode()
    assert LITERAL not in content
    assert "Stored secret — leave blank to keep" in content
    assert 'name="secret_fields" value="headers.Authorization"' in content

    detail = client.get(reverse("ui-playbook-detail", kwargs={"playbook_id": str(playbook.id)}))
    assert detail.status_code == 200
    assert LITERAL not in detail.content.decode()
    assert "reveal-secrets-modal" not in detail.content.decode()
    assert "secretsNeedRotation" not in detail.content.decode()


def test_ui_noop_edit_preserves_literal(admin: User, org: Organisation) -> None:
    playbook = _playbook(org, HTTP_CONFIG)
    client = _ui(admin)
    url = reverse("ui-playbook-edit", kwargs={"playbook_id": str(playbook.id)})

    form = {
        "name": playbook.name,
        "description": "",
        "trigger_event": playbook.trigger_event,
        "action": "http",
        "http_method": "GET",
        "timeout_seconds": "10",
        "url": "https://example.com/lookup",
        "header_key_0": "Authorization",
        "header_val_0": "",
        "header_key_1": "X-Custom",
        "header_val_1": "visible",
        "header_count": "2",
        "secret_fields": "headers.Authorization",
        "masked_fields": "headers.Authorization",
        "is_active": "on",
    }
    response = client.post(url, form, follow=True)
    assert response.status_code == 200

    playbook.refresh_from_db()
    assert playbook.config["headers"]["Authorization"] == LITERAL
    assert playbook.config["headers"]["X-Custom"] == "visible"


@pytest.mark.parametrize("role", ["analyst", "admin", "viewer"])
def test_ui_reveal_is_denied_below_superadmin(org: Organisation, role: str) -> None:
    playbook = _playbook(org, HTTP_CONFIG)
    user = _user(org, f"m3-reveal-{role}", role=role)

    response = _ui(user).get(
        reverse("ui-playbook-reveal", kwargs={"playbook_id": str(playbook.id)})
    )
    assert response.status_code == 404
    assert not AuditLog.objects.filter(action="playbook.secret_revealed").exists()


def test_superadmin_reveal_returns_raw_values_with_no_store_and_audits_field_names(
    superadmin: User, org: Organisation
) -> None:
    playbook = _playbook(org, HTTP_CONFIG)
    client = _ui(superadmin)
    url = reverse("ui-playbook-reveal", kwargs={"playbook_id": str(playbook.id)})

    response = client.get(url)
    assert response.status_code == 200
    assert LITERAL in response.content.decode()
    assert response["Cache-Control"] == "no-store"

    audit = AuditLog.objects.get(action="playbook.secret_revealed")
    assert audit.target_type == "Playbook"
    assert audit.target_id == str(playbook.id)
    details = json.dumps(audit.details)
    assert "headers.Authorization" in details
    assert LITERAL not in details

    fragment = client.get(url, HTTP_HX_REQUEST="true")
    assert fragment.status_code == 200
    assert LITERAL in fragment.content.decode()
    assert "<html" not in fragment.content.decode()
    assert AuditLog.objects.filter(action="playbook.secret_revealed").count() == 2


def test_superadmin_reveal_resolves_refs_and_reports_missing_env(
    superadmin: User, org: Organisation, monkeypatch: Any
) -> None:
    playbook = _playbook(
        org,
        {
            "action": "http",
            "url": "https://example.com",
            "headers": {"Authorization": "${env:M3_MISSING_KEY}"},
        },
    )
    monkeypatch.delenv("M3_MISSING_KEY", raising=False)
    response = _ui(superadmin).get(
        reverse("ui-playbook-reveal", kwargs={"playbook_id": str(playbook.id)})
    )
    assert response.status_code == 200
    assert "Not configured in the environment" in response.content.decode()
    assert "headers.Authorization" in response.content.decode()


# ---------------------------------------------------------------------------
# Executor: resolve after interpolation, redact, fail closed
# ---------------------------------------------------------------------------


class _Response:
    status = 200

    def __init__(self, body: bytes) -> None:
        self._body = body

    def read(self, size: int) -> bytes:
        return self._body

    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *exc: object) -> None:
        return None


def test_executor_resolves_header_refs_and_redacts_output(monkeypatch: Any) -> None:
    import urllib.request

    monkeypatch.setenv("EXEC_HEADER_KEY", "runtime-header-secret")
    seen: dict[str, Any] = {}

    def fake_open(self: Any, request: Any, *args: Any, **kwargs: Any) -> _Response:
        seen["headers"] = dict(request.headers)
        return _Response(b"echo runtime-header-secret")

    monkeypatch.setattr(urllib.request.OpenerDirector, "open", fake_open)

    result = run_http_action(
        {
            "action": "http",
            "url": "https://93.184.216.34/lookup",
            "headers": {"Authorization": "${env:EXEC_HEADER_KEY}"},
        },
        {},
    )
    assert result.ok is True
    assert seen["headers"]["Authorization"] == "runtime-header-secret"
    assert "runtime-header-secret" not in result.output_log
    assert "<redacted-secret>" in result.output_log


def test_executor_ssrf_guard_sees_resolved_url(monkeypatch: Any) -> None:
    monkeypatch.setenv("SSRF_PLAYBOOK_URL", "http://169.254.169.254/latest/meta-data")
    with pytest.raises(UnsafeURLError):
        run_http_action({"action": "http", "url": "${env:SSRF_PLAYBOOK_URL}"}, {})


def test_missing_env_fails_the_run_without_leaking(monkeypatch: Any) -> None:
    from automation.tasks import execute_run

    monkeypatch.delenv("RUN_MISSING_KEY", raising=False)
    playbook = Playbook.objects.create(
        owner_org=Organisation.objects.create(name="M3 Run Org"),
        name="m3-missing-env",
        trigger_event="observable.created",
        config={
            "action": "http",
            "url": "https://93.184.216.34/lookup",
            "headers": {"Authorization": "${env:RUN_MISSING_KEY}"},
        },
    )
    from tests.conformance._t1_seed import _case

    case = _case("M3 missing env", org=playbook.owner_org)
    run = AutomationRun.objects.create(
        case=case,
        playbook=playbook,
        playbook_name=playbook.name,
        trigger_event=playbook.trigger_event,
        idempotency_key="m3:missing-env",
    )

    with pytest.raises(ActionError):
        execute(playbook.config, {})

    execute_run(str(run.id))
    run.refresh_from_db()
    assert run.status == "Failed"
    assert "not configured" in run.error
    assert "RUN_MISSING_KEY" not in run.error
    assert "RUN_MISSING_KEY" not in run.output_log
