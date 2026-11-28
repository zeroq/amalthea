# Verification Report: Postgres token reap race harness

Plan: `docs/planning/PLAN-2026-11-28-pg-token-reap-race-harness.md`
Verified: 2026-11-28
Status: Pass (final full suite green; commit/push pending explicit approval).

## Summary

- Total ACs: 5
- Met: 5
- Not Met: 0
- Deviated: 0
- The only TODO item without open questions was implemented and verified.

## Evidence

### Commands

- SQLite targeted:
  `.venv/bin/pytest -q tests/conformance/test_settings_ingestion_tokens.py tests/conformance/test_ingestion_token_concurrency_pg.py`
  → **58 passed, 3 skipped in 65.56s**.
- Postgres harness, using `.env` credentials and the existing DB workaround for restricted
  `pg_hba.conf`:
  `.venv/bin/dotenv -f .env run -- zsh -c 'POSTGRES_TEST_DB_NAME="$POSTGRES_TEST_NAME" exec .venv/bin/pytest -q --ds=amalthea.settings.test_pg --reuse-db tests/conformance/test_ingestion_token_concurrency_pg.py'`
  → **3 passed, 1 warning in 54.88s**.
- Final user-run full suite: `.venv/bin/pytest -q`
  → **4533 passed, 6 skipped, 15 warnings, 2 subtests passed in 704.44s (0:11:44)**. The six skips
  include the three new Postgres-only token harness tests under SQLite.
- Static/gates: `make check`, `git diff --check`, `ruff check`, `ruff format`, and secret scan all
  clean.

### AC1 — create-wins race
- **Status:** Met
- **Evidence:** `test_create_wins_the_source_lock` passed on Postgres. Create returned 200 with
  plaintext; delete returned 302; the new token survived; the old token was gone; the source
  survived; no `ingestion_source.deleted` audit row was written.
- **Failure mode demonstrated:** `test_failure_mode_without_source_lock_loses_the_token` patches
  `_lock_source` to an identity function, forces delete-wins ordering, and asserts the mutant token
  is lost and no plaintext is returned. It passed on Postgres, proving the AC guard can fail when
  the lock is removed.

### AC2 — delete-wins race / stale source
- **Status:** Met
- **Evidence:** `test_delete_wins_the_source_lock` passed on Postgres. Delete reaped the source
  while create waited on the stale row; create then returned 200, re-provisioned a new source with
  the same org/slug, created the new token, and leaked no 500/FK violation text.
- **Failure mode demonstrated:** `test_failure_mode_without_reprovision_raises` in
  `tests/conformance/test_settings_ingestion_tokens.py` disables the re-provision branch and asserts
  the stale-source guard raises. It passed on SQLite.

### AC3 — real Postgres only
- **Status:** Met
- **Evidence:** the three race tests skipped on SQLite and passed with
  `--ds=amalthea.settings.test_pg`.
- **Failure mode demonstrated:** running the same file without Postgres settings produced three
  skips, proving the test does not pretend SQLite has `SELECT FOR UPDATE`.

### AC4 — deterministic coordination
- **Status:** Met
- **Evidence:** the harness uses `threading.Event` with 20s timeouts, verifies actual
  `wait_event_type = 'Lock'` in `pg_stat_activity`, captures thread exceptions, joins with timeouts,
  and closes thread-local connections.
- **Failure mode demonstrated:** earlier iterations failed with explicit timeout/backend-pid errors
  when coordination was wrong, proving the guards do not silently pass on deadlock or hidden worker
  failure.

### AC5 — regressions/gates
- **Status:** Met
- **Evidence:** existing ingestion-token suite remained green; targeted suite green; final user-run
  full suite green (`4533 passed, 6 skipped, 15 warnings, 2 subtests passed in 704.44s`); `make
  check`, ruff, migrations, CSS drift, playbook discovery, `git diff --check`, and secret scan clean.
- **Failure mode demonstrated:** removing `_lock_source()` from create/delete breaks
  `TestTokenSourceLocking`, and removing the stale-source handler breaks
  `test_create_handles_a_source_missing_at_lock`.

## Domain-expert gate

| Phase | Reviewer | Decision | Notes / residual risk |
|---|---|---|---|
| Plan | planner | Pass | Only non-question TODO item admitted. |
| Implementation | planner + django-backend + qa-tester | Pass | Code fix and deterministic harness complete. |
| Verification | planner | Pass | SQLite and Postgres targeted evidence recorded above. |
| Handoff | planner | Pass pending commit | Final full suite is green; no commit yet. |

## Failure claims

None made in this wave.

## Recommendations

- Commit/push only after explicit approval.
- Record the implementation and bookkeeping commit hashes in `COMPLETED.md`.
