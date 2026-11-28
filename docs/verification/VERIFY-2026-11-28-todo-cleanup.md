# Verification Report: TODO.md open-only cleanup

Plan: `docs/planning/PLAN-2026-11-28-todo-cleanup.md`
Verified: 2026-11-28
Status: Pass.
Implementation commit: `ad9c4e75`.

## Summary

- Total ACs: 6
- Met: 6
- Not Met: 0
- Deviated: 0
- Wave is documentation-only; no application code changed.

## Criterion-by-Criterion

### AC1 — TODO contains only open work
- **Status:** Met
- **Evidence:** `TODO.md` was rewritten with only open priority rows and unchecked action items.
- **Failure-mode demonstration:** `rg '^- \\[(x|~)\\]' TODO.md` returns zero matches; adding a
  checked item would fail the cleanup guard.

### AC2 — no stale completion/pending language
- **Status:** Met
- **Evidence:** no “full `pytest` pending”, “commit pending”, “CI remains red”, or superseded
  completed-suite counts remain in `TODO.md`.
- **Failure-mode demonstration:** `rg 'pending|CI itself remains red' TODO.md` returns zero matches
  except the intentional §26 “not yet confirmed” backlog wording; any reintroduced stale phrase
  would be caught by review.

### AC3 — all genuinely open items survive
- **Status:** Met
- **Evidence:** preserved S3/S5/M3 residual, §8.5, §14.3/14.8/14.12, §16.6, the Postgres token-reap
  harness, fuzzy-similarity timing/config decisions, and §26.
- **Failure-mode demonstration:** expected-item guard checks each preserved item string; removing
  any one fails the check.

### AC4 — lost history is recorded before removal
- **Status:** Met
- **Evidence:** `COMPLETED.md` gained a “Moved from TODO.md during the 2026-11-28 open-only cleanup”
  section containing the §7.5 incident, §10.7 Custom-tab evidence, and §11.4 accepted-info notes.
- **Failure-mode demonstration:** guard checks for all three moved headings/strings in
  `COMPLETED.md`; removing any one fails the check.

### AC5 — §26 remains intact
- **Status:** Met
- **Evidence:** full §26 summary, goals, non-goals, T1–T4/ACs, Q1–Q5 and next action are preserved.
- **Failure-mode demonstration:** guard checks for `26.5 Open questions` and each `Q1`–`Q5` label;
  truncating §26 fails the check.

### AC6 — static gates
- **Status:** Met
- **Evidence:** `git diff --check` clean; `scripts/secret-scan.sh --files` reported
  “clean — no secrets in 4 of 4 file(s)”; doc guards reported
  `CHECKED_OR_PARTIAL=OK`, `STALE_PENDING=OK`, `EXPECTED_ITEMS=OK`, `MOVED_HISTORY=OK`.
- **Failure-mode demonstration:** any checked/partial checkbox, stale pending phrase, missing open
  item, missing moved history, whitespace error, or secret-pattern hit fails the relevant guard.

## Domain-expert gate

| Phase | Reviewer | Decision | Notes / residual risk |
|---|---|---|---|
| Plan | planner | Pass | Explicit preserve/move/delete inventory from the audit. |
| Implementation | planner | Pass | Manual rewrite plus moved history; no app code changed. |
| Verification | planner | Pass | Failure-mode probes are textual/guard-based. |
| Handoff | planner | Pass pending commit | No full pytest requested for docs-only wave; static gates are the gate. |

## Failure claims

None made in this wave.

## Recommendations

- Keep `TODO.md` open-only; put all future closeout notes directly in `COMPLETED.md`.
- §14.12 remains approval-gated; no history rewrite was attempted.
