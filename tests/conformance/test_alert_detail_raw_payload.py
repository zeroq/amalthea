"""§16.6 — alert detail raw-payload empty-state edge.

Decision: an alert whose stored ``raw_payload`` is empty/falsy (the model
default ``{}``) is treated as "no raw payload captured" rather than rendered as a
meaningless ``{}`` JSON object. A non-empty payload still renders as pretty-printed JSON.
"""

from __future__ import annotations

import pytest
from django.test import Client
from django.urls import reverse

from alerts.models import Alert, AlertStatus
from identity.models import Organisation, User

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Empty Payload Org")


@pytest.fixture
def user(org: Organisation) -> User:
    return User.objects.create(
        login="raw-empty-analyst",
        username="raw-empty-analyst",
        email="raw-empty@example.net",
        org=org,
        is_active=True,
    )


@pytest.fixture
def client_logged(user: User) -> Client:
    c = Client()
    c.force_login(user)
    return c


def _status() -> AlertStatus:
    status, _ = AlertStatus.objects.get_or_create(
        value="New", defaults={"stage": "New", "order": 0}
    )
    return status


def _make_alert(org: Organisation, *, ref: str, payload) -> Alert:
    return Alert.objects.create(
        title="Payload edge",
        source="mock",
        source_ref=ref,
        status=_status(),
        owner_org=org,
        raw_payload=payload,
    )


def _raw_panel(body: str) -> str:
    # Narrow to the raw-data tabpanel (ends before the post-panel modals/scripts).
    start = body.index('id="panel-raw-data"')
    tail = body[start:]
    for marker in ('id="alert-close-modal"', 'id="alert-tag-add-modal"', '<script src="'):
        idx = tail.find(marker)
        if idx != -1:
            return tail[:idx]
    return tail


def test_empty_default_payload_shows_empty_state(client_logged: Client, org: Organisation) -> None:
    alert = _make_alert(org, ref="ep-empty", payload={})
    response = client_logged.get(reverse("ui-alert-detail", kwargs={"alert_id": alert.id}))
    assert response.status_code == 200
    body = response.content.decode()

    panel = _raw_panel(body)
    assert "No raw payload captured." in panel
    assert "<pre" not in panel


def test_non_empty_payload_renders_pretty_json(client_logged: Client, org: Organisation) -> None:
    alert = _make_alert(org, ref="ep-nonempty", payload={"event": "mailbox.rule.created"})
    response = client_logged.get(reverse("ui-alert-detail", kwargs={"alert_id": alert.id}))
    assert response.status_code == 200
    body = response.content.decode()

    panel = _raw_panel(body)
    assert "No raw payload captured." not in panel
    assert '<pre class="body mono">' in panel
    assert "mailbox.rule.created" in panel
