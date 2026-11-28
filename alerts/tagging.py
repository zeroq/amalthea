"""Shared alert-tag mutations with audit and linked-case ledger observability.

Alert tag writes used to create/delete join rows directly, which left the audit trail silent and
never notified analysts watching the linked case. This module keeps the mutation, its alert audit
row and the optional case timeline event in one transaction so a failed audit cannot leave an
unlogged tag change behind.
"""

from __future__ import annotations

from collections.abc import Iterable

from django.db import transaction

from alerts.models import Alert, AlertTagLink
from cases.ledger import append_timeline_event
from cases.models import Tag
from cases.tagging import MAX_TAG_NAME
from identity.models import AuditLog, User


def _normalise_names(names: Iterable[str]) -> list[str]:
    """Strip, bound and deduplicate tag names while preserving caller order."""
    return list(
        dict.fromkeys(
            stripped[:MAX_TAG_NAME] for name in names if (stripped := (name or "").strip())
        )
    )


def _record_observability(
    *,
    alert: Alert,
    action: str,
    before: set[str],
    after: set[str],
    actor: User | None,
    ip: str | None,
) -> None:
    """Write one alert audit row and, for a linked alert, one case timeline event."""
    added = sorted(after - before)
    removed = sorted(before - after)
    if not added and not removed:
        return

    tags = sorted(after)
    AuditLog.objects.create(
        actor=actor,
        actor_org=getattr(actor, "org", None) if actor else None,
        target_org=alert.owner_org,
        action=action,
        target_type="Alert",
        target_id=str(alert.id),
        ip=ip,
        details={"added": added, "removed": removed, "tags": tags},
    )
    case = alert.case
    if case is not None:
        append_timeline_event(
            case,
            title="Alert tags updated",
            kind="tags-changed",
            actor=actor,
            metadata={"alert": str(alert.id), "added": added, "removed": removed, "tags": tags},
        )


@transaction.atomic
def add_alert_tags(
    *, alert: Alert, names: Iterable[str], actor: User | None, ip: str | None = None
) -> list[str]:
    """Attach tags to an alert and return the names that were newly linked."""
    clean = _normalise_names(names)
    before = set(alert.tags.values_list("name", flat=True))
    for name in clean:
        tag, _created = Tag.objects.get_or_create(
            name=name, defaults={"colour": "", "description": ""}
        )
        AlertTagLink.objects.get_or_create(alert=alert, tag=tag)
    after = set(alert.tags.values_list("name", flat=True))
    _record_observability(
        alert=alert,
        action="alert.tags_added",
        before=before,
        after=after,
        actor=actor,
        ip=ip,
    )
    return sorted(after - before)


@transaction.atomic
def remove_alert_tags(
    *, alert: Alert, names: Iterable[str], actor: User | None, ip: str | None = None
) -> list[str]:
    """Detach named tags from an alert and return the names that were removed."""
    clean = _normalise_names(names)
    before = set(alert.tags.values_list("name", flat=True))
    if clean:
        AlertTagLink.objects.filter(alert=alert, tag__name__in=clean).delete()
    after = set(alert.tags.values_list("name", flat=True))
    _record_observability(
        alert=alert,
        action="alert.tags_removed",
        before=before,
        after=after,
        actor=actor,
        ip=ip,
    )
    return sorted(before - after)
