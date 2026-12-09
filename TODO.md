# TODO — Amalthea

Open work only. Shipped work and closed-item history live in [`COMPLETED.md`](./COMPLETED.md).
Last updated: 2026-12-07 — full suite green at **4717**; §8.5 closed.
Latest user-run full suite: **4717 passed, 8 skipped, 15 warnings, 2 subtests passed in 1359.81s (0:22:39)**.
The 14 naive-datetime warnings from the raw-click-map tests are fixed; the next run should report **1 warning**.

---

| Priority | Item | Description | Impact |
|----------|------|-------------|--------|
| **1** | **UI undefined-component-class backlog** | 72 project component classes referenced in templates have no rule in `app.css` (`modal-*`, `token-*`, `pager-sizes`, `readonly-value`, …), so e.g. modals render on native `<dialog>` defaults. Surfaced by `test_pre_existing_undefined_component_classes_are_reported`; grew from 42 at 2026-10-19. Fixing needs a design decision, not ad-hoc rules. | **Low** — visual/UX debt, non-failing warning. |

Add new work here as a numbered section with a priority row when it is prioritized. Deferred-by-decision
follow-ups and accepted residuals are not open work; they are recorded where the decision was made —
[`COMPLETED.md`](./COMPLETED.md), [`docs/spec/deviations.md`](./docs/spec/deviations.md), and the
`docs/verification/` reports.
