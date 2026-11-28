# Plan: Close TODO items without unresolved questions

Date: 2026-11-28
Status: Implemented and verified 2026-11-28; user-run full suite green.

## Summary

Close the open TODO items that already have a confirmed decision or a concrete, unambiguous
implementation path. Do not change contracts whose decisions are explicitly open.

### In scope

- **14.4** — close as moot: global tag catalog decision is already approved.
- **14.6** — give alert-tag writes case-tag observability parity: `AuditLog` plus linked-case
  `tags-changed` ledger/WebSocket event.
- **14.7** — correct the stale plan/reference, document the supported tag endpoint contract, and
  broaden tests for the observability paths.
- **Orphaned routes** — remove the unreachable standalone case-attachment list and the broken
  detail route, their view/template/exports, and stale test pins.
- **TODO hygiene** — remove stale priority rows for work already checked closed, and record all
  closures in `COMPLETED.md`.

### Out of scope — unresolved questions or approval gates

- **8.5** — mutation coverage scope is undefined.
- **14.3** — idempotency contract is undecided.
- **14.8** — fate of `/alert/{id}/tag/add` is undecided.
- **16.6** — empty-payload rendering policy is undecided.
- **S3 / M3 residual** — authorization and secret-handling policy calls are undecided.
- **S5** — aggregate limits, failure semantics, MIME map, display-name behavior and backfill are
  undecided.
- **14.12** — purging the `.swp` blob rewrites 72+ commits on public `main`; requires explicit
  maintainer/user approval.
- **§26** — RDAP playbook has five unconfirmed questions.

## Goals

- Alert tag writes are observable in the same way as case tag writes: audit history is truthful,
  linked cases receive a timeline event, and the UI syncs across analysts.
- No API status-code or idempotency contract changes.
- Remove dead attachment UI surface without reducing viewer access to evidence through the real
  case-detail Attachments tab.
- Leave TODO.md reflecting actual open work.

## Non-goals

- No schema, migration, model, or API response-shape changes.
- No changes to import/triage automatic tag assignment paths.
- No history rewrite.
- No attachment aggregate caps or storage-key extension policy.

## Architecture / implementation

### Alert tag observability

Add a small service in `alerts/tagging.py` that wraps tag mutation in `transaction.atomic()`:

- resolve/create `Tag` rows using shared normalization;
- create/delete `AlertTagLink` rows;
- write `AuditLog(target_type="Alert", target_id=str(alert.id), target_org=alert.owner_org, ...)`
  with non-secret tag-name details;
- if `alert.case_id` is set and the tag set changed, call
  `append_timeline_event(alert.case, kind="tags-changed", metadata=...)`.

Wire the existing UI and API tag endpoints through the service, preserving current redirects,
messages, status codes, and idempotency behavior. Case tags only emit a case-room ledger frame;
do not add an org refresh frame.

### Orphaned attachment routes

Remove:

- `ui-case-attachment-list` URL, view, export and standalone template;
- `ui-case-attachment-detail` URL, view and export.

Replace tests that used the standalone list as viewer evidence with case-detail Attachments tab
coverage. Update tenant-route skip/config tables and deviations.

### API/tests/docs

- Document only the supported `/api/v1/alert/<alertId>/tag` contract already implemented; do not
  document `/tag/add` while §14.8 remains open.
- Correct the stale plan reference in TODO §14.7 to
  `docs/planning/PLAN-2026-11-24-alert-tag-picker-parity.md`.
- Add mutation-style probes that remove each new observability call and fail a focused test.

## Acceptance criteria and failure-mode probes

### AC1 — §14.4 no-action closeout
- TODO marks §14.4 closed with the approved global-catalog rationale.
- **Failure mode:** a doc guard that requires the new closeout note fails when the note is removed.

### AC2 — UI alert tag add/remove writes AuditLog rows
- Adding/removing a tag through the UI creates exactly one alert-targeted `AuditLog` row with
  actor, org, IP, and tag names; no raw request body or secret is logged.
- **Failure mode:** tests assert log absence and details; removing the service audit write fails them.

### AC3 — linked-alert tag writes emit one case timeline event
- For a linked alert, add/remove emits one `tags-changed` ledger event with alert/tag metadata.
- For an unlinked alert, no ledger event is emitted.
- **Failure mode:** removing the `append_timeline_event` call fails the linked-alert test; adding it
  unconditionally fails the unlinked-alert test.

### AC4 — API and UI preserve current contracts
- Existing UI redirect/message behavior and API status codes/dedupe behavior remain unchanged.
- **Failure mode:** existing regression tests and new status-code assertions fail on changes.

### AC5 — §14.7 docs/tests
- Stale plan reference is corrected; supported API endpoint is documented; observability and tenant
  tests are broadened.
- **Failure mode:** doc-presence guard fails when reference or endpoint contract is removed; mutation
  probes fail when observability calls are removed.

### AC6 — orphaned routes removed safely
- Both URL names are absent from `ui/urls.py`; views/exports/template are removed; no template or
  test expects them. Viewer evidence remains available in the case-detail Attachments tab.
- **Failure mode:** url smoke test fails if names reappear; viewer test fails if tab coverage is
  removed.

### AC7 — TODO/COMPLETED hygiene
- In-scope items are checked in TODO and recorded in COMPLETED; stale priority rows for closed work
  are corrected; exclusions remain listed with reasons.
- **Failure mode:** doc guard checks for required closeout strings and fails if any are removed.

## Security

- Audit metadata contains tag names and identifiers only.
- No credentials, raw request bodies, payload dumps, or exception text in logs/tests/docs.
- No history rewrite performed.

## Testing

Targeted suites:

```bash
.venv/bin/pytest -q \
  tests/conformance/test_alert_tag_add_regressions.py \
  tests/conformance/test_ui_alert_detail_tags.py \
  tests/conformance/test_ui_case_verdict.py \
  tests/conformance/test_realtime.py \
  tests/conformance/test_realtime_org.py \
  tests/conformance/test_tenant_scoping/test_routes.py \
  tests/conformance/test_ui_p1_wiring.py \
  tests/conformance/test_ui_urls_smoke.py \
  tests/conformance/test_viewer_reads.py \
  tests/conformance/test_viewer_affordances.py
```

Final user-run full suite: `4530 passed, 3 skipped, 15 warnings, 2 subtests passed in 708.44s`.
Static gates: `make check`, `git diff --check`, secret scan clean.

## Risks

- Audit rows target `Alert`, not `Case`; the case Audit tab filters to `target_type="Case"`, so alert
  tag audit entries remain on the alert audit surface. This matches existing alert status/close
  behavior and is recorded as residual risk.
- Removing typed URLs is a compatibility break for bookmarked/deep-linked clients; no in-app
  consumer exists. Record in deviations.
- Alert tag API `/tag/add` behavior remains intentionally undocumented because §14.8 is open.

## Domain-expert gate

| Phase | Reviewer | Decision | Notes / residual risk |
|---|---|---|---|
| Plan | planner | Pass | Scope limited to decision-free items; destructive and ambiguous work excluded. |
| Implementation | planner | Pass | No schema/API-shape changes; tag writes remain in one transaction with audit/ledger. Residual: alert-tag audit rows target `Alert`, not `Case`; the linked-case ledger event carries the case-side signal. |
| Verification | planner | Pass | Focused suite 114 passed, tenant route suite 15 passed, static gates clean; R11 probes demonstrate both observability failure modes. |
| Handoff | planner | Pass | User-run full suite green; implementation commit `b762bb84`. |
