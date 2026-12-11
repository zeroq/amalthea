"""Observable picker utilities for the "Add existing observable" case feature.

Provides OBSERVABLE_PICKER_LIMIT and observable_picker_queryset() used by the case
detail view and the HTMX available/partial routes.
"""

from __future__ import annotations

from typing import Any

from django.db.models import Case, IntegerField, Value, When

from observables.models import Observable, ObservableType

OBSERVABLE_PICKER_LIMIT = 20


def observable_picker_queryset(
    case: Any,
    *,
    query: str = "",
    type_name: str = "",
) -> Any:
    """Return an Observable queryset scoped to the case's owner organisation.

    Scopes to case.owner_org_id, excludes observables already linked to this case,
    validates type_name against ObservableType (unknown type ignored), trims and caps
    query at 200 chars, filters data__icontains, ranks prefix matches first, and orders
    stable by type name + value.

    The returned queryset is not evaluated; it is the caller's responsibility to slice
    or iterate.
    """
    # Owner-org scoping
    org_id = case.owner_org_id

    # Start with org-scoped observables, prefetch data_type for the ranking/label
    qs = Observable.objects.filter(owner_org_id=org_id).select_related("data_type")

    # Exclude observables already linked to this case
    qs = qs.exclude(case_observables__case=case)

    # Validate/type-filter against ObservableType (unknown type ignored)
    if type_name:
        try:
            ObservableType.objects.get(name=type_name)
        except ObservableType.DoesNotExist:
            type_name = ""
        if type_name:
            qs = qs.filter(data_type__name=type_name)

    # Trim and cap query at 200 chars
    q = (query or "").strip()[:200]

    # Filter by data__icontains when query is non-empty
    if q:
        qs = qs.filter(data__icontains=q)
        # Rank prefix matches first: prefix match gets lower rank number (higher priority)
        qs = qs.annotate(
            prefix_rank=Case(
                When(data__istartswith=q, then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            )
        )
        qs = qs.order_by("prefix_rank", "data_type__name", "data")
    else:
        qs = qs.order_by("data_type__name", "data")

    return qs
