# PLAN-2026-12-09 — Undefined component-class remediation

Status: approved-in-principle (operator directed: style per dark theme)
Owner: planner
Scope: `ui/static/ui/app.src.css`, `ui/static/ui/modal.css`, `tests/conformance/test_ui_css_tokens.py`,
11 template call sites (alias removal), `TODO.md`

## Summary

The layout wave left a non-fatal `UserWarning` reporting "72 project component classes referenced
in templates but not defined in `app.css`". Two false-positive sources inflated that number:

1. **Stylesheet scope.** `base.html` loads `ui/static/ui/modal.css` in addition to `app.css`, but
   `_defined_class_selectors` scanned only `app.css`. 18 of the 72 (`.modal*`, `.token-display`,
   `.choice`, `.target-org`, `.blockers-warning`, …) are fully styled in `modal.css`.
2. **Attribute-extraction bug.** `_ATTR_RE = class="([^"]*)"` truncates a class attribute at the
   first `"`, which occurs *inside* a template expression:
   `class="task-due{% if task.due_date|date:"U" < now_u %} is-overdue{% endif %}"`. The truncated
   fragment then leaks `date` and `due_date` as phantom classes.

Real backlog: **52** classes. This plan gives every one a rule that uses the existing dark-theme
tokens, removes pure aliases in favour of existing components, fixes three undefined `--color-*`
tokens in `modal.css`, and converts the informational warning into a hard guard so the debt cannot
regrow.

## Goals

- Every literal component class referenced by a template is defined in a shipped stylesheet
  (`app.css` or `modal.css`).
- The two false-positive sources are fixed and covered by focused tests.
- Styling is consistent with the dark theme: existing tokens (`--color-bg*`, `--color-line*`,
  `--color-text*`, `--color-accent`, `--color-ok/warn/err`, `--radius`, `--gap`), semantic colour is
  always paired with a text label, keyboard focus rings unchanged.
- `TODO.md` no longer carries a "72 classes" item.

## Non-goals

- No redesign of existing surfaces; no new colour tokens unless a missing semantic role genuinely
  needs one (none expected).
- No JavaScript changes.
- No change to the generated-artifact workflow: `app.css` is still rebuilt with `make css`.
- No coverage of classes injected only from JavaScript (the guard remains template-scoped; noted as
  a future extension).

## Architecture / context

- `app.src.css` is the only Tailwind input; `app.css` is generated (`make css`, drift gate
  `make css-check`). `modal.css` is hand-written and shipped as-is.
- Component rules in `app.src.css` are mostly unlayered after the `@layer components` block, so
  appended rules win against earlier component rules at equal specificity. New rules therefore go at
  the end of `app.src.css` under a dated section banner.
- Existing reusable pieces to lean on: `.btn`/`.btn-primary`/`.btn-ghost`/`.btn-err`/`.btn-sm`,
  `.card`/`.card-header`, `.data-table`, `.pill`/`.badge`, `.msg`, `.field`/`.containment-action`,
  `.form-grid`, `.hint`, `.empty`, `.mono`/`.dim`.

## Class disposition (52)

Aliases removed from templates (use the existing component; no new CSS):

| Class | Call sites | Replacement |
|---|---|---|
| `btn-secondary` | 7 (`case_merge`, `_proposals_card`, settings forms/pages) | `btn` (default neutral) |
| `btn-danger` | 2 attrs in `case_merge` (one bare) | `btn btn-err` |
| `input-dark` | 1 (`case_merge` select) | remove (`select` element rule already styles it) |
| `small` | 1 (`approvals_detail`) | Tailwind `text-xs` (already a utility) |

Rules to add (grouped in one section):

- Table/typography: `td.actions`, `actions` container, `approval-row`, `case-link`, `brand-text`,
  `cheatsheet-header-title`, `small-width`, `date`/`due_date` need **no** rule (extractor fix removes
  them).
- Forms: `form`, `form-group`, `form-row`, `form-actions`, `settings-form`, `bulk-form`, `tag-form`,
  `btn-form`, `field-hint`, `helper-text`, `hint-block`, `hint-block--compact`, `readonly-value`,
  `radio-group`, `radio-option`, `scope-option`, `path-options`.
- Cards/notices: `card-body`, `card-title`, `card-actions`, `card-section`, `proposals-card`,
  `empty-state`, `banner`/`banner--warning`/`banner--error`, `notice`/`notice-warn`,
  `badge-success`.
- Containment: `containment-fieldset`, `containment-actions`, `containment-other-row`.
- Tokens/modal: `modal-cancel`, `token-created`, `token-revoked-at`, `token-deactivated-at`.
- Data display: `arguments-json`, `json`, `pager-sizes`, `remove-header`, `tl-task-note`,
  `data-table--with-org`.

## Phases and acceptance criteria

### Phase 1 — Guard accuracy
- [ ] AC1 `_defined_class_selectors` is fed the union of every stylesheet loaded by `base.html`
      (`app.css`, `modal.css`).
- [ ] AC2 Class extraction removes `{{ … }}` / `{% … %}` expressions **before** matching
      `class="…"`, so quotes inside expressions cannot truncate the attribute.
- [ ] AC3 Unit test: a synthetic attribute
      `class="task-due{% if task.due_date|date:"U" < now_u %} is-overdue{% endif %}"` yields
      `{"task-due", "is-overdue"}` and never `date`/`due_date`.
- [ ] AC4 Unit test: a class defined only in `modal.css` (e.g. `token-display`) is not reported.
- [ ] AC5 Backlog test asserts the undefined set is empty (hard failure) with a message pointing at
      the remediation section; docstring updated (the "pre-existing backlog" rationale is obsolete).

### Phase 2 — Stylesheet remediation
- [ ] AC6 All 52 real classes have a definition in `app.css` (after `make css`) or `modal.css`.
- [ ] AC7 `modal.css` has no undefined `--color-*`: `blockers-warning` uses
      `--color-warn` + `color-mix` instead of the non-existent `--color-text-warn` /
      `--color-bg-warn` / `--color-line-warn`.
- [ ] AC8 The `--color-*` token guard scans every shipped stylesheet, not just `app.css`.
- [ ] AC9 `make css` run and `make css-check` passes (artifact not hand-edited).
- [ ] AC10 No template references `btn-secondary`, `btn-danger`, `input-dark`, or `small`.

### Phase 3 — Verification
- [ ] AC11 `tests/conformance/test_ui_css_tokens.py` passes with no `UserWarning`.
- [ ] AC12 Targeted UI/conformance suites pass (`tests/conformance/test_ui_*.py`,
      containment, approvals, settings autonomy/correlation, ingestion tokens, search).
- [ ] AC13 `make check-fast` passes; full `make check` is the final gate (user-owned run).
- [ ] AC14 R11 failure modes demonstrated:
  - remove `.modal` from the union input → `token-display`-style false positives reappear;
  - restore the old per-attribute cleaning → `date`/`due_date` reappear;
  - delete one new rule → the hard guard fails naming that class.
- [ ] AC15 `TODO.md` updated (backlog item closed; suite/warning note).

## Security

CSS/markup only. No secrets, no new inline styles (CSP `style-src 'self'` preserved), no new external
assets. Accessibility: semantic severity colours remain paired with text; focus outline untouched;
new interactive labels (`.radio-option`, `.scope-option`) keep the native checkbox and visible label.

## Risks

- `data-table--with-org` switching to `table-layout: auto` can wrap long mono columns; mitigated by
  only overriding the modifier and keeping `white-space` for fixed columns.
- Removing `btn-secondary` could surprise tests/agents; repo tests do not pin it (verified with
  `rg`), and the default `.btn` is the same neutral chrome.
- Hard guard could surface a future dynamically-composed class; the extractor strips expressions, and
  any genuine new component must ship with a rule (intended).

## Open questions

- None blocking. JS-injected classes remain outside the guard (future work).
