"""Context builders for the case-detail view.

The case page is a large read model: tabs, bounded rails, modal choices, observable
provenance and suggestion groups. Keeping the queries here leaves the view focused on
access control and rendering, without changing any of the established ordering or caps.
"""

from __future__ import annotations

import uuid
from typing import Any

from django.http import HttpRequest
from django.urls import reverse

from automation.models import AutomationRun
from cases.models import TTP, Case, CaseObservable, CaseStatus, Tag
from core import taxonomy_read
from core.enums import (
    PAP_CHOICES,
    SEVERITY_CHOICES,
    TASK_STATUS_CHOICES,
    TLP_CHOICES,
)
from identity.models import AuditLog, User
from identity.scoping import (
    case_visible_q,
    is_admin,
    org_q,
    resolve_case,
)
from mcp_server.models import McpActionProposal
from observables.models import ObservableType, RejectedObservable
from observables.picker import OBSERVABLE_PICKER_LIMIT, observable_picker_queryset
from ui.case_custom_fields import case_custom_field_rows
from ui.pagination import PICKER_PAGE_SIZE, RAIL_CAP

from .common import CASE_TABS


def _tab_state(
    request: HttpRequest, case: Case
) -> tuple[list[dict[str, Any]], str, list[dict[str, Any]]]:
    """Return the visible tab list, the validated active tab, and custom-field rows."""
    custom_field_rows = case_custom_field_rows(case)
    tabs = [{"slug": slug, "label": label, "count": None} for slug, label in CASE_TABS]
    if not custom_field_rows:
        tabs = [tab for tab in tabs if tab["slug"] != "custom"]

    active_tab = request.GET.get("tab")
    if active_tab not in {tab["slug"] for tab in tabs}:
        active_tab = "general"
    return tabs, active_tab, custom_field_rows


def _case_querysets(case: Case) -> dict[str, Any]:
    """Build every case-detail queryset once, with the view's existing ordering."""
    return {
        "alerts": case.alerts.select_related("status", "ingestion_source").order_by("-date"),
        "tasks": case.tasks.select_related("assignee").order_by("order", "created_at"),
        "observables": case.case_observables.select_related("observable__data_type").order_by(
            "-created_at"
        ),
        "attachments": case.attachments.select_related("created_by").order_by("-created_at"),
        # Comments tab = the analyst view: notes only, rendered once and not streamed.
        # Audit tab = the full ledger, newest-first, and the list `live.js` owns the socket for.
        "comments": case.timeline_events.filter(kind="comment")
        .select_related("actor")
        .order_by("date", "id"),
        "timeline": case.timeline_events.select_related("actor").order_by("-date", "-id"),
        "audit_logs": AuditLog.objects.filter(target_type="Case", target_id=str(case.id)).order_by(
            "-created_at"
        ),
        "pages": case.pages.select_related("created_by", "updated_by").order_by(
            "-created_at", "-order"
        ),
        "runs": AutomationRun.objects.filter(case=case)
        .select_related("playbook", "triggered_by_observable")
        .order_by("-created_at"),
        "procedures": case.procedures.select_related("ttp").order_by("occur_date", "id"),
        # TTPs: global vocabulary (not a log) — cap head-first in display order (D1/D5).
        "ttps": TTP.objects.order_by("name"),
    }


def _apply_tab_counts(
    tabs: list[dict[str, Any]],
    querysets: dict[str, Any],
    custom_field_rows: list[dict[str, Any]],
    procedures_count: int,
) -> None:
    """Inject the counts shown on tabs that have them."""
    counts = {
        "alerts": querysets["alerts"].count(),
        "tasks": querysets["tasks"].count(),
        "observables": querysets["observables"].count(),
        "attachments": querysets["attachments"].count(),
        "ttp": procedures_count,
        # Counts exactly what the Comments panel lists: analyst notes.
        "comments": querysets["comments"].count(),
        "custom": len(custom_field_rows),
    }
    for tab in tabs:
        if tab["slug"] in counts:
            tab["count"] = counts[tab["slug"]]


def _rail_items(querysets: dict[str, Any]) -> dict[str, Any]:
    """Return every capped rail and its honest total.

    Chronological rails are capped to the newest RAIL_CAP rows and then put back
    into display order. TTPs are a vocabulary and are capped head-first.
    """
    alerts_total = querysets["alerts"].count()
    alerts = list(querysets["alerts"][:RAIL_CAP])

    tasks_total = querysets["tasks"].count()
    tasks = list(querysets["tasks"].order_by("-order", "-created_at")[:RAIL_CAP])[::-1]

    observables_total = querysets["observables"].count()
    observables = list(querysets["observables"][:RAIL_CAP])

    attachments_total = querysets["attachments"].count()
    attachments = list(querysets["attachments"][:RAIL_CAP])

    comments_total = querysets["comments"].count()
    comments = list(querysets["comments"].order_by("-date", "-id")[:RAIL_CAP])[::-1]

    timeline_total = querysets["timeline"].count()
    timeline = list(querysets["timeline"][:RAIL_CAP])

    audit_logs_total = querysets["audit_logs"].count()
    audit_logs = list(querysets["audit_logs"][:RAIL_CAP])

    pages_total = querysets["pages"].count()
    pages = list(querysets["pages"][:RAIL_CAP])

    runs_total = querysets["runs"].count()
    runs = list(querysets["runs"][:RAIL_CAP])

    procedures_total = querysets["procedures"].count()
    procedures = list(querysets["procedures"].order_by("-occur_date", "-id")[:RAIL_CAP])[::-1]

    ttps_total = querysets["ttps"].count()
    ttps = list(querysets["ttps"][:RAIL_CAP])

    return {
        "alerts": alerts,
        "alerts_total": alerts_total,
        "tasks": tasks,
        "tasks_total": tasks_total,
        "observables": observables,
        "observables_total": observables_total,
        "attachments": attachments,
        "attachments_total": attachments_total,
        "comments": comments,
        "comments_total": comments_total,
        "timeline": timeline,
        "timeline_total": timeline_total,
        "audit_logs": audit_logs,
        "audit_logs_total": audit_logs_total,
        "pages": pages,
        "pages_total": pages_total,
        "runs": runs,
        "runs_total": runs_total,
        "procedures": procedures,
        "procedures_total": procedures_total,
        "ttps": ttps,
        "ttps_total": ttps_total,
    }


def _observable_links(
    request: HttpRequest, observables: list[Any]
) -> dict[str, dict[uuid.UUID, dict]]:
    """Build the "Seen in" and alert-provenance lookup tables for rendered observables."""
    observable_ids = [link.observable_id for link in observables]

    # Scoped through case_visible_q so a share/cross-org link can never leak a case
    # number/title. `case_visible_q` describes Case fields, so it is applied via
    # `case__in=Case.objects.filter(...)`, not directly to CaseObservable.
    seen_links = (
        CaseObservable.objects.filter(observable_id__in=observable_ids)
        .filter(case__in=Case.objects.filter(case_visible_q(request.user)))
        .select_related("case__status")
        .order_by("-case__start_date")
    )
    linked_cases_by_observable: dict[uuid.UUID, dict] = {}
    for cl in seen_links:
        bucket = linked_cases_by_observable.setdefault(cl.observable_id, {"cases": [], "total": 0})
        bucket["total"] += 1
        if len(bucket["cases"]) < RAIL_CAP:
            bucket["cases"].append(
                {
                    "number": cl.case.number,
                    "title": cl.case.title,
                    # `Case.status` is an FK to `CaseStatus` with no `choices`, so there is
                    # no auto-generated `get_status_display`; the label lives on the row.
                    "status": cl.case.status.value,
                    "severity": cl.case.severity,
                }
            )

    # Alert provenance for observables: map observable_id -> {latest_alert, other_count, alerts[]}
    from alerts.models import AlertObservable

    alert_obs_links = (
        AlertObservable.objects.filter(observable_id__in=observable_ids)
        .select_related("alert")
        .order_by("observable_id", "-alert__created_at")
    )
    alert_provenance_by_observable: dict[uuid.UUID, dict] = {}
    for ao in alert_obs_links:
        bucket = alert_provenance_by_observable.setdefault(ao.observable_id, {"alerts": []})
        bucket["alerts"].append(ao.alert)
    for bucket in alert_provenance_by_observable.values():
        alerts_list = bucket["alerts"]
        bucket["latest_alert"] = alerts_list[0] if alerts_list else None
        bucket["other_count"] = len(alerts_list) - 1 if len(alerts_list) > 1 else 0

    return {
        "linked_cases_by_observable": linked_cases_by_observable,
        "alert_provenance_by_observable": alert_provenance_by_observable,
    }


def _suggestions_context(case: Case) -> dict[str, Any]:
    """Return the P6 suggestion groups and their totals."""
    suggestions_qs = case.suggestions.select_related(
        "data_type", "source_alert", "observable__data_type"
    ).order_by("-created_at")
    suggestions_proposed = list(suggestions_qs.filter(status="proposed", filtered_out=False))
    suggestions_accepted = list(suggestions_qs.filter(status="accepted"))
    suggestions_rejected = list(suggestions_qs.filter(status="rejected"))
    suggestions_ignored = list(suggestions_qs.filter(status="ignored"))
    # Disjoint from the status sections: a filtered suggestion later accepted belongs
    # under "Accepted", not also under "Filtered out".
    suggestions_filtered = list(suggestions_qs.filter(status="proposed", filtered_out=True))

    return {
        "suggestions_total": suggestions_qs.count(),
        "suggestions_proposed": suggestions_proposed,
        "suggestions_accepted": suggestions_accepted,
        "suggestions_rejected": suggestions_rejected,
        "suggestions_ignored": suggestions_ignored,
        "suggestions_filtered": suggestions_filtered,
        "suggestions_filtered_total": len(suggestions_filtered),
    }


def _edit_context(request: HttpRequest, case: Case, active_tab: str) -> dict[str, Any]:
    """Build the edit-case modal's values and option lists."""
    # The edit-case modal renders the same control set as the standalone edit page,
    # so it needs the same context. Derived from `case` because this is a read view.
    case_edit_form_values = {
        "title": case.title,
        "description": case.description,
        "summary": case.summary,
        "severity": str(case.severity),
        "tlp": str(case.tlp),
        "pap": str(case.pap),
        "flag": "on" if case.flag else "",
        "status": case.status.value if case.status_id else "",
        "assignee": case.assignee.login if case.assignee_id else "",
        "tags": ", ".join(case.tags.values_list("name", flat=True)),
        "scope": case.scope,
        "case_type": case.case_type,
        "data_classification": case.data_classification,
        "phase": case.phase,
    }

    case_status_options = list(CaseStatus.objects.filter(hidden=False).order_by("order", "value"))
    # Closed-stage statuses stay out: closing needs the verdict/comment dialog.
    case_status_control_options = [
        status for status in case_status_options if status.stage != "Closed"
    ]

    task_assignees = User.objects.filter(org_q("org", request.user), is_active=True).order_by(
        "login"
    )

    return {
        "form_values": case_edit_form_values,
        "severity_choices": SEVERITY_CHOICES,
        "tlp_choices": TLP_CHOICES,
        "pap_choices": PAP_CHOICES,
        "scope_choices": taxonomy_read.choices(
            taxonomy_read.CATEGORY_CASE_SCOPE, include_hidden=False
        ),
        "case_type_choices": taxonomy_read.choices(
            taxonomy_read.CATEGORY_CASE_TYPE, include_hidden=False
        ),
        "data_classification_choices": taxonomy_read.choices(
            taxonomy_read.CATEGORY_DATA_CLASSIFICATION, include_hidden=False
        ),
        "phase_choices": taxonomy_read.choices(
            taxonomy_read.CATEGORY_CASE_PHASE, include_hidden=False
        ),
        "can_classify": is_admin(request.user),
        "case_status_options": case_status_options,
        "status_choices": case_status_options,
        "case_status_control_options": case_status_control_options,
        "assignees": User.objects.filter(org_q("org", request.user), is_active=True).order_by(
            "login"
        )[:PICKER_PAGE_SIZE],
        "case_edit_extra_fields": {"tab": active_tab},
        "inline_edit_fields": _inline_edit_fields(case),
        "task_assignees": task_assignees,
        "task_status_options": TASK_STATUS_CHOICES,
    }


def _observable_modal_context() -> dict[str, Any]:
    return {
        "data_type_options": ObservableType.objects.order_by("name"),
        "observable_tlp_choices": [choice for choice in TLP_CHOICES if choice[0] <= 3],
        "rejection_reason_choices": RejectedObservable.REJECTED_REASON_CHOICES,
    }


def _link_context(case: Case) -> dict[str, Any]:
    return {
        "case_procedure_create_url": reverse(
            "ui-case-procedure-create", kwargs={"case_id": case.number}
        ),
        "procedure_create_extra_fields": {"tab": "ttp"},
        "case_field_edit_url": reverse("ui-case-field-edit", kwargs={"case_id": case.number}),
        "case_close_url": reverse("ui-case-close", kwargs={"case_id": case.number}),
        "case_tag_add_url": reverse("ui-case-tag-add", kwargs={"case_id": case.number}),
        "case_custom_field_edit_url": reverse(
            "ui-case-custom-field-edit", kwargs={"case_id": case.number}
        ),
    }


def _containment_context(case: Case) -> dict[str, Any]:
    return {
        "containment_action_choices": taxonomy_read.choices(
            taxonomy_read.CATEGORY_CONTAINMENT_ACTIONS
        ),
        "containment_selected_codes": list(
            case.containment_actions.order_by("order", "code").values_list("code", flat=True)
        ),
        "containment_other_text": (
            case.containment_action_links.filter(
                term__code=taxonomy_read.CONTAINMENT_ACTION_OTHER_CODE
            )
            .values_list("other_text", flat=True)
            .first()
            or ""
        ),
        "verdict_choices": taxonomy_read.choices(taxonomy_read.CATEGORY_CASE_VERDICT),
        "closing_verdict_choices": taxonomy_read.closing_verdict_choices(),
    }


def _tag_context(case: Case) -> dict[str, Any]:
    """Cap the add-tag picker and detect truncation with one extra row."""
    available_tag_choices = list(
        Tag.objects.exclude(id__in=case.tags.values_list("id", flat=True)).order_by("name")[
            : PICKER_PAGE_SIZE + 1
        ]
    )
    return {
        "available_tags": available_tag_choices[:PICKER_PAGE_SIZE],
        "available_tags_truncated": len(available_tag_choices) > PICKER_PAGE_SIZE,
    }


def _proposal_context(request: HttpRequest, case: Case) -> dict[str, Any]:
    """Surface pending MCP proposals targeting this case, org-scoped."""
    user_org_id = getattr(request.user, "org_id", None)
    proposals_pending = 0
    if user_org_id is not None:
        proposals_pending = McpActionProposal.objects.filter(
            organisation_id=user_org_id,
            target_type="case",
            target_id=str(case.id),
            status="pending",
        ).count()
    return {"proposals_pending": proposals_pending}


def _picker_context(request: HttpRequest, case: Case, case_id: str) -> dict[str, Any]:
    """Build the "Add existing" observable picker context for case writers."""
    # Do not use `is_owner` alone: it is true for an owner-org viewer, who must not
    # see the catalog. `resolve_case(write=True)` applies the viewer deny first.
    can_write = resolve_case(request.user, case_id, write=True) is not None
    available_observables = None
    has_more = False
    if can_write:
        rows = list(
            observable_picker_queryset(case, query="", type_name="")[: OBSERVABLE_PICKER_LIMIT + 1]
        )
        has_more = len(rows) > OBSERVABLE_PICKER_LIMIT
        available_observables = rows[:OBSERVABLE_PICKER_LIMIT]
    return {
        "can_write": can_write,
        "available_observables": available_observables,
        "has_more": has_more,
    }


def _inline_edit_fields(case: Case) -> list[dict[str, Any]]:
    """Descriptors for the General tab's inline edit icons and their dialogs."""
    return [
        {
            "slug": "severity",
            "label": "Severity",
            "value": str(case.severity),
            "choices": [(str(val), label) for val, label in SEVERITY_CHOICES],
            "admin_only": False,
        },
        {
            "slug": "scope",
            "label": "Scope",
            "value": case.scope,
            "choices": list(
                taxonomy_read.choices(taxonomy_read.CATEGORY_CASE_SCOPE, include_hidden=False)
            ),
            "admin_only": False,
        },
        {
            "slug": "case_type",
            "label": "Type",
            "value": case.case_type,
            "choices": list(
                taxonomy_read.choices(taxonomy_read.CATEGORY_CASE_TYPE, include_hidden=False)
            ),
            "admin_only": False,
        },
        {
            "slug": "data_classification",
            "label": "Classification",
            "value": case.data_classification,
            "choices": list(
                taxonomy_read.choices(
                    taxonomy_read.CATEGORY_DATA_CLASSIFICATION, include_hidden=False
                )
            ),
            "admin_only": True,
        },
        {
            "slug": "phase",
            "label": "Phase",
            "value": case.phase,
            "choices": list(
                taxonomy_read.choices(taxonomy_read.CATEGORY_CASE_PHASE, include_hidden=False)
            ),
            "admin_only": False,
        },
        {
            "slug": "verdict",
            "label": "Verdict",
            "value": case.verdict,
            "choices": list(taxonomy_read.choices(taxonomy_read.CATEGORY_CASE_VERDICT)),
            "admin_only": False,
        },
    ]


def build_case_detail_context(
    request: HttpRequest,
    case: Case,
    case_id: str,
    *,
    is_owner: bool,
    is_cross_org: bool,
    similar: tuple[list, int, list, int],
) -> dict[str, Any]:
    """Assemble the full template context for one case-detail render."""
    similar_cases, similar_total, similar_alerts, similar_alerts_total = similar

    tabs, active_tab, custom_field_rows = _tab_state(request, case)
    querysets = _case_querysets(case)
    _apply_tab_counts(
        tabs,
        querysets,
        custom_field_rows,
        procedures_count=case.procedures.count(),
    )
    rails = _rail_items(querysets)

    # Badge for Similar tab: combined count, only when > 0 (the template's
    # count-is-not-None guard hides it at 0). Set directly on `tabs` because the
    # counts loop above has already run.
    combined = similar_total + similar_alerts_total
    if combined > 0:
        for tab in tabs:
            if tab["slug"] == "similar":
                tab["count"] = combined
                break

    return {
        "case": case,
        "is_owner": is_owner,
        "is_cross_org": is_cross_org,
        "active_tab": active_tab,
        "tabs": tabs,
        "custom_field_rows": custom_field_rows,
        "similar_cases": similar_cases,
        "similar_total": similar_total,
        "similar_alerts": similar_alerts,
        "similar_alerts_total": similar_alerts_total,
        **rails,
        **_observable_links(request, rails["observables"]),
        **_suggestions_context(case),
        **_edit_context(request, case, active_tab),
        **_observable_modal_context(),
        **_link_context(case),
        **_containment_context(case),
        **_tag_context(case),
        **_proposal_context(request, case),
        **_picker_context(request, case, case_id),
    }
