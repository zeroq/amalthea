# PLAN-2026-12-14 — Case-detail context refactor

**Status:** Implemented 2026-12-14 — targeted checks green; full suite green; pending commit.
**Owner:** Planner/tech lead; implementation by the main agent.
**Source:** Large-file review requested by the user on 2026-12-14; `ui/views/case_detail.py`
is the lowest-risk first candidate.

## Summary

`ui/views/case_detail.py` is 573 lines, and its `case_detail()` view is a single 390-line
function that resolves tabs, counts every rail, builds edit-modal form values, computes
observable provenance, groups suggestions, caps every rail, and assembles 78 template
context keys.

This is a **behaviour-preserving extraction**: move context-building into
`ui/views/case_detail_context.py`, keep the public module surface
(`ui.views.case_detail.case_detail`, `case_similar_fragment`, `_similar_for_case`,
`_inline_edit_fields`) intact, and leave all queries, ordering, caps, and context keys
unchanged.

## Goals

- G1 — Reduce `case_detail()` to access control plus context assembly; target under ~100 lines.
- G2 — Move context-building helpers into `ui/views/case_detail_context.py`.
- G3 — Preserve all 78 existing `_base_context` keyword arguments and their values.
- G4 — Preserve the once-per-render `_similar_for_case()` call and the existing monkeypatch
  targets used by conformance tests.
- G5 — Preserve template output byte-for-byte for the same database state.

## Non-goals

- No query optimization, N+1 changes, cap changes, ordering changes, or template changes.
- No URL, API, model, migration, permission, or audit changes.
- No package move of `ui/views/case_detail.py`.
- No changes to `case_similar_fragment`, its lazy-loading contract, or the Similar badge.
- No edits to generated CSS or tests except a small characterization guard if needed.

## Architecture

Stack unchanged. The new module is a UI-only helper module:

| Module | Owns |
|---|---|
| `ui/views/case_detail.py` | `case_detail`, `case_similar_fragment`, `_similar_for_case`; imports and re-exports `_inline_edit_fields` for compatibility |
| `ui/views/case_detail_context.py` | tab state, queryset construction, tab counts, rail caps, observable links, suggestions, edit context, links, containment, tags, proposals, picker context, `_inline_edit_fields` |

**Import direction:** `case_detail.py` → `case_detail_context.py` → domain models/services.
No reverse import; no import cycle.

**Compatibility:**
- `ui/views/__init__.py` continues to import `_inline_edit_fields`, `_similar_for_case`,
  `case_detail`, and `case_similar_fragment` from `.case_detail`.
- `tests/conformance/test_ui_similar_tab_lazy.py` patches
  `ui.views.case_detail._similar_for_case`; the view must still call the module-global name.
- `tests/conformance/test_alert_fuzzy_similarity.py` patches
  `ui.views.case_detail.alerts_fuzzy_similar_to_case`; `_similar_for_case` stays in
  `case_detail.py` so that import remains patchable.

## Data model

No changes.

## API

No changes.

## UI / UX

No changes. All 78 context keys must remain present. The template remains untouched.

## Phases and tasks

### Phase 1 — Extract context helpers

**T1.1 — Add `ui/views/case_detail_context.py`.**
- Move `_inline_edit_fields` unchanged.
- Add helpers: tab state, querysets, tab counts, rail context, observable links, suggestions,
  edit context, URL context, containment context, tag context, proposal context, picker context.
- **AC:** every existing query, `order_by`, `select_related`, cap, and `count()` appears
  exactly once in the new module at the same point in the same pipeline.
- **Failure mode:** changing an ordering, cap, or filter changes rendered rail contents or totals;
  existing pagination, suggestions, and tenant-scoping tests must fail.

**T1.2 — Reduce `case_detail()` to orchestration.**
- Resolve the case, compute owner/cross-org flags, call `_similar_for_case()` exactly once,
  call the context builder, and render through `_base_context`.
- Keep `case_similar_fragment()` unchanged.
- **AC:** `case_detail()` has no inline ORM query, cap, taxonomy choice, or URL construction.
- **Failure mode:** if a helper is omitted from the context, template rendering or context-key
  assertions fail.

**T1.3 — Preserve compatibility surface.**
- `ui/views/case_detail.py` imports `_inline_edit_fields` from the new module so existing
  `ui.views.case_detail._inline_edit_fields` imports resolve.
- `_similar_for_case` remains defined in `case_detail.py`.
- **AC:** `from ui.views.case_detail import case_detail, case_similar_fragment,
  _similar_for_case, _inline_edit_fields` succeeds; `ui.views` import surface is unchanged.
- **Failure mode:** moving `_similar_for_case` would break the lazy-tab monkeypatch test.

### Phase 2 — Verification

**T2.1 — Structural checks.**
- `git diff --check`; `make check`; secret scan.
- Compare the pre-refactor 78-key list with the post-refactor context keys.
- **AC:** no context key added, removed, or renamed; no behavior-bearing literal changed.
- **Failure mode:** a missing key produces `VariableDoesNotExist` or an empty template region.

**T2.2 — Targeted tests.**
- Run case-detail, pagination, suggestions, custom-fields, similar-tab, viewer, and tenant-scoping
  suites.
- **AC:** targeted suites pass on the refactored code.
- **Failure mode:** a wrong rail cap or ordering fails `test_ui_pagination.py` /
  `test_ui_pagination_edge_cases.py`.

**T2.3 — Full suite.**
- Run the full suite as the final gate.
- **AC:** full `pytest` green.
- **Failure mode:** any regression outside the targeted suites is caught here.

## Security

- No new input, auth, permission, or secret handling.
- Keep `resolve_case(write=True)` for the add-existing picker; do not replace it with
  `is_owner`.
- Keep all tenant filters (`case_visible_q`, `org_q`) and `resolve_case` calls unchanged.

## Testing

- Targeted: `test_ui_pagination.py`, `test_ui_pagination_edge_cases.py`,
  `test_ui_similar_tab_lazy.py`, `test_alert_fuzzy_similarity.py`,
  `test_ui_custom_fields_tab.py`, `test_ui_p1_wiring.py`, `test_ui_p2_wiring.py`,
  `test_viewer_affordances.py`, `test_viewer_precedence.py`,
  `test_tenant_scoping/test_ui.py`, `test_ui_observables_add_existing.py`,
  and suggestion-related conformance suites.
- `make check`, `git diff --check`, secret scan.
- Full suite final.

## Risks

- **Context-key drift:** mitigated by AST extraction before/after and full-suite rendering.
- **Monkeypatch drift:** keep `_similar_for_case` and its imports in `case_detail.py`.
- **Query-order drift:** move query blocks verbatim; do not “tidy” ordering or caps.
- **Duplicate queries:** preserved intentionally to avoid behaviour changes; optimization is out
  of scope.
- **Template coupling:** full suite catches missing context keys; no template edits.

## Open Questions

- None. This is a low-risk first step; package-level splits for `alerts.py` and
  `mcp_server/tools/proposals.py` remain separate future work.

## Implementation status

- Implemented 2026-12-14.
- `ui/views/case_detail.py` reduced from 573 lines to 109 lines; `case_detail()` is now
  access control + one context-builder call.
- `ui/views/case_detail_context.py` added with tab, queryset, rail, observable-link,
  suggestion, edit, link, containment, tag, proposal, and picker helpers.
- Compatibility preserved: `_similar_for_case` remains in `case_detail.py`;
  `_inline_edit_fields` is re-exported through `ui.views.case_detail`.
- Context-key inventory: all 78 original `_base_context` keys still present.
- Targeted suites: **334 passed** in 275.77s.
- `make check` passed (ruff, format, mypy, Django checks, migrations, CSS drift,
  playbook scripts).
- `git diff --check` passed.
- Full suite (user-run): **4748 passed, 8 skipped, 2 subtests passed in 776.99s
  (0:12:56)**. The 8 skips are the documented Postgres-only / planner-only cases.
- Not yet committed.
