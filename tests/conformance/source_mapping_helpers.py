"""Shared helpers for settings source-mapping conformance tests."""

from __future__ import annotations

import html
import re

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.loader import MigrationLoader
from django.test import Client
from django.urls import reverse

from alerts.models import Alert
from identity.models import Organisation, User
from ingest.models import IngestionSource

MIGRATION = ("ingest", "0003_ingestion_source_organisation")
BEFORE = ("ingest", "0002_ingestion_source_hardening")

#: A v2 config with two rules — the shape `read_rules` reads and the source page renders.
MAPPING = {
    "version": 2,
    "fields": {
        "title": {"paths": ["$.name"], "transform": "str"},
        "severity": {
            "paths": ["$.severity"],
            "transform": "severity_score",
            "bands": [[80, 4], [0, 2]],
        },
    },
}

#: The mapping the apply tests save — two rules, so the config diff is visible on both halves.
APPLY_MAPPING = {
    "version": 2,
    "fields": {"title": {"paths": ["$.name"]}},
}


def _mk_org(name: str) -> Organisation:
    return Organisation.objects.create(name=name)


def _mk_user(login: str, org: Organisation, role: str = "analyst") -> User:
    return User.objects.create(
        login=login,
        username=login,
        email=f"{login}@example.net",
        org=org,
        role=role,
        is_active=True,
    )


def _ui_client(user: User) -> Client:
    client = Client()
    client.force_login(user)
    return client


def _mk_source(
    organisation: Organisation,
    *,
    slug: str = "src",
    name: str = "Source",
    mapping_config: dict | None = None,
) -> IngestionSource:
    """A feed needs an owner (ADR-009) — and there is deliberately no default here: the reviewer has
    to name one, because `create()` without an organisation cannot even be written."""
    return IngestionSource.objects.create(
        organisation=organisation, slug=slug, name=name, mapping_config=mapping_config or {}
    )


def _leaves() -> list[tuple[str, str]]:
    return MigrationLoader(None, ignore_no_migrations=True).graph.leaf_nodes()


def _migrate(targets: list[tuple[str, str]]) -> None:
    """A fresh executor per call — a reused one replans from stale applied-state."""
    MigrationExecutor(connection).migrate(targets)


def _before_state() -> list[tuple[str, str]]:
    """`ingest.0002` with identity left at head, so only the ingest migration moves.

    Naming identity's leaf rather than the `0006` this migration declares as its dependency keeps the
    test from rolling unrelated identity migrations (0007, 0008) back and up again.
    """
    return [BEFORE, next(node for node in _leaves() if node[0] == "identity")]


def _column_names(table: str) -> set[str]:
    with connection.cursor() as cursor:
        description = connection.introspection.get_table_description(cursor, table)
    return {column.name for column in description}


def _table_post(**rows: tuple[str, str, str]) -> dict[str, str]:
    """A table submission — `_table_post(title=("$.name", "str", ""))`, every other row empty."""
    from ingest.mapping import TARGETS

    data = {"form": "table"}
    for target in TARGETS:
        paths, transform, default = rows.get(target, ("", "", ""))
        data[f"paths__{target}"] = paths
        data[f"transform__{target}"] = transform
        data[f"default__{target}"] = default
    return data


def _post_from_page(config: dict) -> dict[str, str]:
    """Exactly what the browser would post if the operator pressed Save without touching anything.

    Built from `submitted_rows` — the editor's own view of the config — rather than hand-written, so
    this test cannot drift from what the page actually renders.
    """
    from ingest.editor import submitted_rows

    data = {"form": "table"}
    for target, row in submitted_rows(config).items():
        data[f"paths__{target}"] = row["paths"]
        data[f"transform__{target}"] = row["transform"]
        data[f"default__{target}"] = row["default"]
    return data


class _FeedFixture:
    """One org, one admin, one feed carrying `MAPPING` — the input every editor test needs."""

    @pytest.fixture
    def feed(self) -> tuple[Organisation, User, IngestionSource]:
        org = _mk_org("Edit Org")
        admin = _mk_user("edit-admin", org, role="admin")
        source = _mk_source(org, slug="edit-feed", name="Edit feed", mapping_config=MAPPING)
        return org, admin, source

    def _url(self, source: IngestionSource) -> str:
        return reverse("ui-settings-source-detail", kwargs={"source_id": source.id})


def _mk_open_alert(
    source: IngestionSource,
    *,
    source_ref: str,
    title: str = "Before",
    severity: int = 2,
    warnings: dict | None = None,
):
    """One *unlinked open* alert of a feed — the input a re-map is allowed to rewrite.

    Built through the ORM so these tests do not depend on the webhook, and so the candidate predicate
    is the only thing under test here (its exclusions are covered in `test_mapping_remap.py`).

    `warnings` is the stored `ingestion_warnings` column, which the P5 health card reads its `mapping`
    record out of — set to the shape ingest writes rather than produced by running a pass.
    """
    from alerts.models import AlertStatus

    status, _ = AlertStatus.objects.get_or_create(value="New", defaults={"stage": "New"})
    return Alert.objects.create(
        title=title,
        description="",
        summary="",
        severity=severity,
        type="phishing",
        source="sender-name",
        source_ref=source_ref,
        status=status,
        raw_payload={"name": "Renamed by the new rules"},
        ingestion_source=source,
        ingestion_warnings={} if warnings is None else warnings,
        owner_org=source.organisation,
    )


def _pending_config(body: str) -> str:
    """Read the confirm dialog's hidden `pending_config` out of the rendered page.

    The dialog hands the config back through the page rather than through a session (the P3 rule: one
    storage object, two views of it), so the value really is in the HTML and really is what the second
    request carries.
    """
    match = re.search(r'name="pending_config" value="([^"]*)"', body)
    assert match, "the confirmation dialog must carry `pending_config`"
    return html.unescape(match.group(1))
