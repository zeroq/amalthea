"""Tag link endpoints for alerts."""

from __future__ import annotations

from rest_framework.decorators import api_view, renderer_classes
from rest_framework.renderers import JSONRenderer
from rest_framework.request import Request
from rest_framework.response import Response

from alerts.tagging import add_alert_tags, remove_alert_tags
from cases.tagging import tag_names_from_payload
from core.serializers import tag_json

from ._common import _bad, _not_found_alert, _resolve_alert_scoped


def _requested_tags(request: Request) -> list[str] | Response:
    """The tag names in the body, or a 400 response when none were supplied."""
    payload = request.data if isinstance(request.data, dict) else {}
    names = tag_names_from_payload(payload)
    if names is None:
        return _bad("tags is required", {"tags": ["required"]})
    return names


@api_view(["POST", "DELETE"])
@renderer_classes([JSONRenderer])
def alert_tag_link(request: Request, alert_id: str) -> Response:
    """`POST|DELETE /api/v1/alert/{alertId}/tag` — attach or detach tags (200 with the set).

    TheHive 5.8 has no such route (tags arrive in the create/update body); recorded in
    `docs/spec/deviations.md` with its case/observable siblings. Idempotent in both directions.
    """
    alert = _resolve_alert_scoped(request, alert_id)
    if alert is None:
        return _not_found_alert("Alert")
    names = _requested_tags(request)
    if isinstance(names, Response):
        return names
    ip = request.META.get("REMOTE_ADDR")
    if request.method == "DELETE":
        remove_alert_tags(alert=alert, names=names, actor=request.user, ip=ip)
    else:
        add_alert_tags(alert=alert, names=names, actor=request.user, ip=ip)
    return Response([tag_json(tag) for tag in alert.tags.order_by("name")])
