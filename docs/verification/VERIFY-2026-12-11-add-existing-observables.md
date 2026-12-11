# Verification Report: PLAN-2026-12-09 — Add an existing observable to a case

Plan: `docs/planning/PLAN-2026-12-09-add-existing-observables.md`
Verified: 2026-12-11
Status: **Pass — 16/16 acceptance criteria; full suite green**

## Summary

- Total ACs: 16
- Met: 16
- Partial: 0
- Deviated: 0
- Focused conformance: `tests/conformance/test_ui_observables_add_existing.py` — **16 passed**
- Regression spot-check: `test_ui_urls_smoke`, `test_viewer_readonly_ui`,
  `test_viewer_affordances`, `test_ui_p2_wiring` — **63 passed**
- Tenant route enumeration plus focused feature tests — **31 passed**
- `make check` — passed
- `make check-ci` — passed (310 passed)
- Full suite (user run, 2026-12-11) — **4748 passed, 8 skipped, 2 subtests passed in 779.42s**.
  The earlier 2 failures were the missing `fa-magnifying-glass-plus` subset icon; the rule was
  added and the icon guards pass (`9 passed`).

During verification, three implementation defects were found and fixed:

1. `_tab_observables.html` left `{% if can_mutate %}` unclosed after adding the new modal,
   causing a template `TemplateSyntaxError` on every case-detail render.
2. `_add_existing_observable_results.html` left the result-list `{% if %}` unclosed,
   causing the HTMX partial route to raise.
3. `case_observable_available` and `case_detail` materialized the full candidate queryset
   before slicing. Both now slice `OBSERVABLE_PICKER_LIMIT + 1`.

A fourth issue was caught by the full suite: the new button used `fa-magnifying-glass-plus`, but
that icon was absent from `fontawesome-subset.min.css`, so it would render blank. The subset rule
was added and both icon guards now pass.

A fifth risk was caught and rejected: `can_write = is_owner or resolve_case(...)` would show
the picker to an owner-org **viewer**, because `is_case_owner` is not viewer-aware. The shipped
code correctly uses only `resolve_case(..., write=True)`; the test suite now pins that failure mode.

## Criterion-by-Criterion

### AC-P1.1: A writer sees only observables owned by the case's organisation
**Status:** Met
**Evidence:** `test_picker_scopes_to_owner_org_and_excludes_already_linked` and
`test_case_detail_renders_picker_for_writer_with_initial_candidates`.
**Failure mode:** Removing the `owner_org_id` filter makes the cross-org fixture appear in the
result set and fails the test.

### AC-P1.2: An observable already linked to the case never appears
**Status:** Met
**Evidence:** Same tests; a `CaseObservable` fixture is excluded from both the helper and the
rendered initial list.
**Failure mode:** Removing the `exclude(case_observables__case=case)` clause makes the linked
fixture reappear.

### AC-P1.3: Type filter returns only that type; unknown type is ignored
**Status:** Met
**Evidence:** `test_picker_type_filter_and_unknown_type` and
`test_available_partial_filters_by_q_and_type`.
**Failure mode:** Treating an unknown type as an empty-match filter would return zero rows instead
of the full unlinked catalog.

### AC-P1.4: `q` matches substrings case-insensitively; 201-char `q` is safe
**Status:** Met
**Evidence:** `test_picker_substring_is_case_insensitive_and_prefix_ranks_first` and
`test_available_partial_truncates_overlong_q`.
**Failure mode:** Removing `data__icontains` or the 200-character cap makes the mixed-case /
overlong query tests fail or raise a database error.

### AC-P1.5: Response is capped at 20 and reports more matches
**Status:** Met
**Evidence:** `test_available_partial_caps_at_twenty_and_reports_more` asserts exactly 20 radio
inputs and the “More matches available” notice with 21 candidates.
**Failure mode:** Returning the full queryset or dropping `has_more` fails the count/notice
assertions.

### AC-P1.6: Viewer, foreign org, and read-only share are denied with no data
**Status:** Met
**Evidence:** `test_viewer_and_read_only_share_are_denied_without_data`,
`test_post_cross_org_and_malformed_ids_are_404`, `test_viewer_post_is_denied`, and the
`ui-case-observable-available` route entry in `test_tenant_scoping/test_routes.py`.
**Failure mode:** Removing `@not_viewer` or the write resolve makes the viewer/read-only GET or
POST succeed. Removing the `owner_org_id` POST filter makes the cross-org POST create a link.

### AC-P2.1: Valid selection creates exactly one link with `added_by=request.user`
**Status:** Met
**Evidence:** `test_post_links_dispatches_once_and_writes_ledger_event` asserts the link row and
its `added_by`.
**Failure mode:** Dropping `defaults={"added_by": request.user}` leaves `added_by` null.

### AC-P2.2: Re-posting is a no-op with an informational message and no duplicate
**Status:** Met
**Evidence:** `test_repost_is_a_noop_with_no_duplicate_event_or_dispatch` asserts one link, zero
new events, and no dispatch. The view emits `messages.info`.
**Failure mode:** Using `create()` instead of `get_or_create()` would raise on the unique
constraint or create a duplicate in a schema without the constraint.

### AC-P2.3: Dispatch occurs exactly once for a new link and never on a no-op
**Status:** Met
**Evidence:** `test_post_links_dispatches_once_and_writes_ledger_event` uses a mock and asserts
`assert_called_once_with(observable, case.pk)`; the no-op test asserts `assert_not_called()`.
**Failure mode:** Moving dispatch outside `if link_created` makes the no-op test fail.

### AC-P2.4: Existing metadata and tags are unchanged
**Status:** Met
**Evidence:** `test_post_preserves_existing_observable_metadata` asserts `message`, `tlp`, `pap`,
`enrichment_data`, tags, and `data` after linking.
**Failure mode:** Calling `_set_observable_fields` or saving the observable would overwrite these
fields.

### AC-P2.5: Cross-org or malformed id returns 404 and creates no link
**Status:** Met
**Evidence:** `test_post_cross_org_and_malformed_ids_are_404` asserts both cases return 404 and
zero links exist.
**Failure mode:** Removing the scoped `get()` or the UUID parse allows a foreign or malformed id
to reach link creation.

### AC-P2.6: One `artifact-linked` event with the observable id; no event on re-post
**Status:** Met
**Evidence:** The success test asserts exactly one event with
`metadata={"observable_id": str(observable.id)}`; the no-op test asserts zero events.
**Failure mode:** Emitting the event outside `if link_created` makes the no-op test fail.

### AC-P2.7: Redirect to the Observables tab and the artifact is visible
**Status:** Met
**Evidence:** The success test asserts `?tab=observables` in `Location` and then GETs the case page
and finds the linked value.
**Failure mode:** Dropping the hidden `tab` field or redirecting elsewhere changes `Location`; a
failed link leaves the value absent from the case’s artifact table.

### AC-P3.1: Button beside “+ New artifact”, labelled icon, writer-only
**Status:** Met
**Evidence:** `test_case_detail_renders_picker_for_writer_with_initial_candidates` asserts the
modal trigger, the `fa-magnifying-glass-plus` icon, and that “Add existing” appears before
“New artifact”. The viewer/read-only test asserts the button is absent.
**Failure mode:** Replacing the writer gate with `is_owner` exposes the button to an owner-org
viewer; that exact probe is now in the test.

### AC-P3.2: Modal opens with focus in search and uses existing keyboard behaviour
**Status:** Met
**Evidence:** The modal body renders `autofocus` on `#add-existing-observable-q` and reuses
`_modal.html` + `modal.js`; no new JavaScript. The focus/Esc/backdrop contract is the existing
modal contract, not a new implementation.
**Failure mode:** Removing `autofocus` loses initial focus; replacing the native `<dialog>` would
break Esc/backdrop behaviour.

### AC-P3.3: Results are keyboard-selectable; count is announced
**Status:** Met
**Evidence:** Results are native radios inside a `<fieldset class="radio-group">`; the partial has
`<p role="status" aria-live="polite">`. The initial-render test asserts `role="status"`.
**Failure mode:** Replacing radios with clickable `<div>`s removes native keyboard selection.

### AC-P3.4: Without HTMX, the initial 20 results are selectable and POST works
**Status:** Met
**Evidence:** The case-detail render includes the initial list server-side; the POST tests use a
plain Django client with no HTMX. `modal.js` is still required to open the dialog, matching every
existing modal.
**Failure mode:** Rendering results only in the HTMX response leaves a JS-less reader with no
radios; the initial-render test fails.

### AC-P3.5: `make css-check` passes; no undefined component classes
**Status:** Met
**Evidence:** `make check` and `make check-ci` both report “✓ css-check: artifact is up to date”.
No CSS was added; the feature reuses existing classes.
**Failure mode:** Adding an undefined class or hand-editing `app.css` makes the drift/token guards
fail.

### AC-P4.1: Focused conformance tests pass
**Status:** Met
**Evidence:** `.venv/bin/pytest -q tests/conformance/test_ui_observables_add_existing.py` →
**16 passed**.
**Failure mode:** Any regression in the guard under test fails the relevant focused test.

### AC-P4.2: `make check` passes
**Status:** Met
**Evidence:** `make check` passed: ruff, format, mypy, Django check, migrations-in-sync, CSS drift,
and playbook discovery.
**Failure mode:** A lint/type/migration/CSS regression makes the gate fail.

### AC-P4.3: R11 failure-mode probes are named
**Status:** Met
**Evidence:** Probes are documented inline and above: cross-org filter removal, linked-exclusion
removal, unknown-type mishandling, cap/has-more removal, viewer/read-only gate removal, duplicate
link creation, dispatch outside `link_created`, metadata overwrite, cross-org POST filter removal,
event-emission outside the create branch, and the owner-org-viewer `is_owner` probe.
**Failure mode:** If a guard were deleted, its named mutation makes the corresponding test fail.

### AC-P4.4: No secrets, raw payloads, or cross-org values in tests/logs/messages
**Status:** Met
**Evidence:** Tests use synthetic `10.0.0.x` and `evil.example` values; no credentials or raw
payloads. Cross-org values are only used to assert absence. Error copy is generic
(“No observable selected.”, “Artifact linked to case.”, “Artifact already linked to this case.”).
**Failure mode:** Including a foreign observable value in a denial message would leak tenant data;
the denial tests assert the foreign id is absent from the response.

## Deviations

- The plan originally proposed `can_write = is_owner or resolve_case(...)`. Implementation uses
  `resolve_case(..., write=True)` only, because `is_case_owner` is true for an owner-org viewer.
  The plan text has been corrected and the viewer probe is in the test suite.
- `tests/conformance/test_tenant_scoping/test_routes.py` gained a param mapping for the new
  `ui-case-observable-available` route so the generic UI read harness can resolve a real case.

## Open gates

- **Full suite:** closed. User run, 2026-12-11: **4748 passed, 8 skipped, 2 subtests passed**.
  The focused feature suite, regression spot-check, tenant route enumeration, `make check`, and
  `make check-ci` are also green.
- **Formal security review:** the `security-auditor` subagent could not be reached
  (`getaddrinfo ENOTFOUND opencode.ai`). The manual review found no blocking issue: both routes
  use `@not_viewer`, the write resolve, owner-org-scoped querysets, UUID parsing, scoped
  `get_or_create`, template autoescaping, and normal CSRF. Run the formal review when available.

## Report path

`docs/verification/VERIFY-2026-12-11-add-existing-observables.md`
