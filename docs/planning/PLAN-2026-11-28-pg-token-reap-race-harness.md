# Plan: Postgres token reap race harness

Date: 2026-11-28
Status: Approved by user request to implement TODO items without open questions.

## Summary

Implement the only TODO item with no unresolved policy/design question: `10.12-fu1-residual`,
the real Postgres concurrency harness for the ingestion token last-token reap race. Add the harness
and close the one remaining code gap it exposes: token creation must not 500 when the source row is
reaped between the create view's source lookup and its `SELECT FOR UPDATE`.

## Qualification of open TODO items

Implemented now:

- `10.12-fu1-residual` — concrete harness, no policy choice left.

Skipped because the TODO itself records an open question or approval gate:

- S3 — lockout thresholds/duration and trusted-proxy policy undecided.
- S5 — limits, failure semantics, MIME map, display names, backfill undecided.
- M3 residual — secret-reference/masking policy undecided.
- 8.5 — mutation tool/contracts/acceptance bar undefined.
- 12.12-perf — async/cache design and invalidation not specified.
- 12.12-sort-config — per-source config is explicitly a future decision.
- 14.3 — idempotency contract choice undecided.
- 14.8 — endpoint keep/remove choice undecided.
- 14.12 — requires explicit public-history rewrite approval.
- 16.6 — display/empty-state choice undecided.
- 26 — Q1–Q5 unconfirmed.

## Goals

- Prove with real Postgres row locking that create and delete serialize on `IngestionSource`.
- Prove no token silently disappears when delete reaps a feed during concurrent token creation.
- Prove no FK violation or unhandled exception leaks to the caller when the source disappears.
- Keep SQLite behavior and the existing HTTP contract unchanged.

## Non-goals

- No schema migration, new endpoint, UI change, or new dependency.
- No registration of a new pytest marker; use the existing `skipif(connection.vendor != "postgresql")`
  convention.
- No changes to the unresolved TODO items listed above.

## Architecture / implementation

### Backend

- `ui/views/ingestion_tokens.py`
  - Keep `_lock_source()` as the single Postgres serialization point.
  - In `settings_token_create()`, if `_lock_source()` raises `IngestionSource.DoesNotExist`
    because a concurrent last-token delete reaped the feed, re-provision the source by the already
    validated org/slug/name and retry the token creation under a fresh lock.
  - Preserve show-once plaintext behavior, audit rows, org scoping, and the existing prefix-collision
    retry bound.

### Tests

- Add `tests/conformance/test_ingestion_token_concurrency_pg.py`.
  - `@pytest.mark.django_db(transaction=True, serialized_rollback=True)`
  - `@pytest.mark.skipif(connection.vendor != "postgresql", ...)`
  - Two threads use separate Django `Client` instances / DB connections.
  - Patch `_lock_source` with a thread-aware wrapper that signals and pauses at deterministic
    points without changing the production lock call itself.
  - Cases:
    1. create wins: delete sees two tokens and must not reap the feed.
    2. delete wins: delete reaps the feed; create re-provisions and still mints a token.
    3. failure-mode probe: with source locking removed, the guard must observe token loss / FK
       violation (xfail strict or equivalent mutation test).

## Data model / API / UI

- No schema changes.
- No API contract changes.
- No UI changes.

## Acceptance criteria and failure-mode probes

### AC1 — create-wins race
- **Evidence:** create POST returns 200 with plaintext; delete POST returns 302; new token exists;
  old token is gone; source still exists; no `ingestion_source.deleted` audit row.
- **Failure mode:** remove/replace `_lock_source()` with an identity function; delete reaps the
  source and cascades the newly created token, so the new-token assertion fails.

### AC2 — delete-wins race
- **Evidence:** delete reaps source before create acquires the lock; create POST returns 200,
  re-provisions the same org/slug source, and creates the new token; no 500, no FK violation text,
  no unhandled exception.
- **Failure mode:** delete-wins without stale-source handling raises `DoesNotExist`; the harness
  fails on status/exception assertions.

### AC3 — real Postgres only
- **Evidence:** test is skipped on SQLite and runs under `--ds=amalthea.settings.test_pg` with
  `transaction=True`.
- **Failure mode:** running the test under SQLite reports the documented skip, proving the harness
  is not pretending SQLite has `SELECT FOR UPDATE`.

### AC4 — deterministic coordination
- **Evidence:** coordination events time out with explicit assertion messages; thread exceptions are
  captured and re-raised in the main thread.
- **Failure mode:** replacing event waits with `sleep()` or dropping exception capture would let a
  deadlock or hidden thread exception masquerade as a pass.

### AC5 — regressions/gates
- **Evidence:** existing `TestTokenSourceLocking` and feed-reap suites remain green on SQLite;
  the new suite passes on Postgres; `make check`, `git diff --check`, secret scan clean.
- **Failure mode:** removing `_lock_source()` from either view must fail the existing spy tests and
  the Postgres harness.

## Security

- No secret values in tests/docs. Plaintext tokens are generated by the existing show-once flow and
  never printed.
- Thread-local clients and closed connections prevent cross-test connection leakage.
- No history rewrite.

## Testing commands

- SQLite: `.venv/bin/pytest -q tests/conformance/test_settings_ingestion_tokens.py`
- Postgres: `docker compose up -d postgres` then
  `.venv/bin/pytest -q --ds=amalthea.settings.test_pg tests/conformance/test_ingestion_token_concurrency_pg.py`
- Static: `make check`, `git diff --check`, secret scan on changed files.

## Risks

- Threaded Django tests can be flaky if connections are not closed; close each thread's connection
  in `finally`.
- Coordination hooks must not make the test pass when production locking is removed; failure probes
  are mandatory.
- Full user-owned pytest remains the final gate under AGENTS.md §7.

## Open questions

None. This plan was admitted specifically because the TODO item has no unresolved decision.
