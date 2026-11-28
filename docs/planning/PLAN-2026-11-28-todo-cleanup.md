# Plan: TODO.md open-only cleanup

Date: 2026-11-28
Status: Approved by user request to “do a cleanup pass”.

## Summary

Rewrite `TODO.md` so it contains only genuinely open work. Move the few completed narratives that
are not fully represented in `COMPLETED.md`, then remove all closed/historical checkboxes, prose,
and stale “pending” claims from `TODO.md`.

## In scope

- Preserve open work:
  - S3/S5 + M3 security residual.
  - §8.5 mutation-coverage scope.
  - §14.3, §14.8, §14.12.
  - §16.6.
  - §26 RDAP backlog with Q1–Q5.
  - Explicitly deferred follow-ups: token reap Postgres harness, fuzzy-similarity Postgres timing /
    async computation, per-source list-sort config.
- Move to `COMPLETED.md` before deleting from TODO:
  - §7.5 incident narrative and the three rules it produced.
  - §10.7 Custom-tab closeout evidence.
  - §11.4 “Fixed in P3 / Accepted (Info)” notes.
- Remove closed/historical blocks for §5, §6, §7, §10, §11, §12, §13, §15 and the completed halves
  of §14/§16.

## Non-goals

- No schema, code, API, UI, or test changes.
- No commit or push unless requested separately.
- No re-litigation of closed decisions.

## Acceptance criteria and failure-mode probes

### AC1 — TODO contains only open work
- `TODO.md` has no `- [x]` or `- [~]` entries and no completed-section history.
- **Failure mode:** a guard grep for `^- \[x\]` or `^- \[~\]` must return zero matches.

### AC2 — no stale completion/pending language
- No “full `pytest` pending”, “commit pending”, “CI remains red”, or superseded suite counts remain
  in completed narrative.
- **Failure mode:** a guard grep for those phrases in `TODO.md` must return zero matches.

### AC3 — all genuinely open items survive
- The rewrite preserves every open item identified in the audit, including the three deferred
  follow-ups that were previously only mentioned inside completed blocks.
- **Failure mode:** compare an explicit expected-item list against the rewritten TODO; missing any
  expected string fails the check.

### AC4 — lost history is recorded before removal
- The §7.5 incident narrative, §10.7 Custom-tab closeout, and §11.4 accepted-info notes are added
  to `COMPLETED.md`.
- **Failure mode:** doc guard checks for the moved headings/strings in `COMPLETED.md`.

### AC5 — §26 remains intact
- §26 still contains status, goals, non-goals, T1–T4/ACs, Q1–Q5 and next action.
- **Failure mode:** doc guard checks for `26.5 Open questions` and all five `Q1`–`Q5` labels.

### AC6 — static gates
- `git diff --check` and secret scan are clean.
- **Failure mode:** either gate failing blocks closeout.

## Security

- No secrets added to docs.
- No history rewrite; §14.12 remains open and approval-gated.

## Testing

Docs-only wave. Static gates are the primary gate; final full pytest is user-owned if the standard
is applied strictly.

## Risks

- Over-aggressive deletion could lose context that is still useful for an open item. Mitigate by
  preserving explicit open-item bodies and moving the three identified historical narratives.
- §26 is long but unresolved; keep it verbatim rather than summarizing away ACs.
