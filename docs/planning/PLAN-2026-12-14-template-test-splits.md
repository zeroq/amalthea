# Plan — Template and Conformance-Test Splits

**Date:** 2026-12-14
**Status:** Implemented and verified
**Scope:** The two explicit split candidates from the 2026-12-14 large-file review.

## Summary

Split the two largest UI templates and the two largest conformance test modules without changing
runtime behavior or the set of covered cases.

- `ui/templates/ui/source_detail.html` (594 lines) → thin page shell + four tab partials.
- `ui/templates/ui/taxonomy.html` (726 lines) → thin page shell + section partials, with one shared
  term-section partial for the six repeated taxonomy-term cards.
- `tests/conformance/test_case_template_defaults.py` (1,685 lines) → seven focused modules + shared
  helper module.
- `tests/conformance/test_settings_source_mapping.py` (1,430 lines) → four focused modules + shared
  helper module.

## Goals

- Reduce the largest files to reviewable units.
- Preserve rendered HTML, context keys, URL names, form fields, modal IDs, and test coverage.
- Keep shared fixtures/helpers in one obvious module per test area.
- Re-run the focused suites, `make check`, and the full suite.

## Non-goals

- No behavior, markup, CSS, URL, or API changes.
- No new test cases; only relocation and helper extraction.
- No changes to the case-detail refactor completed in commit `15ef0798`.

## Source Detail Split

`ui/templates/ui/source_detail.html` now contains only:

- page heading and tab navigation,
- superadmin cross-organisation hint,
- tab dispatch,
- scripts block.

Partials:

| File | Responsibility |
|---|---|
| `ui/_source_mapping_tab.html` | identity, mapping table, health card, tokens, advanced JSON, apply modal |
| `ui/_source_observable_mapping_tab.html` | observable extraction rules and observable apply modal |
| `ui/_source_submappings_tab.html` | add/edit/delete submappings and their modals |
| `ui/_source_raw_data_tab.html` | latest raw payload, JSON tree, raw JSON |

Each partial loads `ui_tags` where it uses custom filters/tags.

## Taxonomy Split

`ui/templates/ui/taxonomy.html` is now a thin two-column shell. Partials:

| File | Responsibility |
|---|---|
| `ui/_taxonomy_case_statuses.html` | case statuses |
| `ui/_taxonomy_alert_statuses.html` | alert statuses |
| `ui/_taxonomy_observable_types.html` | observable types |
| `ui/_taxonomy_term_section.html` | shared renderer for case scope, case phase, case type, data classification, verdict, containment actions |

`_taxonomy_term_section.html` is parameterized by `terms`, `heading`, `anchor`, `category`, `caption`,
`edit_noun`, `create_title`, `show_badges`, `show_closing`, and `delete_in_use_suffix`. The default
values reproduce the five non-verdict sections; verdict passes `show_closing=True` and leaves badges
off; containment actions passes the extra in-use aria suffix.

## Test Splits

### Case templates

Shared helpers: `tests/conformance/case_template_helpers.py`.

| Module | Section |
|---|---|
| `test_case_template_payload.py` | payload rendering / sentinel / truncation |
| `test_case_template_ui.py` | template authoring and application |
| `test_case_template_apply.py` | provenance and re-apply to seeded cases |
| `test_case_template_task_payload.py` | task detail and full-payload modal |
| `test_case_template_custom_fields.py` | custom-field materialization |
| `test_case_template_idempotency.py` | idempotent task materialization |
| `test_case_template_severity_none.py` | severity `None` behavior |

### Settings source mapping

Shared helpers: `tests/conformance/source_mapping_helpers.py`.

| Module | Section |
|---|---|
| `test_settings_source_owner.py` | ADR-009 ownership, token invariant, page gates |
| `test_settings_source_editor.py` | table/JSON mapping editor |
| `test_settings_source_apply.py` | apply-to-unlinked-alerts and mapping health |
| `test_settings_source_submappings.py` | submapping validation and preservation |

## Acceptance Criteria

- **AC1 — Source detail behavior unchanged.** The four partials contain the previous tab bodies
  byte-for-byte (apart from a required `{% load ui_tags %}` line); the page shell only dispatches to
  them. Focused source-detail tests pass.
- **AC2 — Taxonomy behavior unchanged.** Taxonomy tests pass with the same modal IDs, labels, table
  columns, empty states, and permission gates. `_taxonomy_term_section.html` reproduces every repeated
  term card exactly.
- **AC3 — Case-template coverage preserved.** New modules contain the same 64 test functions as the
  original file; shared helpers are imported, not duplicated.
- **AC4 — Settings coverage preserved.** New modules contain the same 60 test functions as the
  original file; the duplicate trailing `_table_post` is removed and the shared helper is used.
- **AC5 — Static gates.** `make check` passes (ruff, format, mypy, Django checks, migrations, CSS drift,
  playbook scripts).
- **AC6 — Test gates.** Focused suites pass; full suite is the final gate.

## Verification

- `make check`: passed.
- Source-detail focused suite: **51 passed**.
- Taxonomy focused suite: **54 passed**.
- Case-template split modules: **65 passed** (64 collected functions + one parametrized case).
- Settings source-mapping split modules: **61 passed** (60 functions + one parametrized case).
- Template compilation probe: all new partials load via `django.template.loader.get_template`.
- Full suite (user-run): **4,805 passed, 8 skipped, 2 subtests passed in 1,427.59s (0:23:47)**.

## Risks

- **Parameterization drift.** The shared taxonomy term partial must reproduce each section's headings,
  aria labels, create titles, columns, and delete aria suffix. Tests cover containment and taxonomy
  editing; manual spot checks cover the rest.
- **Changed pytest node IDs.** Splitting modules changes test node paths. This is expected for a file
  split, but CI filters that name the old modules must be updated.
- **Helper import surface.** Helpers keep leading underscores and are imported explicitly; no star
  imports.

## Deviation Record

- The working tree briefly contained an uncommitted taxonomy variant whose term cards no longer matched
  existing taxonomy tests (`taxonomy-term-*` IDs vs newer value-based sections). The split was taken
  from committed `HEAD` behavior instead, preserving the existing contract. The divergent variant was
  not retained.
- The original two test files are deleted and replaced by the split modules; their test coverage is
  preserved by function count and targeted execution.
