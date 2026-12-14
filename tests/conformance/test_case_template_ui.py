"""Case-template authoring and application."""

from __future__ import annotations

import re

from django.test import Client
from django.urls import reverse

from cases import template_defaults as td
from cases.models import (
    CaseTemplate,
    Task,
    TimelineEvent,
)
from tests.conformance.case_template_helpers import (
    SENTINEL,
    TOKEN,
    _login,
    _mk_alert,
    _mk_case,
    _mk_org,
    _mk_user,
)

# ---------------------------------------------------------------------------
# Template authoring / application
# ---------------------------------------------------------------------------


def test_ui_create_form_prefills_default_task_and_custom_field(db: None) -> None:
    org = _mk_org("Org")
    user = _mk_user("analyst", org)
    client = Client()
    _login(client, user)

    response = client.get(reverse("ui-case-template-create"))

    assert response.status_code == 200
    assert response.context["form_tasks"] == td.DEFAULT_TEMPLATE_TASKS
    assert response.context["form_custom_fields"] == td.DEFAULT_TEMPLATE_CUSTOM_FIELDS
    assert "Triage/Analysis" in response.content.decode()
    assert "Example Field" in response.content.decode()


_FLAG_LABEL_RE = re.compile(
    r'<label class="check"[^>]*>\s*<input type="checkbox" id="id_flag" name="flag"'
)


def test_ui_template_forms_show_flag_as_important_inline(db: None) -> None:
    """The template flag control reads "Flag as important" and shares one row with its label.

    Regression for PLAN-2026-11-12-case-template-flag-label: the old markup used a bare `Flag`
    label in a `.meta-inline` row, so the text and checkbox did not share a centre line.
    """
    org = _mk_org("Org")
    user = _mk_user("analyst", org)
    client = Client()
    _login(client, user)
    template = CaseTemplate.objects.create(name="blueprint", display_name="Blueprint")

    for url in (
        reverse("ui-case-template-create"),
        reverse("ui-case-template-edit", kwargs={"template_id": str(template.id)}),
    ):
        content = client.get(url).content.decode()
        assert "Flag as important" in content
        # the bare, misaligned label is gone
        assert '<label for="id_flag">Flag</label>' not in content
        # the checkbox is a child of the .check label (one flex row, vertically centred)
        assert _FLAG_LABEL_RE.search(content) is not None, url


def test_ui_template_detail_and_list_name_the_field_important(db: None) -> None:
    """Detail calls it "Flag as important" once (no duplicate "Flags" row); list header is "Important"."""
    org = _mk_org("Org")
    user = _mk_user("analyst", org)
    client = Client()
    _login(client, user)
    template = CaseTemplate.objects.create(name="blueprint", display_name="Blueprint")

    detail = client.get(
        reverse("ui-case-template-detail", kwargs={"template_id": str(template.id)})
    ).content.decode()
    assert "Flag as important" in detail
    assert "<dt>Flag</dt>" not in detail
    assert "<dt>Flags</dt>" not in detail

    listing = client.get(reverse("ui-case-template-list")).content.decode()
    assert ">Important</th>" in listing


def test_ui_create_empty_submission_keeps_defaults(db: None) -> None:
    org = _mk_org("Org")
    user = _mk_user("analyst", org)
    client = Client()
    _login(client, user)

    response = client.post(
        reverse("ui-case-template-create"),
        {
            "name": "defaulted",
            "tasks": "",
            "custom_fields": "",
            "severity": "2",
            "tlp": "2",
            "pap": "2",
        },
    )

    assert response.status_code == 302
    template = CaseTemplate.objects.get(name="defaulted")
    assert template.tasks == td.DEFAULT_TEMPLATE_TASKS
    assert template.custom_fields == td.DEFAULT_TEMPLATE_CUSTOM_FIELDS


def test_api_create_template_does_not_inject_defaults(api) -> None:
    response = api.post(
        "/api/v1/case/template", {"name": "api-explicit", "tasks": []}, format="json"
    )

    assert response.status_code == 201, response.content
    body = response.json()
    assert body["tasks"] == []
    assert body["customFields"] == []


def test_ui_apply_template_renders_payload_and_writes_one_ledger_entry(db: None) -> None:
    org = _mk_org("Org")
    user = _mk_user("analyst", org)
    case = _mk_case(org)
    _mk_alert(org, case=case, raw_payload={"user": "analyst@example.net"})
    template = CaseTemplate.objects.create(
        name="payload-template",
        tasks=[{"title": "Triage/Analysis", "description": f"Payload: {TOKEN} trailing"}],
    )
    client = Client()
    _login(client, user)

    response = client.post(
        reverse("ui-case-apply-template", kwargs={"case_id": case.number}),
        {"template_id": str(template.id)},
    )

    assert response.status_code == 302
    task = Task.objects.get(case=case)
    assert "analyst@example.net" in task.description
    assert task.description.splitlines()[-1] == SENTINEL
    assert TimelineEvent.objects.filter(case=case, kind="template-applied").count() == 1


def test_ui_apply_template_non_uuid_is_404_not_500(db: None) -> None:
    org = _mk_org("Org")
    user = _mk_user("analyst", org)
    case = _mk_case(org)
    client = Client()
    _login(client, user)

    response = client.post(
        reverse("ui-case-apply-template", kwargs={"case_id": case.number}),
        {"template_id": "not-a-uuid"},
    )

    assert response.status_code == 404
