"""Shared helpers for case-template conformance tests."""

from __future__ import annotations

from django.test import Client

from alerts.models import Alert, AlertStatus
from cases import template_defaults as td
from cases.models import Case, CaseStatus, Task
from identity.models import Organisation, User

TOKEN = td.SOURCE_ALERT_PAYLOAD_TOKEN
SENTINEL = td.SOURCE_ALERT_PAYLOAD_SENTINEL
TRUNCATION = td.SOURCE_ALERT_PAYLOAD_TRUNCATION_MARKER


def _mk_org(name: str) -> Organisation:
    return Organisation.objects.create(name=name)


def _mk_user(login: str, org: Organisation, role: str = "analyst") -> User:
    return User.objects.create_user(
        username=login,
        login=login,
        password="hunter2-correct",
        email=f"{login}@example.net",
        org=org,
        role=role,
        is_active=True,
    )


def _mk_case(org: Organisation, title: str = "Case") -> Case:
    status = CaseStatus.objects.get_or_create(value="New", defaults={"stage": "New", "order": 1})[0]
    return Case.objects.create(title=title, status=status, owner_org=org)


def _mk_alert(
    org: Organisation,
    *,
    case: Case | None = None,
    ref: str = "ref-1",
    raw_payload: dict | None = None,
    date=None,
) -> Alert:
    status = AlertStatus.objects.get_or_create(value="New", defaults={"stage": "New", "order": 1})[
        0
    ]
    return Alert.objects.create(
        type="test",
        source="test-source",
        source_ref=ref,
        title=f"Alert {ref}",
        status=status,
        owner_org=org,
        case=case,
        raw_payload=raw_payload or {},
        **({"date": date} if date is not None else {}),
    )


def _mk_task(case: Case, description: str, title: str = "Task") -> Task:
    return Task.objects.create(case=case, title=title, description=description)


def _login(client: Client, user: User) -> None:
    client.force_login(user)
