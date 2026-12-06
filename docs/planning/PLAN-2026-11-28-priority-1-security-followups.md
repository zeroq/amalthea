# PLAN-2026-11-28 — Priority 1 security follow-ups

Status: **Approved 2026-11-28** — S3 complete; S5 complete; M3 residual in progress

## Summary

Implement the three Priority 1 security follow-ups from `TODO.md`:

- **S3** — API login hardening on `POST /api/v1/login`.
- **S5** — attachment aggregate controls and canonical storage extensions.
- **M3 residual** — playbook secret references, masked reads, and superAdmin-only raw reveal.

This plan records the user decisions made on 2026-11-28 and turns them into implementation tasks with
acceptance criteria and failure-mode probes.

## Decision log

### S3 decisions

1. Lockout key: **username + IP**.
2. Threshold: **5 failures / 15 min failure window / 15 min lockout / reset on success**.
3. Scope: **API login only**; UI login behavior stays unchanged in this wave.
4. Responses: **429 for lockout**, **400 for ordinary bad credentials**, no username-enumeration hints.
5. Proxy trust: default `0`, ignore `X-Forwarded-For`; add `AMALTHEA_TRUSTED_PROXY_COUNT`.
6. Storage: **Django cache/Redis-backed counters**.

### S5 decisions

1. Enforce **both** per-request and per-case aggregate caps.
2. Caps:
   - Per request: **20 files / 100 MiB**.
   - Per case: **200 files / 1 GiB**.
3. Batch failures are **atomic**: reject the whole batch.
4. Use a fixed **MIME-to-extension map**; ignore the client suffix for storage key generation.
5. Keep the sanitized client filename for display/download only.
6. Apply to **new uploads only**; no blob-path backfill.

### M3 decisions

1. Same-org use of outbound credentials is accepted as a trust boundary.
2. Secret-bearing fields use **secret references + masked reads**, not encrypted blobs in config.
3. Scope is **only fields that carry secrets**, not the entire playbook config.
4. Raw reveal is **superAdmin-only** and audited.
5. Migrate detectable literal secrets to references where possible; require rotation for known
   literals where no safe automatic conversion exists.

## Goals

- Stop brute-force attempts against `POST /api/v1/login` without enabling account enumeration or
  trusting client-supplied proxy headers by default.
- Bound attachment resource consumption per request and per case, with deterministic batch behavior.
- Stop normal API/UI reads from returning raw playbook secret values while preserving execution and
  edit workflows.

## Non-goals

- No UI login lockout redesign.
- No new database tables or model fields.
- No attachment blob backfill.
- No relaxation of viewer denial on playbooks.
- No new third-party dependency.
- No history rewrite or force-push.

## Architecture

- **Backend:** Django 5.x + DRF + existing cache/Redis backend.
- **Database:** PostgreSQL remains source of truth; no new relational schema.
- **Frontend:** existing Django templates + HTMX/Tailwind; only M3 adds a reveal modal.
- **Automation:** existing `Playbook.config` JSON field remains; secret references are strings resolved
  at execution time.
- **ADR references:**
  - ADR-004: superAdmin break-glass visibility and audit expectations.
  - ADR-011: playbook script/action contract.
  - Existing secret-hygiene rules in `AGENTS.md §5`.
  - No new ADR is proposed; if `${env:NAME}` becomes a broad public config contract, record a follow-up
    ADR in the implementation wave.

## Database schema

No new tables or columns.

- S3 uses cache keys only:
  - `login_fail:api:{username}:{ip}:count`
  - `login_fail:api:{username}:{ip}:lock`
- S5 computes caps from existing `Attachment` rows (`case`, `size`, `path`).
- M3 keeps secrets/references inside `Playbook.config` JSON. A conservative data migration may rewrite
  high-confidence literal secret values to references and add non-secret field metadata; no schema
  change is required.

## API contracts

### `POST /api/v1/login`

- Unchanged success: `200` + `OutputUser` + session cookie.
- Ordinary bad credentials: existing stable `400` envelope.
- Locked attempt: typed `429` with a generic message and `Retry-After`; no username echo.
- DRF global `AnonRateThrottle` remains active. Its 429 may still occur at very high volume; tests
  should isolate lockout from the global throttle with distinct username/IP buckets.

### `POST /api/v1/case/{idOrNumber}/attachments`

- Per-file cap remains `ATTACHMENT_MAX_BYTES`.
- Additional per-request caps: count and total bytes.
- Additional per-case caps: count and total bytes.
- Count violations return `400`; byte violations return `413`.
- Any rejected batch writes zero rows and zero permanent blobs.
- Response shape for accepted batches remains TheHive-style `{"attachments": [...]}`.

### Playbook reads and reveal

- Normal API/UI reads return masked config.
- Secret references remain visible as `${env:VAR_NAME}` so they can round-trip through edit forms.
- Literal legacy values in secret-bearing fields render as `<redacted>` and are flagged for rotation.
- A dedicated superAdmin-only reveal path may return raw values once, with `Cache-Control: no-store`.
- Reveal audit records field names only, never values.

## UI/UX

- S3: no UI change.
- S5: UI upload failures continue to redirect with a message derived from the API error; add coverage
  for the new quota messages.
- M3:
  - Edit form renders refs/masks instead of raw secret values.
  - Detail page renders masked config.
  - SuperAdmin-only reveal uses the existing dark-theme `<dialog>` modal pattern with Esc close,
    Tab trap, and an accessible name.
  - Revealed values use no-store headers and are not persisted in DOM state after navigation.

## Phases and acceptance criteria

### Phase 0 — Shared configuration and documentation baseline

**T0.1 — Add settings and placeholders**

Files:
- `amalthea/settings/base.py`
- `amalthea/settings/prod.py`
- `.env.example`
- `docs/spec/api.md`
- `docs/spec/identity-auth.md`
- `docs/spec/automation.md`
- `docs/spec/data-model.md`
- `docs/spec/deviations.md`

AC:
- `AMALTHEA_TRUSTED_PROXY_COUNT` defaults to `0`.
- Login settings default to 5 attempts / 900s window / 900s lockout.
- Attachment settings default to the agreed caps.
- `.env.example` contains placeholders/defaults only.
- Production refuses `LocMemCache` for the default cache because cross-worker lockout requires shared
  state.
- Docs describe the new response contracts and secret-reference syntax.

Failure mode:
- Remove one setting or restore `LocMemCache` in prod settings; the relevant settings/conformance test
  must fail.

### Phase 1 — S3 API login hardening

**T1.1 — Shared client-IP policy**

Files:
- `identity/ratelimit.py`
- `amalthea/settings/base.py`
- `identity/audit.py` if needed for a shared helper

Implement `REMOTE_ADDR` by default. When `AMALTHEA_TRUSTED_PROXY_COUNT > 0`, validate XFF entries with
`ipaddress` and choose the right-most untrusted hop, falling back to `REMOTE_ADDR` on short/invalid
chains. Mirror MCP semantics but use the global setting name.

AC:
- With proxy count `0`, a spoofed `X-Forwarded-For` does not change the lockout bucket.
- With count `1`, the expected trusted-proxy chain selects the right-most untrusted client IP.
- Invalid/short chains fall back to `REMOTE_ADDR`.
- DRF `NUM_PROXIES` is set from the same setting.

Failure mode:
- Restore first-XFF trust; spoofed-XFF test must fail.

**T1.2 — API lockout helpers**

File: `identity/ratelimit.py`

Add API-specific helpers keyed on canonical username + effective IP. Use atomic cache increment and a
separate lockout key with its own TTL. Count malformed/missing identifiers under an IP-only sentinel
bucket so attackers cannot bypass counting by omitting the username. Reset both keys on successful
login only after full authentication and org validation.

AC:
- Five failures create a lockout.
- The sixth attempt receives typed `429` with `Retry-After`.
- Lockout lasts 900s by default.
- Different username or different IP has a separate bucket.
- Successful login resets the same bucket.
- No password or raw credential is written to cache, audit, logs, or response.

Failure mode:
- Replace atomic increment with non-atomic get/set or drop the lockout key; concurrency/key tests must
  fail.

**T1.3 — Wire into `POST /api/v1/login`**

File: `compat/views.py`

Check lockout before credential validation. Record failures for wrong password, unknown user, wrong
org, and malformed attempts that have an identifiable bucket. Keep ordinary bad credentials as the
existing `400`. Update stale docstrings.

AC:
- Existing successful-login contract remains green.
- Existing bad-credential and foreign-org `400` contract remains green.
- Locked valid credentials still return generic `429`.
- Response never echoes or distinguishes known vs unknown usernames.
- Existing 101st anonymous-request throttle test is adapted to isolate the global DRF throttle from
  the new lockout.

Failure mode:
- Remove the pre-auth lockout check; five-failure-to-429 test must fail.

**T1.4 — Tests and audit**

Files:
- New `tests/conformance/test_api_login_lockout.py`
- `tests/conformance/test_t1_surface.py`
- `tests/conformance/test_authz.py`
- `tests/conformance/test_ui_login_throttle.py` for non-regression only
- `tests/conformance/test_prod_settings.py`

AC:
- Lockout, reset, keying, proxy trust, retry header, and generic-body assertions pass.
- UI login lockout tests remain green unchanged.
- Prod settings test fails if the cache backend is local.

### Phase 2 — S5 attachment aggregate controls

**T2.1 — Canonical MIME extension map**

File: `cases/views/attachments.py`

Define a fixed MIME-to-extension map and derive the allowlist from its keys. Change storage key
generation to use the validated content type, not the client filename.

AC:
- Every allowed content type has exactly one extension.
- A client suffix such as `.exe` on a declared `text/plain` upload stores `.txt`.
- `Attachment.name` keeps the sanitized client basename for download display.
- Legacy paths are untouched.

Failure mode:
- Skip one map entry or keep client-derived suffix; map invariant/storage-path test must fail.

**T2.2 — Aggregate validation**

File: `cases/views/attachments.py`

Before reading all file bytes, reject count-over-limit requests. After per-file validation, reject
batches whose actual total bytes exceed the request cap. Inside `transaction.atomic()`, lock the case
row with `select_for_update()`, recompute per-case count/bytes, and reject before any final blob write.

AC:
- 20 files accepted; 21 rejected with `400`, zero rows, zero blobs.
- Request byte cap at boundary accepted; over boundary rejected with `413`, zero rows, zero blobs.
- Per-case count/byte caps enforce existing rows plus incoming batch.
- Mixed valid/invalid batches write nothing.
- Concurrent uploads cannot exceed per-case caps on PostgreSQL.

Failure mode:
- Change atomic rejection to partial acceptance; zero-row/zero-blob test must fail.
- Remove `select_for_update()`; PostgreSQL concurrency test must fail.

**T2.3 — Settings/docs/tests update**

Files:
- `amalthea/settings/base.py`
- `.env.example`
- `docs/spec/api.md`
- `docs/spec/data-model.md`
- `docs/spec/deviations.md`
- `tests/conformance/test_t2_p3_attachments.py`
- `tests/conformance/test_ui_p1_wiring.py`

AC:
- Cap values are configurable and default to the agreed numbers.
- Existing partial-success batch test is rewritten to the atomic contract.
- UI rejection produces a redirect/message and no persisted attachment.
- No migration is added.

### Phase 3 — M3 playbook secret references and masked reads

**T3.1 — Secret reference module**

New file: `automation/secret_refs.py`

Implement strict `${env:UPPER_SNAKE_VAR}` references for secret-bearing string fields. Add helpers for
validation, field-metadata validation, masking, and environment resolution. Missing environment values
fail closed with a stable `ActionError`; never send or log the placeholder as a secret.

AC:
- Valid refs parse and resolve from environment.
- Invalid ref kinds or invalid variable names are rejected at write time.
- Missing env var fails closed at execution time.
- Resolved values never appear in `output_log`, error text, or audit details.

Failure mode:
- Make resolution fall back to the placeholder string; missing-env/executor redaction tests must fail.

**T3.2 — Config validation and serialization**

Files:
- `automation/playbooks.py`
- `core/serializers/automation.py`
- `automation/views.py`

Accept non-secret `__secretFields` metadata identifying JSON paths that carry secrets. Mask those
fields in all normal API responses, including list and detail. Preserve refs through create/PATCH
round-trips. Do not mask unrelated config fields.

AC:
- API list and detail never contain raw literal secret values.
- `${env:VAR}` refs remain visible in normal responses.
- Literal legacy values render as `<redacted>` and carry a rotation warning.
- Viewer denial remains unchanged.
- Non-secret config fields remain visible exactly as before.

Failure mode:
- Return raw `playbook.config`; masking test must fail.

**T3.3 — UI masking and superAdmin reveal**

Files:
- `ui/views/automation/playbook_config.py`
- `ui/views/automation/playbooks.py`
- `ui/templates/ui/playbook_form.html`
- `ui/templates/ui/playbook_detail.html`
- `ui/static/ui/playbook_form.js` if needed
- Possibly a new reveal partial/modal template

Edit/detail forms render refs/masks and do not clobber stored secrets on no-op POST. Add a
superAdmin-only reveal modal/path with no-store headers and audit action `playbook.secret_revealed`
containing field names only.

AC:
- Analyst/admin detail pages show masked values.
- Reveal is denied for analyst/admin/viewer with the existing uniform refusal pattern.
- SuperAdmin reveal writes an audit row with no secret value.
- Reveal response uses `Cache-Control: no-store`.
- No native `confirm()`/`alert()`/`prompt()`; modal follows `AGENTS.md §6`.

Failure mode:
- Allow non-superAdmin reveal or omit audit; authz/audit test must fail.

**T3.4 — Executor resolution**

File: `automation/executor.py`

Resolve secret refs after placeholder interpolation and before SSRF URL validation/outbound request
construction. Redact resolved values from any error string or `_render()` output.

AC:
- Header/body/URL refs resolve for outbound calls.
- SSRF validation sees the resolved URL.
- Missing env var produces `ActionError` and failed run.
- `output_log` contains method, URL chain with secrets redacted, status, and response body only.

Failure mode:
- Resolve after SSRF check or log resolved headers; redaction/SSRF tests must fail.

**T3.5 — Migration and rollout**

New file: `automation/migrations/0009_playbook_secret_refs.py`

Conservatively scan config for high-confidence secret patterns and known secret-bearing field paths.
Where safe, replace with `${env:...}` refs and add `__secretFields`; otherwise add metadata and mark
the playbook for operator rotation. Reverse migration is a noop because rotation cannot be undone.

AC:
- Migration contains no literal secret values.
- High-confidence provider-token/private-key patterns are converted or flagged.
- Generic ambiguous values are not guessed.
- Docs state that operators must provision env vars before rollout.
- Reverse migration does not restore secrets.

Failure mode:
- Migration writes the literal value into a log or audit row; migration test must fail.

**T3.6 — Tests/docs**

Files:
- New `tests/unit/test_playbook_secret_refs.py`
- `tests/conformance/test_playbook_roundtrip.py`
- `tests/conformance/test_playbook_authoring.py`
- `tests/conformance/test_playbook_tenant_scope.py`
- `tests/conformance/test_playbook_script_ui.py`
- `tests/conformance/test_automation_executor.py`
- `docs/spec/api.md`
- `docs/spec/automation.md`
- `docs/spec/data-model.md`

AC:
- Ref syntax, missing env, masking, round-trip preservation, superAdmin-only reveal, audit redaction,
  and executor no-leak tests pass.
- API/docs describe masked config and rotation workflow.

### Phase 4 — Verification and handoff

- Run targeted suites for each phase.
- Run `make check`, `git diff --check`, secret scan on changed files, and final user-owned full pytest.
- Write one verification report under `docs/verification/` covering all 3 items with R11 failure-mode
  probes.
- Update `TODO.md` and `COMPLETED.md` only after full-suite success.
- Commit/push only after explicit approval.

## Security

- No secret, raw payload, password, or exception text in responses, logs, audit rows, docs, fixtures,
  or commit messages.
- S3 must not introduce username enumeration.
- S3 must not trust client-supplied XFF by default.
- S5 must validate before writing permanent blobs and clean up on ordinary failures.
- M3 must fail closed when a secret reference cannot be resolved.
- SuperAdmin reveal is audited and no-store.
- All destructive/config changes keep role/org checks and uniform refusals.

## Testing

Required new/updated suites:

- `tests/conformance/test_api_login_lockout.py`
- `tests/conformance/test_t1_surface.py`
- `tests/conformance/test_prod_settings.py`
- `tests/conformance/test_t2_p3_attachments.py`
- `tests/conformance/test_ui_p1_wiring.py`
- `tests/unit/test_playbook_secret_refs.py`
- `tests/conformance/test_playbook_roundtrip.py`
- `tests/conformance/test_playbook_authoring.py`
- `tests/conformance/test_playbook_tenant_scope.py`
- `tests/conformance/test_playbook_script_ui.py`
- `tests/conformance/test_automation_executor.py`

Each AC above has a named failure-mode probe. Targeted suites are diagnostics only; full pytest is the
final gate.

## Risks

| Risk | Mitigation |
|---|---|
| Existing cleartext playbooks break after migration if env vars are missing | Document rollout; fail closed; mark for rotation. |
| API clients depend on exact inline config | Wire-contract change documented and pinned by tests. |
| Masked edit forms clobber secrets | Preserve refs on no-op POST; sentinel values are never saved as raw values. |
| Global DRF throttle and custom lockout both emit 429 | Isolate in tests; pin typed lockout envelope. |
| Concurrent attachment uploads exceed caps | `select_for_update()` on case row in PostgreSQL harness. |
| 100 MiB request batch buffers in memory | Keep cap explicit; consider streaming in a follow-up if memory pressure appears. |
| Generic secret strings are not auto-detectable | Metadata marks known fields; ambiguous literals require operator rotation. |
| UI login behavior diverges from API login | Explicitly non-goal; document the difference. |

## Open Questions

None blocking at plan level.

Operational dependency: before M3 rollout, operators must inventory/provision environment variables for
playbooks that currently contain literal secrets. The migration can flag and convert high-confidence
cases but cannot safely infer every credential.

## Implementation progress

- **2026-11-28 — approved.** User approved the plan and directed implementation of the no-open-question
  items.
- **S3 — complete (targeted-verified).** `identity/ratelimit.py`, `compat/views.py`, settings/prod
  guards, `.env.example`, and API/identity docs updated. New `test_api_login_lockout.py` plus updated
  `test_t1_surface.py`/`test_prod_settings.py`. Targeted: 353 passed. Failure modes pinned by the
  spoofed-XFF and lockout-removal tests.
- **S5 — complete (targeted + Postgres harness verified).**
  - Production: `cases/views/attachments.py` (fixed MIME→canonical-extension map, canonical storage
    suffix, per-request count/byte caps before storage, per-case caps under
    `Case.objects.select_for_update()` inside `transaction.atomic()`, atomic whole-batch rejection).
  - Settings/env/docs: `amalthea/settings/base.py`, `.env.example`, `docs/spec/api.md`,
    `docs/spec/data-model.md`, `docs/spec/deviations.md`, `docs/spec/identity-auth.md`.
  - Tests: `test_t2_p3_attachments.py` (at-cap acceptance, over-cap 400/413, per-case caps,
    atomic zero-row/zero-blob rejection, canonical suffix), `test_ui_p1_wiring.py` (UI over-cap
    redirect + message + no persisted row/blob), new `test_attachment_concurrency_pg.py`
    (Postgres-only lock serialization + R11 no-lock failure mode).
  - Evidence: SQLite targeted `58 passed, 2 skipped`; Postgres harness
    `POSTGRES_TEST_DB_NAME=$POSTGRES_TEST_NAME pytest --ds=amalthea.settings.test_pg --reuse-db
    tests/conformance/test_attachment_concurrency_pg.py` → `2 passed, 1 warning`.
- **M3 residual — in progress.** `automation/secret_refs.py` + validator/serializer/executor slices
  are started; UI reveal/masking round-trip, migration, docs, and M3 test coverage remain.
  **M3 is not complete and must not be treated as verified.**
