"""Case detail page and similar-case fragments."""

from __future__ import annotations

from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from cases.correlation import (
    alerts_fuzzy_similar_to_case,
    cases_sharing_findings,
)
from cases.models import Case, CaseObservable
from identity.scoping import is_case_owner, is_viewer, resolve_case

from .case_detail_context import _inline_edit_fields, build_case_detail_context
from .common import _base_context

__all__ = [
    "_inline_edit_fields",
    "_similar_for_case",
    "case_detail",
    "case_similar_fragment",
]


def _similar_for_case(case: Case, user) -> tuple[list, int, list, int]:
    """Return (similar_cases, similar_total, similar_alerts, similar_alerts_total) for a case.

    Builds findings from the case's CaseObservables (excluding ignore_similarity),
    then calls cases_sharing_findings and alerts_fuzzy_similar_to_case.
    """
    from observables.extractor import Finding

    case_observables = (
        CaseObservable.objects.filter(case=case)
        .select_related("observable__data_type")
        .exclude(observable__ignore_similarity=True)
    )
    findings = [
        Finding(
            type_name=co.observable.data_type.name,
            raw=co.observable.data,
            normalized=co.observable.normalized_data,
        )
        for co in case_observables
    ]
    similar_cases, similar_total = cases_sharing_findings(findings, user=user, exclude_case=case)
    # Similar alerts: unlinked alerts fuzzy-similar to this case's attached alerts
    similar_alerts, similar_alerts_total = alerts_fuzzy_similar_to_case(case, user=user)
    return similar_cases, similar_total, similar_alerts, similar_alerts_total


@login_required
@require_GET
def case_detail(request: HttpRequest, case_id: str) -> HttpResponse:
    """The ledger: timeline, observables, tasks and automation runs for one case."""
    case = resolve_case(request.user, case_id, write=False)
    if case is None:
        raise Http404()

    is_owner = is_case_owner(request.user, case)
    user_org_id = getattr(request.user, "org_id", None)
    is_cross_org = case.owner_org_id != user_org_id

    # Exactly once per render: the Similar tab badge and the tab fragment share this result.
    similar = _similar_for_case(case, request.user)
    context = build_case_detail_context(
        request,
        case,
        case_id,
        is_owner=is_owner,
        is_cross_org=is_cross_org,
        similar=similar,
    )
    return render(request, "ui/case_detail.html", _base_context(request, **context))


@login_required
@require_GET
def case_similar_fragment(request: HttpRequest, case_id: str) -> HttpResponse:
    """Fragment endpoint for the Similar tab (lazy-load).

    Returns the two card partials with data attributes for the combined count.
    Viewer-allowed (read-only); cross-org/unknown -> 404.
    """
    case = resolve_case(request.user, case_id, write=False)
    if case is None:
        raise Http404()

    similar_cases, similar_total, similar_alerts, similar_alerts_total = _similar_for_case(
        case, request.user
    )
    can_mutate = not is_viewer(request.user)

    return render(
        request,
        "ui/_similar_tab_fragment.html",
        {
            "case": case,
            "can_mutate": can_mutate,
            "similar_cases": similar_cases,
            "similar_total": similar_total,
            "similar_alerts": similar_alerts,
            "similar_alerts_total": similar_alerts_total,
            "alerts": case.alerts.all(),  # for empty-state check in alerts card
        },
    )
