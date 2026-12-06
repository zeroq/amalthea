"""Postgres-only concurrency harness for attachment aggregate caps (S5 / plan T2.2).

Two uploads race for the same case while the per-case file cap is 1. The
contract is enforced by ``Case.objects.select_for_update()`` inside the upload
transaction (``cases/views/attachments.py``):

- exactly one upload is accepted;
- the other sees the first row under the lock and is rejected (400);
- the case never holds more rows than the cap.

``SQLite`` treats ``SELECT FOR UPDATE`` as a no-op, so the positive test is
skipped there. The R11 failure-mode test removes the lock and forces both
requests past the aggregate check with a barrier, then proves the cap can be
exceeded — the evidence the positive test relies on.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Any
from unittest import mock

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from rest_framework.test import APIClient

from cases.models import Attachment, Case, CaseStatus
from identity.models import Organisation, User

TIMEOUT = 20.0


def _mk_case() -> tuple[User, Case]:
    org = Organisation.objects.create(name="attachment-race")
    user = User.objects.create(
        login="analyst",
        username="analyst",
        email="analyst@example.net",
        org=org,
        is_active=True,
    )
    status = CaseStatus.objects.get_or_create(value="New", defaults={"stage": "New", "order": 1})[0]
    case = Case.objects.create(title="race", status=status, owner_org=org)
    return user, case


def _client(user: User) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _upload_job(user: User, case: Case, name: str) -> dict[str, Any]:
    response = _client(user).post(
        f"/api/v1/case/{case.id}/attachments",
        {"attachments": SimpleUploadedFile(name, b"x", content_type="text/plain")},
        format="multipart",
    )
    return {"status": response.status_code, "body": response.content.decode()}


def _backend_pid() -> int:
    connection.ensure_connection()
    pid = connection.connection.info.backend_pid if connection.connection else None
    assert pid is not None, "Postgres backend pid unavailable"
    return pid


def _wait_event(event: threading.Event, label: str) -> None:
    assert event.wait(TIMEOUT), f"timed out waiting for {label}"


def _wait_for_lock_wait(pid: int, label: str) -> None:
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
    raise AssertionError(f"timed out waiting for {label} to block on the case lock")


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


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
@pytest.mark.skipif(
    connection.vendor != "postgresql",
    reason="Postgres-only: SQLite treats SELECT FOR UPDATE as a no-op",
)
def test_concurrent_uploads_cannot_exceed_case_file_cap(settings: Any, tmp_path: Any) -> None:
    """AC (T2.2) — the case-row lock admits only one upload at a time."""
    settings.MEDIA_ROOT = tmp_path / "media"
    settings.ATTACHMENT_MAX_BYTES = 1024
    settings.ATTACHMENT_MAX_FILES_PER_REQUEST = 5
    settings.ATTACHMENT_MAX_BYTES_PER_REQUEST = 10_000
    settings.ATTACHMENT_MAX_FILES_PER_CASE = 1
    settings.ATTACHMENT_MAX_BYTES_PER_CASE = 10_000

    user, case = _mk_case()

    real_select = Case.objects.select_for_update
    first_locked = threading.Event()
    second_selected = threading.Event()
    release_first = threading.Event()
    pids: dict[str, int] = {}
    fired = {"first": False, "second": False}

    class _PausedQS:
        def __init__(self, qs: Any) -> None:
            self._qs = qs

        def get(self, *args: Any, **kwargs: Any) -> Any:
            obj = self._qs.get(*args, **kwargs)
            first_locked.set()
            _wait_event(release_first, "release_first")
            return obj

    def fake_select(*args: Any, **kwargs: Any) -> Any:
        qs = real_select(*args, **kwargs)
        role = threading.current_thread().name
        if role == "first" and not fired["first"]:
            fired["first"] = True
            return _PausedQS(qs)
        if role == "second" and not fired["second"]:
            fired["second"] = True
            pids["second"] = _backend_pid()
            second_selected.set()
        return qs

    results: dict[str, dict[str, Any]] = {}
    errors: list[tuple[str, Exception]] = []

    with mock.patch.object(Case.objects, "select_for_update", fake_select):
        first = _spawn("first", lambda: _upload_job(user, case, "a.txt"), results, errors)
        first.start()
        _wait_event(first_locked, "first_locked")

        second = _spawn("second", lambda: _upload_job(user, case, "b.txt"), results, errors)
        second.start()
        _wait_event(second_selected, "second_selected")
        _wait_for_lock_wait(pids["second"], "second")

        release_first.set()
        _join(first, errors)
        _join(second, errors)

    _raise_errors(errors)
    assert results["first"]["status"] == 201, results["first"]["body"]
    assert results["second"]["status"] == 400, results["second"]["body"]
    assert Attachment.objects.filter(case=case).count() == 1


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
@pytest.mark.skipif(
    connection.vendor != "postgresql",
    reason="Postgres-only: SQLite treats SELECT FOR UPDATE as a no-op",
)
def test_failure_mode_without_case_lock_exceeds_the_cap(settings: Any, tmp_path: Any) -> None:
    """R11 — without the lock both requests pass the aggregate check and exceed the cap."""
    settings.MEDIA_ROOT = tmp_path / "media"
    settings.ATTACHMENT_MAX_BYTES = 1024
    settings.ATTACHMENT_MAX_FILES_PER_REQUEST = 5
    settings.ATTACHMENT_MAX_BYTES_PER_REQUEST = 10_000
    settings.ATTACHMENT_MAX_FILES_PER_CASE = 1
    settings.ATTACHMENT_MAX_BYTES_PER_CASE = 10_000

    user, case = _mk_case()

    real_filter = Attachment.objects.filter
    barrier = threading.Barrier(2, timeout=TIMEOUT)
    used: set[str] = set()
    used_lock = threading.Lock()

    class _BarrierQS:
        def __init__(self, qs: Any) -> None:
            self._qs = qs

        def aggregate(self, *args: Any, **kwargs: Any) -> Any:
            result = self._qs.aggregate(*args, **kwargs)
            barrier.wait()
            return result

    def fake_filter(*args: Any, **kwargs: Any) -> Any:
        qs = real_filter(*args, **kwargs)
        role = threading.current_thread().name
        if role in {"first", "second"}:
            with used_lock:
                first_use = role not in used
                used.add(role)
            if first_use:
                return _BarrierQS(qs)
        return qs

    def no_lock(*args: Any, **kwargs: Any) -> Any:
        return Case.objects.all()

    results: dict[str, dict[str, Any]] = {}
    errors: list[tuple[str, Exception]] = []

    with (
        mock.patch.object(Case.objects, "select_for_update", no_lock),
        mock.patch.object(Attachment.objects, "filter", fake_filter),
    ):
        first = _spawn("first", lambda: _upload_job(user, case, "a.txt"), results, errors)
        second = _spawn("second", lambda: _upload_job(user, case, "b.txt"), results, errors)
        first.start()
        second.start()
        _join(first, errors)
        _join(second, errors)

    _raise_errors(errors)
    assert results["first"]["status"] == 201, results["first"]["body"]
    assert results["second"]["status"] == 201, results["second"]["body"]
    assert Attachment.objects.filter(case=case).count() == 2
