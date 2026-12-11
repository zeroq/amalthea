# PLAN-2026-12-09 — Add an existing observable to a case

**Status:** Shipped 2026-12-11 — 16/16 ACs verified; full suite **4748 passed, 8 skipped, 2 subtests passed**. Commit pending.
**Planner:** planner
**Date:** 2026-12-09
**Tracker:** `COMPLETED.md` 2026-12-11 §27
**Related:** AGENTS.md §2 Module C · ADR-004 tenant isolation · ADR-006 role semantics ·
ADR-003 frontend assets (no inline JS) · `ui/templates/ui/_tab_observables.html` ·
`ui/views/observables/case_observables.py` · `observables/extractor.py`

## 1. Summary

On the case-details **Observables** tab, add a second header action next to **“+ New artifact”**:
**“+ Add existing”**. It is available to **all case writers** (owner-org and share-org writers with
`permissions.write=True`). It opens a modal with a type filter and an autocomplete/type-ahead search
over observables the case owner organisation already owns, excluding values already linked to this
case. Selecting one links the existing `Observable` row to the case via a new `CaseObservable`, so
the analyst does not have to retype a value that already exists.

The feature is UI-only: no schema change, no public API change, and no mutation of the existing
observable’s shared metadata (message, TLP/PAP, enrichment, tags).

## 2. Goals

- G1 — Put **“+ Add existing”** beside **“+ New artifact”** on the Observables tab, gated by the same
  write capability as other case mutations.
- G2 — Provide type-ahead search by observable value, with an optional type filter.
- G3 — Link the exact existing `Observable` row, never create a duplicate or rewrite its metadata.
- G4 — Dispatch the existing `observable.created` automation hook exactly once when the case link is
  new; do nothing when the observable is already linked to this case.
- G5 — Keep tenant isolation, role semantics, CSRF protection and the existing modal keyboard
  behaviour intact.
- G6 — Reuse the existing modal, form, table and component-class patterns; no migration.

## 3. Non-goals

- No inline create/edit in this dialog. The existing **“+ New artifact”** flow remains the only way
  to create or change an observable.
- No cross-organisation linking. An observable from another organisation is a 404, not a picker
  result, because `Observable` is per-org deduplicated (ADR-004).
- No bulk multi-add; Q2 resolved to one artifact per dialog, repeated for additional artifacts.
- No public `/api/v1/...` endpoint. These are UI routes only.
- No new search index/trigram unless a measured query plan proves the existing `owner_org`/type
  indexes are insufficient.
- No change to **“+ New artifact”** behaviour. Q3 resolved to add an `artifact-linked` event for
  this new path only; aligning the older create path is a separate follow-up.

## 4. Architecture

### 4.1 Routes

| Method | Path | Name | Purpose |
|---|---|---|---|
| `GET` | `/ui/cases/<case_id>/observables/available` | `ui-case-observable-available` | Return the result-list partial for a `q` / `type` query. Used by HTMX; the initial 20 rows are server-rendered by the case-detail view. |
| `POST` | `/ui/cases/<case_id>/observable/add-existing` | `ui-case-observable-add-existing` | Validate `observable_id`, create the `CaseObservable` link, dispatch automation, redirect back to `?tab=observables`. |

Both routes live in `ui/urls.py` next to the existing case-observable routes. Both use
`@not_viewer`, `@login_required`, and `resolve_case(..., write=True)` so a viewer, foreign org, or
read-only share cannot link evidence. Per Q1, **all case writers** may use the feature, including a
share-org writer whose share grants `permissions.write`; the candidate query is still scoped to the
case owner organisation.

### 4.2 Backend module

Add the two views to `ui/views/observables/case_observables.py` (the existing case-scoped observable
module) and re-export them from `ui/views/__init__.py`. Put the candidate query in a neutral
`observables/picker.py` module so the case-detail view can render the initial list without importing
a view module, and so the GET partial and POST validation share one tenant/type/exclusion rule.

Candidate query:

```python
Observable.objects.filter(owner_org_id=case.owner_org_id)
    .select_related("data_type")
    .exclude(case_observables__case=case)   # already on this case
```

- `q`: trimmed, capped at 200 chars, matched with `data__icontains` (same convention as the global
  observable list). Prefix matches rank first when `q` is non-empty.
- `type`: an `ObservableType.name`; unknown values are ignored rather than raising.
- Limit: 20 results, fetched as `limit + 1` to detect “more matches” without a second `COUNT`.
  Define `OBSERVABLE_PICKER_LIMIT = 20` beside the view (not a new global setting).
- Ordering: prefix rank, then `data_type__name`, then `data` for a stable scan.

POST validation:

1. `resolve_case(request.user, case_id, write=True)`; `None` → `Http404`.
2. Parse `observable_id` as a UUID; malformed → `Http404`.
3. Fetch `Observable.objects.filter(pk=observable_id, owner_org_id=case.owner_org_id)`; missing or
   cross-org → `Http404` (uniform, no existence oracle).
4. `CaseObservable.objects.get_or_create(case=case, observable=observable, defaults={"added_by": request.user})`.
5. If the link was created, call `automation.registry.dispatch_observable_linked(observable, case.pk)`
   exactly once. If the link already existed, do **not** dispatch.
6. Append one `artifact-linked` timeline event with `metadata={"observable_id": ...}`. This
   publishes to the case room via `append_timeline_event`; do not add an org-refresh mapping unless
   the remove path is aligned too. A no-op re-post writes nothing.
7. Success/info message and `_case_detail_redirect(request, case.number)` with `tab=observables`.

### 4.3 UI

- `_tab_observables.html`: render the button next to **“+ New artifact”**, gated by a new
  `can_write` context boolean. Per Q1 this includes owner-org writers, superAdmin, and share-org
  writers with `permissions.write`; a read-only share holder or viewer must not see it. Keep the
  existing **“+ New artifact”** gate unchanged to avoid an unrelated behaviour change.
- `ui/views/case_detail.py`: compute `can_write = resolve_case(request.user, case_id, write=True) is not None`.
  Do not short-circuit with `is_owner`: `is_case_owner` is true for an owner-org viewer, and the
  write=True resolve is what applies the viewer deny before the owner-org branch. When
  `can_write`, fetch `OBSERVABLE_PICKER_LIMIT + 1` candidates via
  `observable_picker_queryset(case)` and add `available_observables` / `has_more` to the render
  context. This is the no-HTMX initial list and must be present on every case-detail render for a
  writer, not only when `active_tab == "observables"`: `tabs.js` switches panels client-side, so the
  initially active tab does not predict which tab the dialog opens from. Do not run the query for
  viewers or read-only shares.
- New `_add_existing_observable_modal_body.html`:
  - Search input: `type="search"`, `name="q"`, `autocomplete="off"`, `autofocus`, with
    `hx-get`, `hx-trigger="input changed delay:250ms, search"`, `hx-target` the results container,
    and `hx-include` the type select.
  - Type select: optional filter, `hx-get` on `change`, includes the search input.
  - Results: a `<fieldset>` with one radio per candidate. Each radio uses
    `name="observable_id"` and `form="{{ form_id }}"` so it submits through the modal footer form.
    The radio label shows the type name (semantic badge) and the mono value.
  - An initial server-rendered result list (latest 20) when the Observables tab is the active tab,
    so selection and POST still work when HTMX is unavailable (modal.js is still required to open
    the dialog, exactly like every existing modal). HTMX swaps the same partial as the user types.
  - A `<p role="status" aria-live="polite">` count and a no-results message pointing at
    **“+ New artifact”**.
- New `_add_existing_observable_results.html`: the partial shared by the initial render and the
  HTMX response.
- Reuse `_modal.html` with `form_action=add_existing_url`, `confirm_text="Add selected"`,
  `size="lg"`. The footer form carries the CSRF token and the selected radio.
- No new JavaScript: HTMX handles type-ahead, native radio-group semantics handle keyboard
  selection, and `modal.js` already provides focus trap/Esc/backdrop behaviour.
- Reuse existing classes (`field-row`, `btn`, `badge`, `mono`, `dim`, `empty`). If a new result-row
  class is needed, add it to `ui/static/ui/app.src.css`, run `make css`, and keep `make css-check`
  green; never hand-edit `app.css`.

### 4.4 Data model and API

- **No migration.** `CaseObservable` already has `UNIQUE (case, observable)` and `added_by`.
- **No public API change.** Search is an HTML partial, not a JSON contract.
- The existing `Observable` row and its metadata are read-only in this flow.

## 5. Phases, tasks and acceptance criteria

### P1 — Candidate query and search partial

- [ ] Add `observables/picker.py` with `observable_picker_queryset` and
      `OBSERVABLE_PICKER_LIMIT`.
- [ ] Add `case_observable_available` view.
- [ ] Add the route and `ui/views/__init__.py` exports.
- [ ] Return `_add_existing_observable_results.html` with `available_observables`, `q`, `type`,
      `has_more`, and `form_id="observable-add-existing-form"`.
- [ ] Add `can_write` and the initial candidate context to `ui/views/case_detail.py` for every
      write-capable render (tabs.js switches panels client-side).

**AC-P1.1** A writer on the case sees only observables owned by the case’s organisation.
**AC-P1.2** An observable already linked to the case never appears.
**AC-P1.3** A `type` filter returns only that type; an unknown `type` is ignored.
**AC-P1.4** `q` matches value substrings case-insensitively; a 201-char `q` is truncated safely.
**AC-P1.5** The response is capped at 20 rows and reports “more matches” when a 21st exists.
**AC-P1.6** A viewer, foreign-org caller, or read-only share gets a 404/denied response and no data.

### P2 — Link action

- [ ] Add `case_observable_add_existing`.
- [ ] Validate UUID and case-owner-org scope.
- [ ] Create the link idempotently; dispatch automation once on new link.
- [ ] Write one `artifact-linked` ledger event on a new link; redirect with a success/info message.

**AC-P2.1** A valid selection creates exactly one `CaseObservable` with `added_by=request.user`.
**AC-P2.2** Re-posting the same id is a no-op with an informational message and no duplicate row.
**AC-P2.3** `dispatch_observable_linked` is called exactly once for a new link and never for an
already-linked observable.
**AC-P2.4** The observable’s `message`, `tlp`, `pap`, `enrichment_data`, tags and `data` are
unchanged.
**AC-P2.5** A cross-org or malformed id returns 404 and creates no link.
**AC-P2.6** A new link writes exactly one `artifact-linked` `TimelineEvent` whose metadata carries
the observable id; a no-op re-post writes none.
**AC-P2.7** The response redirects to the case Observables tab and the new artifact is visible.

### P3 — Template, modal and styling

- [ ] Add the **“+ Add existing”** button and modal wiring.
- [ ] Add the search/type controls and result radios.
- [ ] Ensure the no-HTMX initial result list works.
- [ ] Add/adjust component CSS only if needed; regenerate `app.css`.

**AC-P3.1** The button sits next to **“+ New artifact”**, has a visible label plus an `aria-hidden`
Font Awesome icon, and renders only for `can_write` users.
**AC-P3.2** The modal opens with focus in the search input and closes on Esc/backdrop per the
existing `_modal.html` behaviour.
**AC-P3.3** Results are reachable and selectable by keyboard; the count is announced via
`role="status"`.
**AC-P3.4** With HTMX unavailable (modal.js present), the initial 20 results are still selectable
and the form POSTs.
**AC-P3.5** `make css-check` passes; no undefined component classes are introduced.

### P4 — Tests, verification and docs

- [ ] Add `tests/conformance/test_ui_observables_add_existing.py`.
- [ ] Cover search scoping/exclusion/type/q/cap, POST idempotence, automation dispatch, metadata
      preservation, permissions and CSRF.
- [ ] Add the R11 failure-mode probe for each new guard.
- [ ] Update `TODO.md` only after verification; record any deviation in this plan.
- [ ] Update `docs/spec/api.md` only if the UI routes need the documented route table.

**AC-P4.1** Focused conformance tests pass.
**AC-P4.2** `make check` passes.
**AC-P4.3** R11 evidence names the mutation/probe that makes each new guard fail.
**AC-P4.4** No secrets, raw payloads, or cross-org values appear in tests, logs or messages.

## 6. Security review

- **Tenant isolation:** every query filters `owner_org_id=case.owner_org_id`; the POST uses a
  scoped `get()` and returns 404 for any other org. Do not rely on the picker to hide data.
- **Share-org writers (accepted residual):** per Q1 they may browse the owner-org catalog while
  writing to the shared case. This reveals owner-org observable values that are not necessarily on
  the shared case; the product decision accepts that trade-off because these writers can already add
  new owner-org observables through **“+ New artifact”**. If this is later narrowed, gate the button
  and both routes on `is_case_owner(request.user, case)`.
- **SuperAdmin:** `resolve_case` allows any case. If a superAdmin uses the picker on another org’s
  case, the search is still scoped to that case’s owner org. The existing
  `maybe_record_cross_org_read` helper only audits superAdmin reads; UI search elsewhere in the
  product does not audit per row, so this picker follows that precedent unless security review asks
  for one representative `cross_org_read` entry per search.
- **CSRF:** the footer form keeps `{% csrf_token %}`.
- **No metadata mutation:** never call `_set_observable_fields` from this path.
- **No raw payloads:** results expose only type, value, and optionally a bounded case count.
- **Query bounds:** cap `q`, validate `type`, limit results; no user-supplied ordering or fields.

## 7. Testing plan

New file: `tests/conformance/test_ui_observables_add_existing.py`.

Suggested coverage:

1. Button visibility: owner writer and write-capable share-org writer see it; viewer and read-only
   share holder do not.
2. Search: same-org only, linked excluded, type filter, substring/prefix, empty q, cap, unknown type.
3. POST: link created, `added_by` set, one `artifact-linked` event, redirect, message, idempotent
   second POST with no extra event.
4. Automation: `dispatch_observable_linked` called once on create, not on no-op.
5. Metadata: existing observable fields unchanged.
6. Security: cross-org id 404, malformed id 404, viewer 404/denied, missing CSRF rejected.
7. No-HTMX fallback: initial results present in the case-detail HTML for a writer even when the
   initial tab is General (tabs.js can switch to Observables without a reload).
8. R11 failure modes: remove the org filter → cross-org result appears; remove the
   `exclude(case_observables__case=case)` → linked artifact appears; remove the UUID scope → cross-org
   link is created; make the dispatch unconditional → duplicate dispatch is detected.

Run targeted tests during development; the full suite remains the final gate and is user-run.

## 8. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Large org catalog makes substring search slow. | Existing `owner_org`/type indexes; cap results at 20; measure on Postgres before considering a trigram index. |
| Share-org writer can enumerate the owner-org catalog. | Accepted by Q1; documented as a residual in §6. Narrow to `is_case_owner` if the product decision changes. |
| Analyst mistakes a shared observable for a new one. | Show the type and value; the POST message says “Existing artifact linked to this case.” |
| Duplicate automation runs. | `get_or_create` decides dispatch; already-linked path never dispatches. |
| Extra 20-row query on every case-detail render for writers. | Accepted so the dialog works after client-side tab switching and without HTMX; keep the query limited and indexed. Revisit only if case-detail latency shows it. |
| Inconsistent ledger behaviour with **“+ New artifact”**. | Q3 explicitly chooses; record the decision and any follow-up. |

## 9. Decisions (resolved 2026-12-09)

| ID | Decision |
|---|---|
| **Q1** | **All case writers** may use **“+ Add existing”**, including share-org writers with `permissions.write=True`. They may browse the case owner’s observable catalog; the accepted residual is recorded in §6. |
| **Q2** | **One observable per dialog.** Repeat the flow for additional artifacts. |
| **Q3** | **Write one `artifact-linked` timeline event** when the case link is created; `append_timeline_event` publishes it to the case room. A no-op re-post writes nothing. |
| **Q4** | **HTMX type-ahead** with an initial 20-result server-rendered list for the no-HTMX fallback. |
| **Q5** | **Type + value only** in each result row. |

## 10. Implementation Brief

**Decisions:** Q1 all case writers · Q2 one per dialog · Q3 one `artifact-linked` event · Q4 HTMX
type-ahead with initial 20 · Q5 type + value. No migration, no public API change.

### 10.1 Backend — `django-backend`

| File | Work |
|---|---|
| `observables/picker.py` (new) | `OBSERVABLE_PICKER_LIMIT = 20`; `observable_picker_queryset(case, *, query="", type_name="")` scopes to `case.owner_org_id`, excludes `CaseObservable` rows for this case, validates `type_name` against `ObservableType`, trims/caps `query` at 200, filters `data__icontains`, ranks prefix matches first, and orders by type name + value. |
| `ui/views/observables/case_observables.py` | Add `case_observable_available` (`GET`, returns the results partial with `form_id="observable-add-existing-form"`, `available_observables`, `has_more`, `q`, `type`) and `case_observable_add_existing` (`POST`). Both: `@not_viewer`, `@login_required`, `resolve_case(request.user, case_id, write=True)` → 404 on `None`. POST parses `observable_id` as UUID, fetches `Observable.objects.filter(pk=..., owner_org_id=case.owner_org_id)`, then `CaseObservable.objects.get_or_create(case=case, observable=observable, defaults={"added_by": request.user})` in `transaction.atomic()`. On `link_created`: `dispatch_observable_linked(observable, case.pk)` and `append_timeline_event(case, title=f"Artifact linked: {observable.data_type.name} {observable.data}", kind="artifact-linked", actor=request.user, metadata={"observable_id": str(observable.id)})`. On no-op: informational message, no event, no dispatch. Never call `_set_observable_fields`; never create an `Observable`. |
| `ui/views/case_detail.py` | Compute `can_write = resolve_case(request.user, case_id, write=True) is not None` (do not short-circuit with `is_owner`; that predicate is not viewer-aware); pass it to the template. When `can_write`, fetch `OBSERVABLE_PICKER_LIMIT + 1` rows via `observable_picker_queryset(case)` and pass `available_observables` (first 20) and `has_more`. Do this on every render, not only when `active_tab == "observables"` (tabs.js switches panels client-side). Do not query for viewers or read-only shares. |
| `ui/views/__init__.py` | Import/export `case_observable_available`, `case_observable_add_existing`. |
| `ui/urls.py` | `GET cases/<str:case_id>/observables/available` → `ui-case-observable-available`; `POST cases/<str:case_id>/observable/add-existing` → `ui-case-observable-add-existing`. |
| `cases/ledger/event_log.py` | No change. `append_timeline_event` already publishes to the case room; do not add `artifact-linked` to `reason_map` unless the remove path is aligned too. |

**Backend tests** — new `tests/conformance/test_ui_observables_add_existing.py`:
- candidate scope: same org only; linked excluded; type filter; unknown type ignored; substring and
  201-char query; 20-row cap and `has_more`; write-share writer succeeds; viewer/read-only-share 404.
- POST: one link with `added_by`; one `artifact-linked` event; idempotent re-post (no extra link,
  event, or dispatch); `dispatch_observable_linked` mocked exactly once.
- metadata preservation: `data`, `message`, `tlp`, `pap`, `enrichment_data`, tags unchanged.
- hostile: malformed UUID 404, cross-org UUID 404, missing CSRF 403.
- R11 probes: remove org filter → cross-org row appears; remove exclusion → linked row appears;
  remove scoped UUID fetch → cross-org link is created; make dispatch unconditional → duplicate
  dispatch is observed.

### 10.2 Frontend — `django-frontend`

| File | Work |
|---|---|
| `ui/templates/ui/_tab_observables.html` | Resolve `ui-case-observable-available` and `ui-case-observable-add-existing` URLs; add **“+ Add existing”** beside the existing New artifact button inside `{% if can_write %}`. Include the new modal after the New artifact modal. |
| `ui/templates/ui/_add_existing_observable_modal_body.html` (new) | Search input (`type="search"`, name `q`, `autocomplete="off"`, autofocus) with `hx-get="{{ available_url }}"`, `hx-trigger="input changed delay:250ms, search"`, `hx-target="#add-existing-observable-results"`, `hx-include="#add-existing-observable-type"`. Type select (`name="type"`, options from `data_type_options`) with `hx-get` on `change` and `hx-include="#add-existing-observable-q"`. Render the initial results partial inside `<div id="add-existing-observable-results">`. |
| `ui/templates/ui/_add_existing_observable_results.html` (new) | Count in a `role="status" aria-live="polite"` paragraph; `<fieldset class="radio-group">` with one `<label class="radio-option">` per candidate, containing `<input type="radio" name="observable_id" value="{{ obs.id }}" form="{{ form_id }}" required>`, a type badge, and a mono value. Empty state points at **“+ New artifact”**. |
| Modal wiring | `{% include "ui/_modal.html" with modal_id="observable-add-existing-modal" form_id="observable-add-existing-form" body_template="ui/_add_existing_observable_modal_body.html" title="Add existing artifact" confirm_text="Add selected" form_action=observable_add_existing_url size="lg" available_url=observable_available_url %}`. The footer form carries CSRF; the body includes `<input type="hidden" name="tab" value="observables" form="{{ form_id }}">`. |
| CSS / assets | Reuse `.radio-group`, `.radio-option`, `.badge`, `.mono`, `.dim`, `.empty-state`; prefer no new CSS. If a class is added, edit `ui/static/ui/app.src.css`, run `make css`, keep `make css-check` green. No inline JS; `modal.js` handles focus/Esc/backdrop. |

**Frontend ACs:** button visible to owner, superAdmin, and write-share writers; hidden from viewers
and read-only share holders; modal focus lands in search; keyboard radio selection and required
validation work; HTMX updates only the result list; initial 20 render for a writer on any tab
(client-side tab switching); no-HTMX selection + POST works; `make css-check` passes.

### 10.3 Verification and handoff

- `verifier` checks AC-P1.1–P4.4 against this plan and records deviations.
- `qa-tester` runs the focused conformance file, then the full suite as the final gate.
- `security-auditor` reviews the Q1 share-org catalog residual, cross-org 404s, CSRF, and metadata
  immutability.
- Any deviation from the contracts above is recorded in this plan and, if it changes a contract, in
  `docs/spec/deviations.md`.
