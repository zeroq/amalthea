"""Automation wire representations."""

from __future__ import annotations

from typing import Any

from automation.models import AutomationRun, Playbook

from ._common import _iso


def automation_run_json(run: AutomationRun) -> dict[str, Any]:
    return {
        "_id": str(run.id),
        "id": str(run.id),
        "_type": "automation-run",
        "playbookName": run.playbook_name,
        "triggerEvent": run.trigger_event,
        "status": run.status,
        "outputLog": run.output_log,
        "error": run.error,
        "startedAt": _iso(run.started_at),
        "finishedAt": _iso(run.finished_at),
        "idempotencyKey": run.idempotency_key,
        # `manual` vs `trigger` — who started the run (plan §5.1). Kept next to the key so a
        # reader of one run sees both the dedupe identity and the actor that produced it.
        "triggeredBy": run.triggered_by,
        "triggeredByObservable": (
            str(run.triggered_by_observable_id) if run.triggered_by_observable_id else None
        ),
    }


def playbook_json(playbook: Playbook) -> dict[str, Any]:
    """One playbook as the authoring endpoints return it (plan §6.1).

    `config` is masked for normal reads (M3): secret-bearing fields return `${env:...}`
    references when configured, otherwise `<redacted>`. Raw secret values are never returned
    by normal list/detail reads.
    """
    from automation.secret_refs import has_legacy_literal_secrets, mask_config

    config = playbook.config or {}
    return {
        "_id": str(playbook.id),
        "id": str(playbook.id),
        "_type": "playbook",
        "name": playbook.name,
        "description": playbook.description,
        "triggerEvent": playbook.trigger_event,
        "isActive": playbook.is_active,
        "config": mask_config(config),
        # True while a marked field still stores a literal credential. Analysts/operators must
        # rotate it and replace it with a `${env:...}` reference; a masked read alone is not a fix.
        "secretsNeedRotation": has_legacy_literal_secrets(config),
        "ownerOrg": str(playbook.owner_org_id),
        "ownerOrgName": playbook.owner_org.name if playbook.owner_org else None,
        "createdAt": _iso(playbook.created_at),
        "updatedAt": _iso(playbook.updated_at),
    }
