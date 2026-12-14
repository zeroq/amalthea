"""Task detail and full-payload modal."""

from __future__ import annotations

from django.test import Client
from django.urls import reverse

from cases import template_defaults as td
from cases.models import (
    Share,
)
from identity.models import AuditLog
from tests.conformance.case_template_helpers import (
    SENTINEL,
    TOKEN,
    _login,
    _mk_alert,
    _mk_case,
    _mk_org,
    _mk_task,
    _mk_user,
)

# ---------------------------------------------------------------------------
# Task detail + full-payload modal
# ---------------------------------------------------------------------------


def test_task_detail_shows_exactly_one_trigger_when_rendered(db: None) -> None:
    org = _mk_org("Org")
    user = _mk_user("analyst", org)
    case = _mk_case(org)
    _mk_alert(org, case=case, raw_payload={"user": "analyst@example.net"})
    task = _mk_task(case, td.render_source_alert_payload(f"Payload: {TOKEN}", case))
    client = Client()
    _login(client, user)

    response = client.get(reverse("ui-task-detail", kwargs={"task_id": task.id}))

    assert response.status_code == 200
    assert response.context["show_source_payload"] is True
    assert response.context["source_payload_url"] == reverse(
        "ui-task-source-payload", kwargs={"task_id": task.id}
    )
    assert response.content.decode().count(f'data-modal-open="task-source-payload-{task.id}"') == 1


def test_task_detail_hides_trigger_without_sentinel(db: None) -> None:
    org = _mk_org("Org")
    user = _mk_user("analyst", org)
    case = _mk_case(org)
    _mk_alert(org, case=case, raw_payload={"x": 1})
    task = _mk_task(case, "Plain description")
    client = Client()
    _login(client, user)

    response = client.get(reverse("ui-task-detail", kwargs={"task_id": task.id}))

    assert response.status_code == 200
    assert response.context["show_source_payload"] is False
    assert "View full alert payload" not in response.content.decode()


def test_task_edit_removes_sentinel_and_hides_trigger(db: None) -> None:
    org = _mk_org("Org")
    user = _mk_user("analyst", org)
    case = _mk_case(org)
    _mk_alert(org, case=case, raw_payload={"x": 1})
    task = _mk_task(case, td.render_source_alert_payload(f"{TOKEN}", case))
    client = Client()
    _login(client, user)

    response = client.post(
        reverse("ui-case-task-edit", kwargs={"task_id": task.id}),
        {"title": task.title, "status": "Waiting", "description": "clean"},
    )
    assert response.status_code == 302

    task.refresh_from_db()
    assert SENTINEL not in task.description
    assert (
        "View full alert payload"
        not in client.get(reverse("ui-task-detail", kwargs={"task_id": task.id})).content.decode()
    )


def test_task_source_payload_returns_tail_truncated_from_the_excerpt(db: None) -> None:
    org = _mk_org("Org")
    user = _mk_user("analyst", org)
    case = _mk_case(org)
    _mk_alert(
        org,
        case=case,
        raw_payload={"padding": "x" * 70_000, "tail": "TAIL_MARKER"},
    )
    description = td.render_source_alert_payload(f"{TOKEN}", case)
    task = _mk_task(case, description)
    client = Client()
    _login(client, user)

    assert "TAIL_MARKER" not in description
    response = client.get(reverse("ui-task-source-payload", kwargs={"task_id": task.id}))

    assert response.status_code == 200
    assert b"TAIL_MARKER" in response.content


def test_task_source_payload_is_never_cached(db: None) -> None:
    org = _mk_org("Org")
    user = _mk_user("analyst", org)
    case = _mk_case(org)
    _mk_alert(org, case=case, raw_payload={"x": 1})
    task = _mk_task(case, td.render_source_alert_payload(f"{TOKEN}", case))
    client = Client()
    _login(client, user)

    response = client.get(reverse("ui-task-source-payload", kwargs={"task_id": task.id}))

    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    assert "max-age=0" in response["Cache-Control"]


def test_task_source_payload_hides_raw_alert_from_case_sharee(db: None) -> None:
    owner_org = _mk_org("Owner")
    sharee_org = _mk_org("Sharee")
    sharee = _mk_user("sharee", sharee_org)
    case = _mk_case(owner_org)
    _mk_alert(owner_org, case=case, raw_payload={"secret": "alert-only"})
    task = _mk_task(case, td.render_source_alert_payload(f"{TOKEN}", case))
    Share.objects.create(case=case, organisation=sharee_org, permissions={"read": True})
    client = Client()
    _login(client, sharee)

    detail = client.get(reverse("ui-task-detail", kwargs={"task_id": task.id}))
    fragment = client.get(reverse("ui-task-source-payload", kwargs={"task_id": task.id}))

    assert detail.status_code == 200
    assert detail.context["show_source_payload"] is False
    assert "View full alert payload" not in detail.content.decode()
    assert fragment.status_code == 404


def test_task_source_payload_allows_owner_and_superadmin(db: None) -> None:
    owner_org = _mk_org("Owner")
    other_org = _mk_org("Other")
    owner = _mk_user("owner", owner_org)
    superadmin = _mk_user("super", other_org, role="superAdmin")
    case = _mk_case(owner_org)
    _mk_alert(owner_org, case=case, raw_payload={"x": 1})
    task = _mk_task(case, td.render_source_alert_payload(f"{TOKEN}", case))

    owner_client = Client()
    _login(owner_client, owner)
    assert (
        owner_client.get(reverse("ui-task-source-payload", kwargs={"task_id": task.id})).status_code
        == 200
    )

    super_client = Client()
    _login(super_client, superadmin)
    assert (
        super_client.get(reverse("ui-task-source-payload", kwargs={"task_id": task.id})).status_code
        == 200
    )


def test_superadmin_task_reads_write_cross_org_audit_log(db: None) -> None:
    owner_org = _mk_org("Owner")
    other_org = _mk_org("Other")
    owner = _mk_user("owner", owner_org)
    superadmin = _mk_user("super", other_org, role="superAdmin")
    case = _mk_case(owner_org)
    _mk_alert(owner_org, case=case, raw_payload={"x": 1})
    task = _mk_task(case, td.render_source_alert_payload(f"{TOKEN}", case))
    AuditLog.objects.all().delete()

    super_client = Client()
    _login(super_client, superadmin)
    assert (
        super_client.get(reverse("ui-task-detail", kwargs={"task_id": task.id})).status_code == 200
    )

    logs = AuditLog.objects.filter(
        action="cross_org_read", target_type="Task", target_id=str(task.id)
    )
    assert logs.count() == 1
    log = logs.get()
    assert log.actor_id == superadmin.id
    assert log.actor_org_id == other_org.id
    assert log.target_org_id == owner_org.id

    # Same-org reads by the owner must not add audit rows.
    owner_client = Client()
    _login(owner_client, owner)
    assert (
        owner_client.get(reverse("ui-task-detail", kwargs={"task_id": task.id})).status_code == 200
    )
    assert (
        owner_client.get(reverse("ui-task-source-payload", kwargs={"task_id": task.id})).status_code
        == 200
    )
    assert logs.count() == 1

    # The full-payload fragment is a second cross-org read and is audited too.
    assert (
        super_client.get(reverse("ui-task-source-payload", kwargs={"task_id": task.id})).status_code
        == 200
    )
    assert logs.count() == 2


def test_task_source_payload_anonymous_and_post_guards(db: None) -> None:
    org = _mk_org("Org")
    user = _mk_user("analyst", org)
    case = _mk_case(org)
    _mk_alert(org, case=case, raw_payload={"x": 1})
    task = _mk_task(case, td.render_source_alert_payload(f"{TOKEN}", case))

    anonymous = Client()
    assert (
        anonymous.get(reverse("ui-task-source-payload", kwargs={"task_id": task.id})).status_code
        == 302
    )

    client = Client()
    _login(client, user)
    assert (
        client.post(reverse("ui-task-source-payload", kwargs={"task_id": task.id})).status_code
        == 405
    )


def test_payload_script_is_escaped_in_markdown(db: None) -> None:
    org = _mk_org("Org")
    user = _mk_user("analyst", org)
    case = _mk_case(org)
    _mk_alert(org, case=case, raw_payload={"x": "<script>alert(1)</script>"})
    task = _mk_task(case, td.render_source_alert_payload(f"{TOKEN}", case))
    client = Client()
    _login(client, user)

    content = client.get(reverse("ui-task-detail", kwargs={"task_id": task.id})).content.decode()

    assert "<script>alert(1)</script>" not in content
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in content
