# Verification Report: open TODO items without open questions

Plan: `docs/planning/PLAN-2026-11-28-non-question-open-items.md`
Verified: 2026-11-28
Status: Pass. Final full suite is green.

## Summary

- Total ACs: 7
- Met: 7
- Not Met: 0
- Deviated: 0
- Focused suite: `114 passed in 119.74s`
  (`test_alert_tag_add_regressions.py`, `test_ui_case_verdict.py`, `test_ui_p1_wiring.py`,
  `test_ui_urls_smoke.py`, `test_viewer_reads.py`)
- Tenant route suite: `15 passed in 108.65s`
- Static gates: `make check`, `git diff --check`, secret scan clean (18 of 19 changed paths scanned;
  the deleted template no longer exists).
- Final user-run full suite: **4530 passed, 3 skipped, 15 warnings, 2 subtests passed in 708.44s**.
  Skips are the known Postgres-only planner/case-numbering cases; warnings are the pre-existing
  naive-datetime fixtures and tracked CSS-token follow-up.

## Criterion-by-Criterion

### AC1 — §14.4 no-action closeout
- **Status:** Met
- **Evidence:** `TODO.md` marks §14.4 closed with the approved global-tag-catalog rationale from
  `PLAN-2026-11-24-alert-tag-picker-parity.md §12`.
- **Failure-mode demonstration:** the closeout note is literal text; removing it leaves the old
  unchecked/moot claim and is caught by the TODO closeout review.

### AC2 — UI alert tag add/remove writes AuditLog rows
- **Status:** Met
- **Evidence:** `alerts/tagging.py` writes alert-targeted audit rows for real tag-set changes;
  `test_ui_tag_add_is_audited_and_emits_one_linked_case_event`,
  `test_ui_tag_remove_is_audited_and_emits_one_linked_case_event`, and
  `test_unlinked_alert_tag_add_is_audited_without_case_event` pass.
- **Failure-mode demonstration:** `test_failure_mode_probe_without_audit_write` patches out
  `AuditLog.objects.create` and proves the link is still written while the audit row disappears —
  exactly the condition that fails the real assertion.

### AC3 — linked-alert tag writes emit one case timeline event
- **Status:** Met
- **Evidence:** the same service transaction calls `append_timeline_event(kind="tags-changed")` only
  when `alert.case_id` is set and the tag set changed. UI add/remove and API link tests pass.
- **Failure-mode demonstration:** `test_failure_mode_probe_without_case_event` patches out the
  ledger call and proves the tag link remains while the timeline event disappears. An unlinked-alert
  test proves the inverse: no unconditional event.

### AC4 — API and UI preserve current contracts
- **Status:** Met
- **Evidence:** existing P1 alert-tag regressions all pass unchanged; API `/tag` still returns 200,
  `/tag/add` still returns 201/400, and the UI still redirects with its existing messages.
- **Failure-mode demonstration:** status-code and dedupe assertions in
  `test_alert_tag_add_regressions.py` fail if either contract is altered.

### AC5 — §14.7 docs/tests
- **Status:** Met
- **Evidence:** stale plan reference corrected in TODO; `docs/spec/api.md` documents supported
  `/alert/<id>/tag` observability; UI/API audit, linked/unlinked ledger and R11 probes added.
- **Failure-mode demonstration:** the audit and ledger probes above disable each observability path
  independently; the real tests would fail. `/tag/add` remains intentionally undocumented because
  AC4 requires no contract change and §14.8 is still open.

### AC6 — orphaned routes removed safely
- **Status:** Met
- **Evidence:** both URL names, views, exports and the standalone template are removed;
  `test_orphaned_attachment_routes_are_removed` passes;
  `test_case_detail_attachment_tab_renders` and the viewer test now cover the case-detail tab.
- **Failure-mode demonstration:** if either name returns to the resolver,
  `test_orphaned_attachment_routes_are_removed` fails; if the case-detail tab loses the panel,
  `test_case_detail_attachment_tab_renders` and the viewer assertion fail.

### AC7 — TODO/COMPLETED hygiene
- **Status:** Met
- **Evidence:** in-scope items are checked with notes; `COMPLETED.md` has a closeout entry; stale
  priority rows for §10.12 follow-ups, §13 and orphaned routes were removed; §14.12 now records its
  explicit-approval gate.
- **Failure-mode demonstration:** the priority table is the declared source of truth; leaving any
  closed row in it is caught by review against the detailed checked sections.

## Domain-expert gate

| Phase | Reviewer | Decision | Notes / residual risk |
|---|---|---|---|
| Plan | planner | Pass | Scope limited to decision-free items; destructive and ambiguous work excluded. |
| Implementation | planner | Pass | No schema/API-shape changes; tag writes remain in one transaction with audit/ledger. Residual: alert-tag audit rows target `Alert`, not `Case`, so the case Audit tab does not show them; the linked-case ledger event does. |
| Verification | planner | Pass | Focused and tenant suites green; R11 probes demonstrate both observability failure modes. |
| Handoff | planner | Pass | Static gates clean, user-run full suite green; implementation commit `b762bb84`. |

## Failure claims

None made in this wave.

## Recommendations

- No further test gate remains for this wave; the user-run full suite is green.
- §14.12 needs explicit maintainer approval before any history rewrite; no rewrite was attempted.
