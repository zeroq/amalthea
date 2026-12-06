# Verification — Priority 1 security follow-ups (S3, S5, M3)

**Date:** 2026-12-06  
**Plan:** `docs/planning/PLAN-2026-11-28-priority-1-security-followups.md` (approved 2026-11-28)  
**Scope:** S3 API login hardening, S5 attachment aggregate controls, M3 playbook secret refs/masking/reveal.  
**Full suite (user-run, final gate):** `4602 passed, 8 skipped, 15 warnings, 2 subtests passed in 763.08s (0:12:43)`.

## S3 — API login hardening

**AC evidence**
- Per-account+IP lockout (Django cache/Redis atomic counters): 5 failures / 15 min window / 15 min lockout; success resets counter (`identity/ratelimit.py`, `compat/views.py`).
- Lockout returns `429` + `Retry-After`; bad creds remain `400` with generic `AuthenticationError` (no enumeration / no remaining-attempts leak). Throttle scope remains `login`.
- Proxy trust: default ignores `X-Forwarded-For` (`REMOTE_ADDR` only); `AMALTHEA_TRUSTED_PROXY_COUNT>0` trusts rightmost trusted client IP; DRF `NUM_PROXIES` synced (`amalthea/settings/base.py`, `amalthea/settings/prod.py`, `.env.example`).
- Docs: `docs/spec/api.md`, `docs/spec/identity-auth.md`.

**R11 failure mode / probes**
- Threshold/response contract: `tests/conformance/test_api_login_lockout.py` asserts 4 wrong creds => 400, 5th => 429 with `Retry-After`; wrong password after lockout still 429 (no oracle); different username/IP not locked out.
- XFF spoofing default: test proves spoofed `X-Forwarded-For` does not lock out a different real `REMOTE_ADDR` when `AMALTHEA_TRUSTED_PROXY_COUNT=0`.
- Trusted-proxy mode: test (`TRUSTED_PROXY_COUNT=1`) proves lockout keys on trusted client IP.
- Reset-on-success: counter cleared after successful login (subsequent wrong attempts restart window).
- Config fail-closed: `test_prod_settings.py` covers lockout/proxy settings wiring.

## S5 — Attachment aggregate controls

**AC evidence**
- Per-request/per-case caps (defaults 20 files / 100 MiB request; 200 files / 1 GiB case), configurable (`amalthea/settings/base.py`, `.env.example`).
- Validation before permanent storage; whole batch atomic (`transaction.atomic()`): count reject => `400 AttachmentTooLarge`, byte reject => `413 AttachmentTooLarge`; no rows/blobs on reject.
- Canonical extension derived from validated content type (fixed allowlist); client filename/suffix never selects storage path; stored basename sanitized (`cases/views/attachments.py`).
- New uploads only; existing blobs not backfilled. Docs updated (`docs/spec/api.md`, `docs/spec/data-model.md`, `docs/spec/deviations.md` P3-1/P3-4).

**R11 failure mode / probes**
- Atomic batch: `test_t2_p3_attachments.py::test_upload_is_atomic_when_a_later_file_is_invalid` (invalid later file => zero rows/blobs).
- Canonical ext / no client-suffix trust: `test_malicious_extension_is_neutralized_by_content_type` (`evil.exe` + text/plain stored as `.txt`, served as attachment).
- Request caps: count at-cap accepted (201) / over-cap rejected (400) with zero rows/blobs; byte at-boundary accepted / over 413 with zero rows/blobs.
- Per-case caps: seeded existing totals force reject with zero new rows/blobs (count + byte boundary cases).
- UI wiring: `tests/conformance/test_ui_p1_wiring.py` over-cap upload => redirect + "Upload failed", zero rows/blobs.
- PG race (real `SELECT FOR UPDATE`): `tests/conformance/test_attachment_concurrency_pg.py` proves concurrent uploads cannot exceed case file cap (one 201/one 400/one row) and R11 failure-mode control without lock exceeds cap (both 201). PG harness run targeted during implementation (`2 passed`); PG cases skipped in SQLite full suite (expected).

## M3 — Playbook secret references and masked reads

**AC evidence**
- Strict `${env:UPPER_SNAKE_VAR}` refs + `__secretFields` metadata; validation rejects malformed refs/unsupported paths; python actions reject secret metadata (`automation/secret_refs.py`, `automation/playbooks.py`).
- Normal API/UI reads mask literal secret values as `<redacted>`; refs remain visible; `secretsNeedRotation` flags literal secrets; no raw secret values returned by list/detail (`core/serializers/automation.py`, UI templates/views).
- Round-trip preservation: masked/redacted submitted values restore stored secret/ref (API PATCH masked config; UI edit preserves on no-op/blank masked field) (`automation/views.py`, `ui/views/automation/playbook_config.py`).
- SuperAdmin-only reveal (`ui-playbook-reveal`) returns raw values with `Cache-Control: no-store`/no-cache/no-referrer/nosniff; audited as `playbook.secret_revealed` with field names only (no values). Non-superAdmin gets uniform 404 (`ui/views/automation/playbooks.py`, `identity/audit.py`, `ui/urls.py`, templates/modal).
- Executor resolves refs just-in-time (after interpolation for whole-field refs) before SSRF/request build; missing/invalid refs fail closed (`ActionError`); resolved secrets redacted from output_log/errors/task failure paths (`automation/executor.py`, `automation/tasks.py`).
- Conservative migration `automation/migrations/0009_playbook_secret_refs.py`: marks credential-like/high-confidence secret values; converts literal->env ref only on exact unambiguous env-value match; otherwise keeps literal but marks for rotation; no secret logging; reverse noop.
- Docs: `docs/spec/api.md`, `docs/spec/automation.md`, `docs/spec/data-model.md`.

**R11 failure mode / probes**
- Masking/redaction: `tests/unit/test_playbook_secret_refs.py` (valid ref resolve, invalid ref forms rejected, missing env fails closed without env-name leak in value, masking keeps refs/unrelated visible, header inference, dotted header path round-trip, stale metadata dropped) and `tests/conformance/test_playbook_secret_refs.py` (API list/detail never contain literal; ref stays visible; invalid ref rejected/not persisted).
- Round-trip preservation: API PATCH of masked read preserves stored literal; UI no-op edit preserves literal.
- Reveal authz/audit/no-store: parametrized non-superAdmin roles => 404 and no audit row; superAdmin reveal returns raw value + `Cache-Control: no-store`, audit contains field names only and not the secret value; missing env reported as not configured.
- Executor no-leak / fail-closed: resolved header ref used for outbound call but redacted from output; SSRF guard sees resolved URL (`${env:...}` -> metadata IP blocked); missing env fails run and error/output do not contain env name/secret.
- Migration: unit tests cover exact-env-match conversion, unmatched literal flagged for rotation (no value logged), high-confidence token body flagged, already-declared refs preserved.

## Residual / operator notes
- S3 lockout is per `username+IP` and API-login only (not UI session login). Trusted-proxy mode must only be enabled behind a trusted proxy that overwrites `X-Forwarded-For`.
- S5 applies to new uploads only; no existing blob backfill/rename.
- M3: operators must provision env vars for existing literal playbook secrets before/with rollout; migration does not guess ambiguous values. Unresolved literals remain masked and flagged (`secretsNeedRotation`) until rotated/replaced by `${env:...}` refs.
