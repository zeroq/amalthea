"""Seed an inactive RDAP domain-lookup playbook in the default organisation (§26 Q1).

The script is deploy-only (ADR-011) and the playbook is a convenience binding, not a
policy: it starts **inactive** so an operator explicitly enables it per deployment.
Creating it in a migration keeps the out-of-the-box story ("there is a ready playbook
you can turn on") without the app ever writing a playbook row at runtime.

Reverse is a no-op: deleting a playbook can cascade through runs an operator may have
created, and a downgrade must not destroy that history.
"""

from __future__ import annotations

from django.conf import settings
from django.db import migrations

PLAYBOOK_NAME = "RDAP domain lookup"


def seed_rdap_playbook(apps, schema_editor):
    Organisation = apps.get_model("identity", "Organisation")
    Playbook = apps.get_model("automation", "Playbook")

    default_name = getattr(settings, "AMALTHEA_DEFAULT_ORG_NAME", "Default")
    org = Organisation.objects.filter(name=default_name).first() or Organisation.objects.first()
    if org is None:
        # A deployment with no organisations has nothing to bind the playbook to yet.
        return

    Playbook.objects.get_or_create(
        owner_org=org,
        name=PLAYBOOK_NAME,
        defaults={
            "description": (
                "Enrich a domain observable with an RDAP registration summary "
                "(registrar, dates, status). Activate to run on observable.created."
            ),
            "trigger_event": "observable.created",
            "is_active": False,
            "config": {"action": "python", "action_path": "rdap_domain_lookup"},
        },
    )


class Migration(migrations.Migration):
    dependencies = [
        ("automation", "0009_playbook_secret_refs"),
        # 0006 creates the default org this seed binds to; 0012 is the identity head at
        # the time of writing (the same pattern automation/0008 uses).
        ("identity", "0012_ingestiontoken_deactivated_at"),
    ]

    operations = [
        migrations.RunPython(seed_rdap_playbook, migrations.RunPython.noop),
    ]
