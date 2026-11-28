"""Postgres-only concurrency harness for ingestion token create vs last-token delete.

Races two Django HTTP requests in separate threads to verify that
``_lock_source()`` (Postgres ``SELECT FOR UPDATE``) serialises token creation
and last-token feed reaping.

Contract:

- ``@pytest.mark.django_db(transaction=True, serialized_rollback=True)``
- ``@pytest.mark.skipif(connection.vendor != "postgresql", ...)``
- two threads with independent Django clients / DB connections
- ``threading.Event`` coordination plus ``pg_stat_activity`` lock-wait checks
- thread exceptions are captured and re-raised in the main thread
- per-thread connections are closed in ``finally``

R11 failure mode: the last test replaces ``_lock_source`` with an identity
function and proves that token loss is observable when the real lock is gone.
"""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable
from typing import Any
from unittest import mock

import pytest
from django.db import connection
from django.test import Client
from django.urls import reverse
from django.utils import timezone

import ui.views.ingestion_tokens as token_views
from identity.models import AuditLog, IngestionToken, Organisation, User
from ingest.models import IngestionSource

TIMEOUT = 20.0
_PLAINTEXT_RE = re.compile(r'id="token-plaintext">([^<]+)<')


def _mk_org(name: str) -> Organisation:
    return Organisation.objects.create(name=name)


def _mk_user(login: str, org: Organisation, role: str = "admin") -> User:
    return User.objects.create(
        login=login,
        username=login,
        email=f"{login}@example.net",
        org=org,
        role=role,
        is_active=True,
    )


def _client(user: User) -> Client:
    client = Client()
    client.force_login(user)
    return client


def _mk_source(slug: str, name: str, *, organisation: Organisation) -> IngestionSource:
    return IngestionSource.objects.create(slug=slug, name=name, organisation=organisation)


def _deactivate(token: IngestionToken) -> None:
    token.deactivated_at = timezone.now()
    token.save(update_fields=["deactivated_at"])


def _get_create_nonce(client: Client) -> str:
    body = client.get(reverse("ui-settings-sources")).content.decode()
    match = re.search(r'name="token_create_nonce" value="([^"]+)" form="token-create-form"', body)
    assert match, "token create form did not render a nonce"
    return match.group(1)


def _backend_pid() -> int:
    connection.ensure_connection()
    pid = connection.connection.info.backend_pid if connection.connection else None
    assert pid is not None, "Postgres backend pid unavailable"
    return pid


def _wait_event(event: threading.Event, label: str) -> None:
    assert event.wait(TIMEOUT), f"timed out waiting for {label}"


def _wait_for_lock_wait(pid: int, label: str) -> None:
    """Poll until Postgres reports that *pid* is blocked on a lock."""
    deadline = time.monotonic() + TIMEOUT
    while time.monotonic() < deadline:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT 1 FROM pg_stat_activity WHERE pid = %s AND wait_event_type = 'Lock'",
                [pid],
            )
            if cursor.fetchone():
                return
        time.sleep(0.01)
    raise AssertionError(f"timed out waiting for {label} to block on the source lock")


def _spawn(
    name: str,
    job: Callable[[], dict[str, Any]],
    results: dict[str, dict[str, Any]],
    errors: list[tuple[str, Exception]],
) -> threading.Thread:
    def target() -> None:
        try:
            results[name] = job()
        except Exception as exc:  # re-raised in the main thread
            errors.append((name, exc))
        finally:
            connection.close()

    return threading.Thread(target=target, name=name)


def _join(thread: threading.Thread, errors: list[tuple[str, Exception]]) -> None:
    thread.join(timeout=TIMEOUT + 10)
    assert not thread.is_alive(), f"{thread.name} did not finish"
    for name, exc in errors:
        if name == thread.name:
            raise AssertionError(f"{name} failed: {exc!r}") from exc


def _raise_errors(errors: list[tuple[str, Exception]]) -> None:
    for name, exc in errors:
        raise AssertionError(f"{name} failed: {exc!r}") from exc


def _create_job(admin: User, source_name: str, token_name: str, nonce: str) -> dict[str, Any]:
    client = Client()
    client.force_login(admin)
    response = client.post(
        reverse("ui-settings-token-create"),
        {
            "source_name": source_name,
            "name": token_name,
            "token_create_nonce": nonce,
        },
    )
    body = response.content.decode()
    match = _PLAINTEXT_RE.search(body)
    return {
        "status_code": response.status_code,
        "plaintext": match.group(1).strip() if match else "",
        "body": body,
    }


def _delete_job(admin: User, token_id: Any) -> dict[str, Any]:
    client = Client()
    client.force_login(admin)
    response = client.post(reverse("ui-settings-token-delete", kwargs={"token_id": token_id}))
    return {"status_code": response.status_code, "body": response.content.decode()}


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
@pytest.mark.skipif(
    connection.vendor != "postgresql",
    reason="Postgres-only: SQLite treats SELECT FOR UPDATE as a no-op",
)
def test_create_wins_the_source_lock(db: None) -> None:
    """AC1 — create holds the lock; delete sees two tokens and must not reap the feed."""
    org = _mk_org("create-wins")
    admin = _mk_user("admin", org)
    source = _mk_source("race-create-wins", "race-create-wins", organisation=org)
    old_token, _ = IngestionToken.create_token(source=source, organisation=org, name="old-token")
    _deactivate(old_token)

    create_locked = threading.Event()
    delete_at_lock = threading.Event()
    release_create = threading.Event()
    pids: dict[str, int] = {}
    fired = {"create": False, "delete": False}
    real_lock = token_views._lock_source

    def locking_wrapper(source: IngestionSource) -> IngestionSource:
        role = threading.current_thread().name
        if role == "create" and not fired["create"]:
            fired["create"] = True
            locked = real_lock(source)
            create_locked.set()
            _wait_event(release_create, "release_create")
            return locked
        if role == "delete" and not fired["delete"]:
            fired["delete"] = True
            pids["delete"] = _backend_pid()
            delete_at_lock.set()
        return real_lock(source)

    nonce = _get_create_nonce(_client(admin))
    results: dict[str, dict[str, Any]] = {}
    errors: list[tuple[str, Exception]] = []

    with mock.patch.object(token_views, "_lock_source", locking_wrapper):
        create = _spawn(
            "create",
            lambda: _create_job(admin, source.name, "new-token", nonce),
            results,
            errors,
        )
        create.start()
        _wait_event(create_locked, "create_locked")

        delete = _spawn(
            "delete",
            lambda: _delete_job(admin, old_token.id),
            results,
            errors,
        )
        delete.start()
        _wait_event(delete_at_lock, "delete_at_lock")
        _wait_for_lock_wait(pids["delete"], "delete")

        release_create.set()
        _join(create, errors)
        _join(delete, errors)

    _raise_errors(errors)
    assert results["create"]["status_code"] == 200, results["create"]["body"]
    assert results["create"]["plaintext"]
    assert results["delete"]["status_code"] == 302
    assert IngestionToken.objects.filter(name="new-token").exists()
    assert not IngestionToken.objects.filter(name="old-token").exists()
    assert IngestionSource.objects.filter(pk=source.pk).exists()
    assert not AuditLog.objects.filter(action="ingestion_source.deleted").exists()


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
@pytest.mark.skipif(
    connection.vendor != "postgresql",
    reason="Postgres-only: SQLite treats SELECT FOR UPDATE as a no-op",
)
def test_delete_wins_the_source_lock(db: None) -> None:
    """AC2 — delete reaps first; create re-provisions the feed and still mints a token."""
    org = _mk_org("delete-wins")
    admin = _mk_user("admin", org)
    source = _mk_source("race-delete-wins", "race-delete-wins", organisation=org)
    old_token, _ = IngestionToken.create_token(source=source, organisation=org, name="old-token")
    _deactivate(old_token)

    delete_locked = threading.Event()
    create_at_lock = threading.Event()
    release_delete = threading.Event()
    pids: dict[str, int] = {}
    fired = {"create": False, "delete": False}
    real_lock = token_views._lock_source

    def locking_wrapper(source: IngestionSource) -> IngestionSource:
        role = threading.current_thread().name
        if role == "delete" and not fired["delete"]:
            fired["delete"] = True
            locked = real_lock(source)
            delete_locked.set()
            _wait_event(release_delete, "release_delete")
            return locked
        if role == "create" and not fired["create"]:
            fired["create"] = True
            pids["create"] = _backend_pid()
            create_at_lock.set()
        return real_lock(source)

    nonce = _get_create_nonce(_client(admin))
    results: dict[str, dict[str, Any]] = {}
    errors: list[tuple[str, Exception]] = []

    with mock.patch.object(token_views, "_lock_source", locking_wrapper):
        delete = _spawn(
            "delete",
            lambda: _delete_job(admin, old_token.id),
            results,
            errors,
        )
        delete.start()
        _wait_event(delete_locked, "delete_locked")

        create = _spawn(
            "create",
            lambda: _create_job(admin, source.name, "new-token", nonce),
            results,
            errors,
        )
        create.start()
        _wait_event(create_at_lock, "create_at_lock")
        _wait_for_lock_wait(pids["create"], "create")

        release_delete.set()
        _join(delete, errors)
        _join(create, errors)

    _raise_errors(errors)
    assert results["delete"]["status_code"] == 302
    assert results["create"]["status_code"] == 200, results["create"]["body"]
    assert results["create"]["plaintext"]
    assert "Could not generate a unique token" not in results["create"]["body"]
    assert "ForeignKey" not in results["create"]["body"]
    assert "IntegrityError" not in results["create"]["body"]

    replacement = IngestionSource.objects.get(organisation=org, slug=source.slug)
    assert replacement.pk != source.pk
    assert IngestionToken.objects.filter(name="new-token", source=replacement).exists()
    assert AuditLog.objects.filter(action="ingestion_source.deleted", target_org_id=org).exists()


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
@pytest.mark.skipif(
    connection.vendor != "postgresql",
    reason="Postgres-only: SQLite treats SELECT FOR UPDATE as a no-op",
)
def test_failure_mode_without_source_lock_loses_the_token(db: None) -> None:
    """R11 — bypassing ``_lock_source`` makes token loss observable."""
    org = _mk_org("failure-mode")
    admin = _mk_user("admin", org)
    source = _mk_source("race-failure", "race-failure", organisation=org)
    old_token, _ = IngestionToken.create_token(source=source, organisation=org, name="old-token")
    _deactivate(old_token)

    create_at_stale_source = threading.Event()
    release_create = threading.Event()
    fired = False

    def identity_lock(source: IngestionSource) -> IngestionSource:
        nonlocal fired
        if threading.current_thread().name == "create" and not fired:
            fired = True
            create_at_stale_source.set()
            _wait_event(release_create, "release_create")
        return source

    nonce = _get_create_nonce(_client(admin))
    results: dict[str, dict[str, Any]] = {}
    errors: list[tuple[str, Exception]] = []

    with mock.patch.object(token_views, "_lock_source", identity_lock):
        create = _spawn(
            "create",
            lambda: _create_job(admin, source.name, "mutant-token", nonce),
            results,
            errors,
        )
        create.start()
        _wait_event(create_at_stale_source, "create_at_stale_source")

        delete = _spawn(
            "delete",
            lambda: _delete_job(admin, old_token.id),
            results,
            errors,
        )
        delete.start()
        _join(delete, errors)

        release_create.set()
        _join(create, errors)

    _raise_errors(errors)
    assert results["delete"]["status_code"] == 302
    assert results["create"]["status_code"] != 200
    assert not results["create"]["plaintext"]
    assert not IngestionToken.objects.filter(name="mutant-token").exists()
    assert not IngestionSource.objects.filter(pk=source.pk).exists()
