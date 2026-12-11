# COMPLETED — Amalthea

Finished work, with the evidence that it actually happened. Open items live in
[`TODO.md`](./TODO.md).
Last updated: 2026-12-11

Items are only listed here once independently verified. Where code exists but an acceptance criterion
is still unproven, the item says so explicitly and the verification gap is cross-linked in `TODO.md`.

## 2026-12-11 — **§27 Add an existing observable to a case**

Plan: `docs/planning/PLAN-2026-12-09-add-existing-observables.md`. Verification:
`docs/verification/VERIFY-2026-12-11-add-existing-observables.md` — **Pass**, 16/16 ACs,
0 deviations. Full suite (user-run, 2026-12-11): **4748 passed, 8 skipped, 2 subtests passed in
779.42s**. Implementation is in the worktree; commit pending.

- [x] **UI.** “+ Add existing” sits beside “+ New artifact” on the Observables tab, gated by
  `resolve_case(..., write=True)`. The modal reuses `_modal.html`/`modal.js`, has a search input,
  type filter, keyboard-selectable radios, and a `role="status"` count. No new JavaScript.
- [x] **Backend.** New `observables/picker.py` helper and two UI routes: the HTMX results partial
  and the link POST. Candidate queries are owner-org scoped, exclude already-linked rows, cap `q`
  at 200 chars, fetch 21 rows to detect “more”, and order prefix matches first.
- [x] **Link semantics.** `CaseObservable.get_or_create` is idempotent; a new link dispatches
  `observable.created` exactly once and writes one `artifact-linked` `TimelineEvent`. A re-post
  writes nothing. Existing observable metadata and tags are never mutated.
- [x] **Security.** Both routes use `@not_viewer`, login, and the write resolve. Cross-org and
  malformed IDs are uniform 404s. Viewers and read-only share holders see no button and no data.
  Share-org writers with `permissions.write=True` may use the picker per Q1; residual risk is
  recorded in plan §6.
- [x] **Icon/subset.** Added the missing `.fa-magnifying-glass-plus::before` rule to
  `fontawesome-subset.min.css`; both icon guards pass.

Evidence: focused feature suite **16 passed**; tenant route + feature **31 passed**; UI/viewer/p2
regression set **63 passed**; `make check` and `make check-ci` (**310 passed**) green. R11 probes
cover cross-org scope removal, linked-row exclusion, viewer/read-only gates, idempotence,
dispatch-once, event-once, metadata preservation, and the owner-org-viewer `is_owner` trap.

---

## 2026-12-09 — **Undefined component-class remediation (52 classes)**

Plan: `docs/planning/PLAN-2026-12-09-undefined-component-classes.md`. Verification:
`docs/verification/VERIFY-2026-12-09-undefined-component-classes.md` — **Pass**, 15/15 ACs,
0 deviations. Committed `e9868efb`
(`fix(ui): close the undefined component-class backlog`); pushed.

The layout-wave warning reported 72 undefined classes; two false-positive sources inflated it:
`modal.css` was ignored although `base.html` loads it (17 classes, plus `token-warning` now defined in
`app.css`), and the class-attribute regex truncated at quotes inside `{% … %}`, leaking `date` and
`due_date`. The real set was 52.

- [x] **Guard accuracy.** The undefined-class scan now unions every stylesheet `base.html` loads
  (`app.css` + `modal.css`), strips template expressions before matching `class="…"`, and fails CI
  instead of warning. `test_ui_css_tokens.py` grew from 7 to 9 tests; the CSS warning is gone.
- [x] **Styling.** A new "Component-class completion" section in `app.src.css` defines the 52 classes
  with theme tokens (tables, cards, forms, containment, banners/notices, tokens, JSON blocks, pager).
  `make css` regenerated the artifact; `make css-check` green.
- [x] **Alias removal.** Templates no longer use `btn-secondary` (→ `btn`), `btn-danger` (→ `btn
  btn-err`), `input-dark` (removed), or `small` (→ `text-xs`).
- [x] **Latent token bug.** `modal.css` `.blockers-warning` referenced three non-existent
  `--color-*-warn` tokens; it now uses `--color-warn` + `color-mix`. The `--color-*` token guard
  scans every shipped stylesheet.

Evidence: CSS guard **9 passed**, zero warnings; 365 targeted UI/conformance tests passed; verifier
spot-check **70/70**; `make check-fast` green. Full suite (user-run, 2026-12-09): **4719 passed,
8 skipped, 0 warnings, 2 subtests passed in 1086.46s** — +2 tests over the 4717 baseline (the two new
guard tests), and the 15 warnings are gone. R11 probes: app-only scoping re-reports the modal
classes; the old extractor leaks `date`/`due_date`; an injected `zzz-guard-probe-undefined` class
fails the hard guard (template removed, `app.css` byte-identical afterwards).

---

## 2026-12-07 — **§8.5 Mutation coverage for behaviour contracts**

Plan: `docs/planning/PLAN-2026-12-07-mutation-coverage.md` (Approach A only — extend the in-repo R11
mechanism, no mutation tool). Verification:
`docs/verification/VERIFY-2026-12-07-mutation-coverage.md` — **Pass**, 33/33 ACs, 5 deviations
accepted with residual risk recorded. Committed `4156bac3`
(`test(conformance): enforce R11 for behaviour contracts`). No application code changed.

Operator decisions: initial set = the 8 critical contracts; future tool-tier bar (recorded, not
built) = zero surviving mutants on changed lines.

- [x] **T1 — Self-verifying helper.** `tests/conformance/_behaviour_mutation.py` patches a dotted
  target (longest importable module prefix, so module functions and manager methods both work),
  asserts the patch landed, restores inherited attributes with `delattr`, and raises
  `MUTATION DID NOT LAND` / `MUTATION DID NOT RESTORE` on failure.
- [x] **T2 — Contract registry.** `tests/conformance/contracts.py` lists eight `Contract` entries:
  webhook idempotency, escalation ledger, observable dedupe, tenant scoping, automation SSRF,
  audit rollback, tag ledger event, mapping correlation.
- [x] **T3 — Standard extension.** `test_mutation_standard.py` recognises `behaviour_mutation`,
  demands a consequence assertion (or `pytest.raises`), resolves every registry entry, and analyses
  every `test_mutation_*` in the conformance suite. Negative and positive self-tests pin the boundary.
- [x] **T4 — Guards + wiring.** Eight `test_mutation_*` guards colocated with their contract tests;
  the standard is in `CI_SMOKE_TESTS`; `docs/spec/delivery-standards.md` §1 documents the registry.

Evidence: standard **255 passed**; guards + standard **263 passed**; `make check` green;
`make check-ci` **309 passed**. R11 neutralisation: replacing the helper with a no-op made **all
eight guards fail**; the helper was restored byte-identically. The full suite (user-run,
2026-12-07) is green: **4717 passed, 8 skipped, 15 warnings, 2 subtests passed in 1359.81s**. The
pre-§8.5 baseline was 4655 (the recorded 4654 was one test stale); §8.5 adds 62 tests (54 in the
standard + 8 guards), which matches the delta. A follow-up made the raw-click-map fixtures pass
timezone-aware dates, removing 14 `RuntimeWarning`s (test count unchanged; next run: 1 warning).

Known limitation (plan §5.6): the escalation guard proves the ledger half of the contract, not the
`@transaction.atomic` decorator, which is applied at import time and cannot be mutated from a test.

---

## 2026-12-07 — **§26 RDAP domain lookup enrichment playbook**

Plan + acceptance criteria + resolved Q1–Q5 decisions: `TODO.md` §26 (removed on close).
Verification: `docs/verification/VERIFY-2026-12-07-rdap-domain-lookup.md` — **Pass**, 8/8 ACs,
0 deviations, plus a post-verification security addendum. Committed `b29f242d`
(`feat(automation): RDAP domain lookup enrichment`); pushed `bcc70f0d..b29f242d`.
Full suite (user-run, 2026-12-07): **4717 passed, 8 skipped, 15 warnings, 2 subtests passed in
1359.81s**; this module's tests are included.

- [x] **T1 — Script.** `automation/scripts/rdap_domain_lookup.py` normalises the observable to a
  lowercase hostname, gates on `observable_type == "domain"` (non-domain → short skip line, no
  network), performs an HTTPS RDAP lookup, and returns a bounded summary (registrar, created/expiry,
  computed age, status). Malformed/missing data yields a compact failure line, never a traceback.
- [x] **T2 — Network safety.** Fixed IANA bootstrap host (`https://data.iana.org/rdap/dns.json`);
  RDAP base hosts come only from that document and an HTTPS allowlist. HTTPS-only, credentials
  refused, redirects refused, 10 s timeout, 512 KiB body cap, `assert_safe_url` defense-in-depth.
  The observable value is never used as a URL host, so it cannot target an internal address.
- [x] **T3 — Delivery + tests.** Seeded **inactive** `"RDAP domain lookup"` playbook in the default
  org (`automation/migrations/0010_seed_rdap_playbook.py`, `trigger_event="observable.created"`,
  `action_path="rdap_domain_lookup"`); operators activate it per deployment. 27 offline
  conformance tests (`tests/conformance/test_rdap_domain_lookup.py`) cover discovery, the seeded
  playbook, the type gate, normalisation, success summary, `enrichment_data["rdap"]` merge
  (existing keys preserved), failure-note paths, and the SSRF/allowlist guards — all with mocked
  HTTP and no live network.
- [x] **T4 — Docs.** `docs/spec/automation.md` documents the new interpolation names
  (`observable_id`, `playbook_org_id`), the seeded example, the enrichment merge, the failure-note
  policy, and the no-secrets rule.
- [x] **Security follow-ups (post-verification).** Adopted a tenant guard on the enrichment write
  (`playbook_org_id` must match the observable's org) and sanitized the unsafe-URL error so a
  resolved private address is never surfaced. Rejected swallowing `observable.save` failures
  (a dropped write should surface as a Failed run). R11 probes confirmed both new tests fail when
  their guard is removed. `make check` green; module 27 passed.


## 2026-12-07 — **§14.12 `.swp` blob purged from public history**

- [x] **14.12 — Historical editor swap file purged.** The blob
  `f05ca7b8d9e09301070aa0f66ddcafe6b761b5e4` at `ui/views/.alerts.py.swp` (added pre-rewrite in
  `505cc3ab`, deleted in `b21e2753`) was removed from every commit with
  `git filter-branch --index-filter 'git rm --cached --ignore-unmatch ui/views/.alerts.py.swp' -- main`
  (281 commits rewritten). The working tree is byte-identical to the pre-rewrite HEAD (empty
  `git diff`). New `main` HEAD: `52e9f760`; force-pushed
  `d4051b15...52e9f760 main -> main (forced update)` with `--force-with-lease`. Verification:
  `git rev-list --objects origin/main | grep -i '\\.swp'` → no matches; `git ls-remote origin` and
  local HEAD both `52e9f760`.
  - A local-only pre-rewrite bundle is at
    `$TMPDIR/opencode/amalthea-pre-swp-purge-d4051b15.bundle` (not pushed).
  - **Caveat:** the pre-existing local `refs/stash` still references the old blob (never pushed);
    dropping it would lose stashed work, so it was left intact.
  - **Caveat:** every commit SHA referenced in older docs/verification reports is now stale, and
    GitHub may serve unreferenced objects by SHA until its GC (or GitHub Support) clears them.
  - **Coordination:** all clones/forks must `git fetch --all && git reset --hard origin/main`
    (or re-clone); stale copies will otherwise re-introduce the old history on a push.

## 2026-12-07 — **§14.3/14.8 tag API cleanup + §12.12 similarity deferrals**

Plan + ACs + failure modes: `docs/planning/PLAN-2026-12-06-alert-tag-and-canonicalization-followups.md`.
User-run full suite: **4624 passed, 8 skipped, 15 warnings, 2 subtests passed in 715.18s (0:11:55)**.

- [x] **14.3 / 14.8 — Single idempotent alert-tag add contract.** Removed the redundant,
  undocumented `POST /api/v1/alert/{id}/tag/add` view, route and re-export
  (`alerts/views/tags.py`, `alerts/urls.py`, `alerts/views/__init__.py`). `POST /alert/{id}/tag`
  (`alert_tag_link`) is the sole add contract: re-linking an existing tag is a 200 no-op returning
  the current tag set; missing `tags` → 400 `tags is required`; additions are audited. Route
  enumeration updated (`tests/conformance/test_tenant_scoping/test_routes.py`); contract tests
  reworked in `tests/conformance/test_alert_tag_add_regressions.py`.
- [x] **12.12-perf — Lazy-only, synchronous alert Similar tab.** `alert_detail` computes
  `alerts_similar_to_alert` only when `?tab=similar` is requested; the default load defers to the
  lazy fragment and shows a `…` badge until it loads (`ui/views/alerts.py`,
  `ui/templates/ui/alert_detail.html`, `ui/static/ui/tabs.js`). Case-detail tab unchanged.
  Failure modes pinned by `tests/conformance/test_alert_similar_tab.py` (default load does not call
  the helper; deep link computes once and fills the badge).
- [x] **12.12-sort-config — Per-source scalar-list order preservation.** New optional
  `mapping_config["canonicalization"]["preserve_scalar_list_paths"]` (limited JSONPath subset
  `$`, `.name`, `$['k']`, `[*]`, `.*`; max 100). Default behavior unchanged (scalar lists sorted).
  Validation in `ingest/mapping/config.py` (top-level only; rejected inside submappings so ingest
  and backfill cannot diverge). Ingest reads the source-level section
  (`ingest/pipeline.py`); `backfill_alert_ssdeep --source <slug|uuid>` recomputes one feed with its
  rules while a mixed run honors each feed (`alerts/management/commands/backfill_alert_ssdeep.py`).
  Evidence: `tests/conformance/test_alert_canonicalization_preserve.py` (14 tests) covering the
  default, preserve-on-path, save-time validation, ingest wiring and source-scoped backfill.
  **Note:** the numeric p95 Postgres SLO is a measurement follow-up, not asserted in code.

## 2026-12-06 — **§16.6 empty-payload edge decided** (alert/source raw payload)

- [x] **16.6 — Empty-payload edge.** Decision: a falsy stored `raw_payload` (model default `{}`) is
  treated as “no raw payload captured”, not rendered as a meaningless `{}`. Alert detail raw-payload
  tab now shows `No raw payload captured.` for the empty default and renders pretty-printed JSON for
  a non-empty payload (`ui/templates/ui/alert_detail.html`). Source-detail Raw data tab keeps
  “No raw data yet.” for “no alert ingested”, and shows “No raw payload captured.” when the latest
  alert exists but its payload is the empty default (identity metadata still shown;
  `ui/templates/ui/source_detail.html`). Evidence: `tests/conformance/test_alert_detail_raw_payload.py`
  (empty-default => empty state, non-empty => rendered JSON) + extended
  `tests/conformance/test_source_detail_raw_data.py`; related raw-payload/viewer suites passing
  (51 passed). Full-suite gate was in progress at record time (user-run).

## 2026-12-06 — **Priority 1 security follow-ups closed** (S3, S5, M3)

Plan: `docs/planning/PLAN-2026-11-28-priority-1-security-followups.md`. Verification:
`docs/verification/VERIFY-2026-12-06-priority-1-security-followups.md`. User-run full suite:
**4602 passed, 8 skipped, 15 warnings, 2 subtests passed in 763.08s (0:12:43)**.

- [x] **S3 — API login hardening.** `POST /api/v1/login` now enforces per-account+IP lockout in the
  Django cache (`5 failures / 15 min window / 15 min lockout`, reset on success) with generic
  responses (`400 AuthenticationError` for bad creds, `429` + `Retry-After` for lockout; no
  enumeration / remaining-attempts leak). Proxy trust is fail-closed by default (`REMOTE_ADDR`
  only); `X-Forwarded-For` is trusted only when `AMALTHEA_TRUSTED_PROXY_COUNT>0` and DRF
  `NUM_PROXIES` is synced. (`identity/ratelimit.py`, `compat/views.py`, settings/docs/tests.)
- [x] **S5 — Attachment aggregate controls.** Attachment uploads now enforce configurable per-request
  and per-case file-count/byte caps (defaults `20 files / 100 MiB` per request, `200 files / 1 GiB`
  per case). Validation happens before permanent storage; a rejected batch is atomic (no stored
  files/rows). Extensions are derived from validated content type via a fixed allowlist and the
  stored basename is sanitized (client filename/suffix never selects the storage path). New uploads
  only; existing blobs unchanged. (`cases/views/attachments.py`, settings/docs/tests, PG race
  harness.)
- [x] **M3 residual — playbook secret refs/masking/reveal.** Secret-bearing HTTP playbook config
  values support strict `${env:UPPER_SNAKE_VAR}` references + `__secretFields` metadata. Normal
  API/UI reads mask literal secrets (`<redacted>`) while keeping refs visible and flag
  `secretsNeedRotation`; no raw secret values are returned by normal reads. Masked round-trips
  preserve stored values. SuperAdmin-only reveal is audited (`playbook.secret_revealed`, field
  names only) and `Cache-Control: no-store`. Executor resolves refs just-in-time (after SSRF-safe
  handling), redacts resolved values from logs/errors, and fails closed on missing/invalid refs.
  Conservative migration `0009_playbook_secret_refs.py` marks/converts only unambiguous
  env-matched literals; unresolved literals remain masked/flagged for operator rotation.
## 1. Specification & decisions

- [x] **TheHive 5.8.0 ground-truth contract extracted**
  Fetched the official `openapi.yaml` from the TheHive-5 repo rather than relying on recall, and
  derived the wire contract from it: UUID internally / `_id` as a string on the wire; epoch-millisecond
  timestamps; `severity` 1–4, `tlp` 0–4, `pap` 0–3; task statuses
  `Waiting|InProgress|Completed|Cancel`; error envelope `{"type","message"}` with
  `BadRequest` / `AuthenticationError` / `AuthorizationError` / `NotFoundError` / `GenericError`.
  Also settled two things recall would have gotten wrong: observables are **global** entities with
  `dataType`/`data` (not case-owned `type`/`value` records), and statuses are **entities** with a
  derived `stage`, where unknown values are tolerated on ingest and recorded in `ingestion_warnings`.

- [x] **ADR-001 — backend framework** `docs/decisions/ADR-001-backend-framework.md` — *Accepted*
  Django 5.x + DRF + Channels over FastAPI: native ORM/admin/auth, one process serves HTML + API +
  WebSockets, mature Celery support. Accepted cost: async/sync boundary complexity; a real async
  client (Falcon/uvicorn workers) is left as an open question.

- [x] **ADR-002 — TheHive API compatibility** `docs/decisions/ADR-002-thehive-api-compatibility.md` — *Accepted*
  The defining scope decision. **Compatibility applies to the external integration endpoints and their
  accepted data formats — not to TheHive's UI behaviour.** Amalthea serves both an internal,
  Django-clean representation and a TheHive-shaped wire representation from the same resources; internal
  code never sees wire field names. Also fixes a config-breaking name collision (`source` on both
  `Alert` and `IngestionSource` would have shadowed `Alert.source` at class scope).

- [x] **Plan finalized and approved** `docs/planning/PLAN-2026-10-03-thehive-compatible-mvp.md` — *Approved*
  Goals, non-goals, stack rationale, data model, endpoint inventory, UI direction, Phases 0–10 with
  per-task acceptance criteria, security model, testing strategy, 12 risks, 12 deviations, 5 open
  questions.

- [x] **Superseded plan archived** `docs/planning/PLAN-2026-10-03-foundations-mvp.md` — marked *Superseded*

- [x] **Implementation brief written** `docs/planning/BRIEF-2026-10-03-phases-1-6.md`
  Wave breakdown, the one-way `compat/` dependency rule, and explicit stop-and-report gates per phase.

- [x] **Comparison against reference projects** — TheHive, DFIR-IRIS, Aurora-IR, Kanvas, FIR
  Positioning settled: case management, not ticketing; orchestration, not a separate SOAR; a schema-
  agnostic receiver; observables as standalone entities. Confirmed TheHive (Cortex) is action-based
  *and* alert-based, which drove the decision to commit to the alert-based path.

---

## 2. Environment (Phase 0)

- [x] **Virtualenv + full stack installed** — Python `3.14.6`, Django `5.2.17`
- [x] **Dependencies pinned and closure proven reproducible** — 95 packages, byte-identical closure
  (`scripts/lock.sh`); originally 95 with base+dev resolved from scratch
- [x] **`pyproject.toml`** — ruff, pytest, coverage, mypy strict, bandit, build metadata
- [x] **`docker-compose.yml`** — PostgreSQL 16 + Redis 7; `docker-compose config` exits `0`
- [x] **`.env.example`, `.gitignore`**
- [x] **`.venv` dependency closure re-verified after environment drift** — an abandoned
  `pip-compile` attempt left a third partial install; cleaned back to an exact 95-package closure

---

## 3. Code implemented

### Phase 1 — Django foundations *(code complete; two ACs unverified → TODO 5.8)*
- [x] Settings split `base` / `dev` / `test` / `prod`, `USE_TZ=True`, `TIME_ZONE="UTC"`
- [x] ASGI entrypoint and Celery app; DRF configured
- [x] `manage.py check` → **0 issues**
- [x] `manage.py migrate` → **runs on a fresh SQLite DB** (was broken: `H2`)
- [x] Health endpoints implemented
- [x] App skeletons: `core`, `identity`, `cases`, `alerts`, `observables`, `ingest`, `automation`, `realtime`, `services`, `compat`

### Phase 2 — Wire-first foundation *(partial → remainder in TODO 5.1)*
- [x] `compat/time.py` — epoch-ms ↔ datetime, both directions
- [x] `compat/enums.py` — task statuses, TLP, PAP, severity, `stage_from_alert_status`
- [x] `compat/errors.py` — the `{"type","message"}` envelope
- [x] `compat/auth.py` — API-key lookup
- [x] `compat/mappers/` — bidirectional mapper skeletons
- [x] Conformance fixtures from the real TheHive 5.8.0 spec (`tests/fixtures/thehive/case_example.json`)
- [ ] DRF serializers, the ingest DTOs, and full mapper coverage → **TODO 5.1**

### Phase 3 — Domain models & migrations
- [x] All 19 domain/supporting models and **20 migrations**
- [x] All 31 FKs carry explicit `on_delete` **and** `related_name`
- [x] Seeds: statuses, observable types, custom fields, tags
- [x] `makemigrations --check --dry-run` → **no changes**
- [x] Seeds idempotent via `get_or_create`; migrations contain no destructive operation; the
  `0001`/`0002` split is Django's standard circular-FK disambiguation

### Phase 3 gate remediation — 4 Criticals + the HIGH batch *(implemented; re-gate pending → TODO 1.11)*
All independently re-verified by the planner, because the implementing agent was cancelled and never
reported.
- [x] **`C1`** `cases/numbering.py` — case numbering fixed. **Exceeds the brief**: `pre_save()` on a
  custom `AllocatedNumberField` (the only hook `bulk_create()` also passes through), a batch allocator
  because Django renders a batch's full parameter list before INSERT, and `deconstruct()` pinning the
  field path so migrations survive the class moving. The `save()` guard was **kept**, with the mypy
  "unreachable" resolved by annotating `number: int | None` rather than deleting correct logic.
- [x] **`H2`** `manage.py` now defaults to `amalthea.settings.dev` — `migrate` works, so AC3.1 is
  verifiable for the first time
- [x] **`H1`** The four vacuous schema tests rewritten over all 19 tables, plus
  `test_mutation_probe.py`, which applies **real `ALTER TABLE` mutations** and re-runs the assertions
  to prove they can fail
- [x] **`C3`** `ingest/references.py` — `sha256:<digest>` synthetic `source_ref`, surfaced as
  `source_ref_synthesised` so it is recorded in `ingestion_warnings`
- [x] **`H3`** `observables/hashing.py` — `data_hash` + unique `(data_type, data_hash)`
- [x] **`H5`/`L1`** enum `choices` + CHECK constraints; **`M1`** redundant indexes dropped;
      **`M2`/`M3`** `source_id` → `ingestion_source`

---

## 4. Quality & verification

- [x] **`ruff check .`** — 1 remaining error (`W292`, trailing newline in the new mutation probe)
- [x] **`ruff format --check`** — 122 files formatted
- [x] **`pytest`** — **185 passed** (up from 18)
- [x] **`mypy amalthea`** — **0 errors** (was 4) via targeted per-module overrides, no weakening of
  global strictness
- [x] **Coverage 68% → 73%** — reported as a non-blocking signal per plan §13 #13
- [x] **Phase 3 schema review executed** by the `db-postgres` expert
  Report: [`docs/reviews/REVIEW-2026-10-03-phase3-schema-gate.md`](./docs/reviews/REVIEW-2026-10-03-phase3-schema-gate.md)
- [x] **Plan amended per the review** — the reviewer correctly identified several findings as planner
  edits rather than its own work: §6.1 (`correlation_key`, `source_ref` fallback, `ingestion_source`
  rename, `data_hash`), §6.3 (four missing indexes + a redundancy rule + the GIN deferral), §12 R10–R12,
  §13 #10–#12
- [x] **Coverage-gate decision recorded** — plan §13 #13: ≥80% enforced at the Phase 6 MVP gate, not
  per phase, because a per-phase gate would force filler tests that assert nothing

### Verified correct by the gate review
- [x] All 19 domain tables use the UUID base model
- [x] `on_delete` semantics are sound: `PROTECT` on status/data_type (cases cannot be orphaned),
  `SET_NULL` on `Alert.case` (matches TheHive's unlink-on-delete), `CASCADE` on case-owned children
- [x] Both uniqueness constraints genuinely raise `IntegrityError`
- [x] All 10 `JSONField`s map to `jsonb` with a safe `default=dict`
- [x] `Task` lives in `db_table="task"` inside the `cases` app, per brief §1
- [x] **Four hot paths confirmed index-served** via `EXPLAIN QUERY PLAN`: alert queue, case lookup by
  number/UUID, timeline newest-first, and observable lookup **and** fan-out
- [x] **Module C's cross-case graph query** works and is index-served — the product's headline
  differentiator is genuinely in place

---

## 5. Process

- [x] **Reviewer refuted 2 of the planner's own 4 findings with executed evidence** — recorded rather
  than quietly dropped. `IntegerField` has `empty_strings_allowed = False`, so the `number is None`
  guard *does* fire; the mypy "unreachable" is a `django-stubs` artifact. The R4 SQLite/Postgres
  divergence exists but is **inverted** from the prediction: SQLite fails loudly, Postgres would fail
  silently under concurrency.
- [x] **Root cause of the gate failure identified** — four of six Phase 3 schema ACs were "verified" by
  tests that cannot fail, one with a literal `pass` body. This is why four Criticals reached a green
  suite. Recorded as risk R11 with the rule *a passing AC is only evidence once its failure mode has
  been demonstrated.*
- [x] **Tracking established** — `TODO.md` / `COMPLETED.md`, with every item cross-referenced to its
  source (AC number, review finding ID, or decision ID) and gated items marked with what they block
- [x] **Local git repository initialised** — `git init -b main`, 156 tracked files, commit `14d4fc2`
  capturing the verified baseline. Pre-commit checks confirmed `.venv/`, caches, `.env`, and
  `*.sqlite3` excluded, no oversized files, and no secrets in staged content. Promotion to a GitHub
  remote is deferred by decision and tracked in TODO §4.5 — including the two things that must be
  resolved first: **`AGENTS.md` calls the project open-source but no `LICENSE` file exists**, and the
  default repo visibility needs confirming against that intent.

## 2026-10-05 — Round-2 remediation wave (1.14–1.19)

- [x] **`C-2` / TODO 1.14 — `on_delete` audit made total.** The old probe
  (`"on_delete" in field.deconstruct()[3]`) passed on precisely the value it needed to catch, because
  `ForeignKey.deconstruct()` **omits** `on_delete` when it is `CASCADE`. Now reads
  `field.remote_field.on_delete` and pins the full policy for all 35 FKs. The `CASCADE` surface is
  enumerated explicitly (17 entries) since "can this child outlive its parent" is a domain judgement
  the schema cannot supply. **Mutation-verified:** `AlertTagLink.alert` `CASCADE`→`SET_NULL` fails.
- [x] **`H-5` / TODO 1.15 — the over-prune corrected, not reverted.** Restored the implicit index on
  the *right*-hand column of each `UNIQUE(case, custom_field)` composite. The guard now re-derives the
  whole prune from live DDL, so over-pruning fails by construction. Discovered mid-remediation that the
  prune was **correct** on the link tables — `AlertObservable` both FKs are prefix-covered — so that is
  preserved rather than blanketly restored.
- [x] **`H-6` / TODO 1.16 — explicit numbers advance `case_number_seq`**, in `pre_save` and through
  `bulk_create`. Mutation-verified. **Still Postgres-blind** (§3.1): SQLite's `MAX(number)+1` reads
  the row just written, so the collision cannot be reproduced locally; the test skips with that reason
  instead of passing vacuously.
- [x] **`H-7` / TODO 1.17 — backfill uses the runtime's `canonical_value()` normalisation**, and tests
  now assert a backfilled row satisfies the identical digest invariant as a runtime-created one.
- [x] **`H-1`/`H-3`/`H-4`/`L-2` / TODO 1.19 —** partial-index predicate guarded both ways,
  `idempotency_key` and `slug` uniqueness asserted against live keys plus duplicate-insert
  `IntegrityError`, and the three M2M through models declared explicitly with `db_index=False` on the
  covered side.
- [x] **Two independent agent dispatches were lost to provider rate limits** (`Rate limit exceeded`),
  each leaving an uncommitted, gate-red tree with no report. Recovered by treating the filesystem as
  the source of truth rather than any claim about it, and by finishing the interrupted work directly.
  Two defects introduced by the interrupted work were caught only because the gate was run:
  `AlertStatus.stage` was given flat string `choices` (**Django's own system check rejects this** — a
  `type: ignore` would have silenced mypy and left a broken app), and `correlation_key` had been
  silently narrowed 256→200 with `default=""` dropped, contradicting plan line 103. Both reverted.
- [x] **A recurring migration trap was diagnosed and prevented.** Two auto-generated migrations pinned
  a dependency on the *leaf* `observables/0004`, which made Django cascade-unapply `cases`/`alerts`
  during the seed-rollback tests and left teardown flushing against a renamed-away `case_record`
  table — 9 errors, same `no such table` signature `alerts/0005` had already documented and worked
  around. Both dependencies re-pinned to `observables/0002_seed`, the newest state actually required.
- [x] **Gate green: 286 passed, 1 skipped** (up from 214), ruff clean, `mypy` 0 errors across 73 files
  with a cold cache, migrations synchronized, Django system check clean.

## 2026-10-05 — Phase 3 gate round 3 (independent review)

- [x] **Round-3 gate run against `bda16e5`.** Verdict **FAIL — 0 Critical, 5 High.** Report:
  `docs/reviews/REVIEW-2026-10-05-phase3-schema-gate-round3.md`. Critically, **all eight in-scope
  round-2 items were independently verified closed**, and the round-1 `C-1` evidence defect did not
  recur — all 15 mutation guards land real DDL changes and produce concrete failure text. The two
  prior rounds' Criticals are genuinely gone.
- [x] **Two reviewer claims independently re-tested rather than accepted.** My first attempt to
  reproduce `H3-1` used `data_hash(o.normalized_data)` instead of `data_hash(canonical_value(o))`,
  which showed no staleness and would have led me to wrongly reject a valid High; a second attempt
  inserted a value the constraint happened to still catch. Re-reading the code and testing the
  single-row case showed the reviewer right: with one row present, flipping `is_case_sensitive` and
  re-inserting the same artifact **is admitted as a duplicate**.
- [x] **`H3-2` verified by direct A/B experiment.** My dependency-pin comment claimed the pin
  prevented a `case_record` cascade. Both pins unapply the **same 13 migrations**; the pin only
  changes rollback *order*, turning a loud corruption into a silent one. Comments rewritten with the
  measured behaviour and the false safety claim explicitly retracted.
- [x] **Honest status:** the seed-rollback path is broken on SQLite under *any* dependency choice,
  because `observables/0003` + `alerts/0004` are not cleanly reversible. That is now tracked as its
  own finding rather than papered over by a comment that claimed a fix it never provided.

## 2026-10-05 — H3-3: the R11 standard can no longer be satisfied by mentioning a keyword

- [x] **`test_mutation_standard.py` was itself the loophole.** It enforced the standard with
  `any(m in src for m in VERIFIED_MECHANISMS)` — a substring search over the guard's own source. A
  `test_mutation_*` guard that mutated nothing and merely mentioned `_meta` passed. An enforcement
  mechanism weaker than the standard it enforces is the one failure mode R11 exists to prevent, and
  it survived two gate rounds undetected.
- [x] **Rewritten around AST analysis.** `analyse_guard()` requires a *located mutation site*
  (verified DDL context manager, self-verifying helper, raw `cursor.execute`, or an attribute
  assignment) **and** a *located verification site* (DDL read-back, self-verifying helper, or an
  `assert` reading the mutated attribute back). Matching on AST attribute nodes rather than substrings
  is what stops a guard faking its read-back from a string literal or a comment — both are now
  rejected cases.
- [x] **Negative self-tests make the standard non-vacuous in its own right.** Six deliberately-broken
  guards must be rejected (the exact round-3 bypass, a tautology, a bare local rebind, an unverified
  attribute edit, and read-backs faked from a string and from a comment); four sound guards must be
  accepted so the fix cannot degenerate into rejecting everything.
- [x] **Two structural tests block regression to the old technique:** no name in the module may be
  bound from `inspect.getsource`, and `analyse_guard` may not gain a text parameter.
- [x] **The standard immediately caught a real gap in the guards, not just in itself.** Guards 2 and
  4 mutated `remote_field.related_name` and `login.null`/`login.blank` and then asserted the
  consequence — without ever asserting the assignment took effect on the object the real assertion
  reads. Both now read the value back first. This is the first time the standard has flagged the
  guards rather than the code under test, which is the behaviour R11 was written to produce.
- [x] **`test_the_mutation_helper_still_verifies` was rewritten to be behavioural.** It previously
  read `inspect.getsource(schema_mutation)` and grepped for the sentinel string — the very technique
  this file forbids, used to protect the mechanism that forbids it, and it would have passed if the
  string survived only in a comment. It now *executes* `schema_mutation` over an unchanged table and
  requires the no-op to raise, with a positive control so the assertion cannot pass for the wrong
  reason.
- [x] **Mutation-verified, three ways.** Neutering `analyse_guard` fails all 6 rejection cases;
  reverting the read-back matcher to a raw substring test fails 6 tests; dropping the helper folding
  fails 4. Gate: **298 passed, 1 skipped** (was 286).

## 2026-10-06 — Phases 4–6 & 9: the MVP loop ships, end to end

- [x] **`H3-1` — vocabulary changes no longer silently invalidate stored digests** (commit `7bea08a`).
  `ObservableType.save()` re-hashes affected `Observable` rows when `is_case_sensitive` flips; a
  backfill path handles post-re-canonicalisation collisions. Mutation-verified.
- [x] **`H3-4`/`M-1` — `correlation_key` is derived** (commit `ac6c8b0`). `ingest/mapping.py`
  extracts it from `correlation_key`/`correlationKey`/`correlation` JSON-path rules via jsonpath-ng;
  the `(correlation_key, date)` index is now actually exercised.
- [x] **Phase 4 — Webhook ingestion hardened** (commit `b3643ed`). Hasher-backed secret check,
  non-object/depth refusal, per-request env limits (`WEBHOOK_MAX_BODY_SIZE`, `WEBHOOK_MAX_DEPTH`),
  per-source + per-IP cache throttling, idempotent replay (201 new / 200 replay). 36 hardening tests.
- [x] **Phase 5 — Escalation, observables, tasks, timeline.** Webhook → alert → case import/merge →
  typed observable extraction with global dedupe → cross-case graph; `{idOrName}` by UUID or case
  number. `test_mvp_loop.py` plus `test_case_numbering.py` cover the path.
- [x] **Phase 6 — Orchestration gateway closes the MVP loop** (commits `f2788a4`, `b8fa95b`).
  Domain events → Celery with `idempotency_key`, dispatched on `transaction.on_commit` (AC6.6
  rollback safety), SSRF-guarded executor with redirect hop cap and output size cap, results written
  to `AutomationRun.output_log` **and** the case timeline. **Real bug found by smoke test:** the
  idempotency key was scoped to the observable alone, so linking a shared observable into a second
  case reused case A's run — scoped per (observable, case) link instead. 22 executor tests + 6
  loop tests.
- [x] **Phase 9 — Minimal analyst UI** (commits `d150f01`, `dd2354d`). Server-rendered Django
  templates + HTMX + dark keyboard-first CSS: dashboard, alert triage (escalate/merge), case ledger
  (status, notes, tasks, artifacts, timeline), automation and sources pages. Session auth, POST-only
  mutations, CSRF, WCAG-aware severity rendering (text + colour). Fixed `LOGIN_URL` so anonymous
  visits land on `/login` instead of Django's stock 404. 25 UI-loop tests.
- [x] **The AGENTS.md §4 MVP loop is proven live, not just in tests.** Real HTTP against a running
  dev server: webhook 201 → UI login → escalate → `attacker@example.net` extracted → `enrich-mail`
  playbook Success → timeline entry. Dev settings run Celery **eager** so no Redis is needed locally.
- [x] Gate at this state: **429 passed, 1 skipped** (the skip is the Postgres-only H-6 sequence
  collision test, TODO §3.1).

## 2026-10-06 — Cheap closes

- [x] **2.4/`M5` — reverse-direction link-table indexes were verified already present**
  `caseobs_obs_case_idx (observable, case)` and `alertobs_obs_alert_idx (observable, alert)` exist in
  live DDL and are asserted in `test_indexes.py` — declared during the round-2 H-5 work. TODO item
  marked done.
- [x] **2.2 — mypy strict is clean** — 88 source files, 0 errors, `make check` green. Residue items
  from the earlier listing (celery stubs, channels arg-type, custom-field generic bounds) resolved
  via documented per-module overrides.
- [x] **4.1 — `README.md` written.** Quickstart, TheHive compatibility statement, architecture
  summary, repo map, production notes, links to plan/ADRs/reviews. Unblocks `pyproject.toml`
  packaging.
- [x] **Decisions 3.2–3.6 recorded** in plan §14 (single-tenant + nullable org FK; sanitized
  CommonMark; independent `Alert.type` taxonomy; severity default 2 + warning; per-source
  `correlation_key` with 10-minute default window). Each matches the already-implemented code, so
  these are recordings, not retrofits.
- [x] **TODO.md rewritten** to reflect reality: Phases 4–6/9 marked done, round-3 highs resolved,
  most 2.5 items closed, remaining open work re-scoped (Phase 7 next, Postgres gate, coverage 78%→80%).

## 2026-10-06 — Postgres gate (TODO 3.1) executed

- [x] **§3.1 Postgres verification — DONE.** Full conformance suite on real PostgreSQL 16
  (`--ds=amalthea.settings.test_pg`): **408 passed, 24 skipped, 0 failures**. SQLite `make check`
  stays green: **429 passed, 3 skipped**.
- [x] **Review round-3 §6(a)–(e) closed** (`docs/reviews/REVIEW-2026-10-05-...round3.md`).
  - (a) H-6 collision test + (c) L-3 prefix guard + (d) btree tuple cap: settled green on Postgres.
  - (b) sequence race: **fixed** in `cases/numbering.py` — `setval`'s stale read is now serialized by
    `pg_advisory_xact_lock(hashtext('case_number_seq'))` (FOR UPDATE and LOCK TABLE are both rejected
    by Postgres for sequences). New `test_h6_concurrent_imports_cannot_walk_the_sequence_backwards`
    (Postgres-only, two-session barrier) fails against the pre-fix SQL (2/10 runs with the window
    widened) and passes 10/10 now; the lock token is also text-pinned in the statement test.
  - (e) `ar_pending_idx`: new Postgres-only `test_the_postgres_planner_picks_the_pending_run_index`
    (EXPLAIN with `enable_seqscan=off`: Pending sweep must be an index scan with no Sort; Success
    sweep must not touch the index). Bite-proven: recreating the index without the `WHERE` clause
    makes the Success sweep use it, failing the guard.
- [x] **AC1.3 live** — `celery -A amalthea inspect ping` against a real worker on the Redis broker:
  `pong, 1 node online`. (Broker URL required `CELERY_BROKER_URL=redis://...`; prod settings rely on
  env as documented.)
- [x] **AC1.4 live** — `/readyz` → HTTP 200 `{"status":"ok"}` with Postgres migrated + Redis up;
  503-when-Redis-down path remains covered by `test_readyz_fails_when_redis_is_unreachable`.
- [x] **pytest-django gotcha fixed while here:** content-type poisoning from
  `transaction=True`-without-`serialized_rollback` teardown flushes (m11 + H-6 + the new concurrency
  test now all use `serialized_rollback=True`); `test_numbers_increase_and_are_unique` asserts
  relative monotonicity instead of absolute numbers because Postgres sequences are non-transactional.

## 2026-10-06 — Phase 7: the realtime ledger closes the loop

- [x] **Ledger choke point.** All timeline writes flow through one service
  (`realtime/ledger.py::append_timeline_event`); `SCANNED_APPS` grew `alerts/` so the schema-mutation
  guard proves the choke point (re-introducing a direct `TimelineEvent.objects.create` in
  `alerts/escalation.py` fails `test_the_ledger_service_is_the_only_writer_of_timeline_rows`).
- [x] **WebSocket sync protocol** (`/ws/case/{id}/`): `ledger.append` events publish per-case,
  `ping`/`pong`, `sync` replays missed events by id. `test_ws_integration_client.py` exercises the
  real Channels in-memory layer: 4401/4000 "refused" events prove per-room fan-out, and the
  HTMX fallback re-reads the timeline when WS is unavailable.
- [x] Gate: **440 passed / 3 skipped** on SQLite (`make check`); Postgres `test_pg` suite stays green.

## 2026-10-06 — Phase 8: Query API (T2)

- [x] **`POST /api/v1/query`** drives TheHive-shaped reads without leaking the internal ORM: steps
  `listCase/listAlert/listObservable/listAny/getCase/filter/sort/page/count`, operators
  `_eq/_ne/_gt/_gte/_lt/_lte/_between/_in/_like/_has/_and/_or/_not`, bare-array responses with
  `X-Total` when requested, epoch-ms timestamps, `count` answering a bare int. Unimplemented ops
  400 naming the operator. Bodies are built with the real thehive4py builders in the suite.
  (Brief: `docs/planning/BRIEF-2026-10-06-query-api.md`; deviations P8-1..P8-7 in plan §13.)
- [x] **AC8.4 verified live, not just in tests.** thehive4py 2.1.0 unmodified against a running
  prod-settings server (seeded local Postgres container): `case.find` → 1 case, `alert.create` →
  201, `alert.merge_into_case` → `OutputCase`, `case.get_timeline` → `{"events": [...]}` with
  `alert.occurred`. **The live gate surfaced three gaps closed in this phase:**
  - `POST /api/v1/alert` (T1 `InputCreateAlert`) existed only as a webhook path — `alert.create`
    returned 405. Added the create endpoint (P8-5).
  - `merge/{caseId}` returned the **alert**, but 5.8.0's contract and thehive4py say the **case**
    (P8-6).
  - `channels-redis` was configured by prod settings but never a pinned dependency; the merge's
    ledger publish hit `ModuleNotFoundError` (P8-7). Pinned `channels-redis==4.3.0`.
  - Also: `GET /api/v1/case/{id}/timeline` now returns `{"events": [...]}` (5.8.0 `OutputTimeline`,
    P8-1) — the internal Phase 7 ledger shape is untouched.
- [x] Final gate: SQLite `make check` **491 passed / 3 skipped**; Postgres `test_pg`
  **470 passed / 24 skipped** (query suite is 50 tests). mypy/ruff clean; `makemigrations
  --check` clean (query app adds no models).

## 2026-10-07 — Phase 10a: T1 surface closure + Phase 10: Conformance, Security & Performance

Plans: `docs/planning/PLAN-2026-10-07-phase10-t1-closure.md` /
`BRIEF-2026-10-07-phase10-t1-closure.md`. User-approved **Option 1**: implement the missing T1
endpoints rather than shrink the contract (AC10.1/AC10.3 required them to exist).

- [x] **The twelve missing T1 groups now exist.** `POST /api/v1/login`; `GET/POST /logout`;
  `DELETE /alert/{id}`; `POST /alert/{id}/observable` (links `AlertObservable`, no automation
  dispatch at link time — the case path owns that); `DELETE /case/{id}` (alerts survive via
  `SET_NULL`, tasks/links/timeline/customFieldValues cascade); `DELETE /case/{id}/alert/{alertId}`
  (unlink + `alert-removed` ledger entry); `POST /case/{caseId}/customEvent`;
  `GET/PATCH/DELETE /task/{taskId}` (task statuses are the model's `Waiting/InProgress/Done`);
  `PATCH/DELETE /customEvent/{eventId}` (system kinds → 400); `GET /customField`;
  `PATCH/DELETE /observable/{id}`. New serializers `task_json`, `custom_event_json`,
  `custom_field_json`, `user_json` in `core/serializers.py`. All mutations scoped via
  `ScopePermission` wired into `DEFAULT_PERMISSION_CLASSES` (P10-z); read-only keys now 403 on every
  mutable verb including `POST /api/v1/query`.
- [x] **`compat/mappers/` deleted** (P10-a): nine empty stub files, zero importers — dead weight
  that blocked the coverage gate (supersedes §13-13). Wire rendering lives only in
  `core/serializers.py`.
- [x] **Conformance surface added.** `test_t1_surface.py` (42 contract tests), `test_unknown_fields.py`
  (33, unknown-field policy), `test_authz.py` rewritten as a 31-route × 4-actor matrix (125 rows),
  `test_thehive_fixtures.py` rewritten with pinned keys (13), new golden fixtures
  (task/custom_event/custom_field/user/alert_observable). Two latent bugs found and fixed:
  `case_task_create` defaulted `"Todo"` (violates the PG CHECK constraint; now `"Waiting"`) and a
  `@api_view` decorator misuse that 500'd every task creation.
- [x] **Security-auditor pass (Wave C) + fix burst.** F1 (login type-hostility + exception-text
  leak), F3 (unbounded customEvent title), F5 (`parse_timestamp` inf/nan 500), F6 (envelope echoes
  `str(exc)`), F7/F8 test/doc pins — **fixed**. F2 (org-blind case/alert resolution) and F9 (prod
  cookie/secret hardening) **recorded, deferred to the tenant-isolation follow-up** (nothing sets
  `owner_org` today), alongside the F3-observable blast-radius belt suggestion. pip-audit 0 CVEs;
  bandit no new findings.
- [x] **Postgres EXPLAIN review (Wave D) → AC10.5 MET.** All five hot paths index-driven (<2ms at
  6k alerts / 29k timeline / 5.8k automation-run seed on scratch DB `amalthea_perf`).
  `events_after` keyset rewritten (range predicate + negated tie-break) — D-F1 was filtering
  12,501 rows for a 50-row page on PG, invisible on SQLite. `test_ledger_keyset.py` pins the
  semantics. Borderline D-F2 (one case owning ~86% of the timeline) recorded; mitigation = paging.
- [x] **Final gate (2026-10-07):** SQLite `make check` **724 passed / 3 skipped** (baseline 491/3);
  Postgres `test_pg` **703 passed / 24 skipped** (baseline 470/24); coverage **83.07%** (gate
  ≥80 — TODO §2.1 DONE); ruff check + format clean (164 files); mypy clean (86 files);
  `makemigrations --check` clean (no new migrations). Deviations P10-1..P10-11 recorded in plan §13;
  verifier report: `docs/planning/VERIFY-2026-10-07-phase10.md`.
- [x] **Verifier closure (2026-10-07).** The read-only verify pass (23 Met / 2 Deviated / 0 Not Met)
  surfaced one real interop defect and four test gaps, all now closed:
  - **V1 — slashless `POST /api/v1/case/{id}/observable` answered 405** — the exact spelling
    thehive4py 2.1.0 posts (`endpoints/observable.py:38`). The pre-wave route split served GET on
    the slashless path and POST on the slashed one; both spellings now resolve to one GET+POST
    dispatcher (`case_observable_list` / undecorated `case_observable_add` helper, the
    `case_task_list` pattern). DRF `MethodNotAllowed` also now maps to a fixed `BadRequest`
    envelope instead of stringifying `ErrorDetail` into `GenericError` (`compat/errors.py`).
    Pinned by `test_case_observable_post_slashless_is_the_spelling_thehive4py_uses`.
  - **V3/V4 — three untested §7.2 rows pinned:** `POST /logout` (parametrised over GET+POST),
    `POST /alert/{id}/import/{caseId}`, the array-`data` branch of `POST /alert/{id}/observable`.
  - **V5 — two matrix gaps pinned:** `alert-import-into` added to the authz matrix; the
    per-IP webhook counter got `test_throttling_is_per_ip_not_global`; the
    `case-observable-create` authz + unknown-field rows now post **slashless** (the real spelling).
  - **Durability:** the five `EXPLAIN` transcripts moved from ephemeral `/tmp` to committed
    `docs/perf/`. Deviations P10-12/P10-13 record all of it.
  **Post-closure gate:** SQLite `make check` **733 passed / 3 skipped**; Postgres `test_pg`
  **712 passed / 24 skipped**; coverage **83.10%**; ruff + mypy clean.

## 2026-10-07 — Phase 11: CI workflow + hash-pinned requirements

Plan: `docs/planning/PLAN-2026-10-07-ci-hashed-requirements.md`. Closes TODO **§4.3** (hash-pin the
requirements) and **§8.6** (guard the CI invocation itself). User-selected next wave after Phase 10
(TODO commit `7a4ffd0`). Zero Django code, zero migrations — devops/tooling only.

- [x] **`scripts/lock.sh` rewritten** — freeze-subtraction (P11-1, unhashed) replaced by
  `pip-compile --generate-hashes` over the existing exact pins (self-referential input, no `.in`
  layer per P11-3). Dev pass: `-c base.txt` constraint + `--allow-unsafe` (pins pip/setuptools) +
  `--no-strip-extras` (P11-5) + a Python filter that drops base-overlapping entries so runtime/dev
  name-sets stay disjoint. Output header normalised so `make lock` is **byte-identical across runs**
  (AC2 — verified on three consecutive runs).
- [x] **Closure invariant, machine-checked.** `parse_closure` (extras-aware, continuation/hash
  aware, follows `-r` includes) compares the git-HEAD snapshot against the regenerated multiset; the
  only allowed diff is the 6-entry bootstrap allowlist (`build` 1.6.1, `pyproject-hooks` 1.3.3,
  `pip-tools` 7.6.2, `wheel` 0.48.0, `pip` 26.2.1, `setuptools` 84.0.0). Verified with a standalone
  parser: diff is **exactly** those six. `--check` mode exits non-zero when the committed files
  differ from what the lock produces — CI gate.
- [x] **All-platform hashes.** base.txt: **49 pkgs / 710 hash lines**; dev.txt: **54 pkgs / 878 hash
  lines**; zero hash-less pins (AC3); `pip install --dry-run --require-hashes -r
  requirements/dev.txt` exits 0 (AC5). Hashes come from the PyPI JSON API (every platform wheel), so
  a mac-generated lock installs on Linux CI.
- [x] **`.github/workflows/ci.yml`** — the DoD on a fresh runner: Python 3.14 (local parity),
  `postgres:16-alpine` service container (amalthea/amalthea, `docker-compose.yml` parity),
  `permissions: contents: read`, concurrency cancellation. Steps are exact locally-verified
  commands: install with `--require-hashes` → `make check` → Postgres suite (`test_pg`) → coverage
  gate (`fail_under=80`, P11-2) → `scripts/lock.sh --check` → `pip-audit`. YAML parse-verified via
  PyYAML; `.yml` is inside the pre-commit hook's code-scope regex (`pre-commit.sh:22`).
- [x] **Gates unchanged by hashing (AC6).** SQLite `make check` **733 / 3 skipped**; Postgres
  `test_pg` **712 / 24 skipped**; coverage **83.47%** (Phase 10: 83.10%); `pip-audit` **0 CVEs**;
  ruff/mypy/django-check/migration-sync green via `make check`.
- [x] **Recorded.** Master plan §13 Phase 11 record with P11-1..P11-6; TODO §4.3/§8.6 closed with
  figures; verifier report: `docs/planning/VERIFY-2026-10-07-phase11.md`; runner-side validation of
  the workflow is the first-push item (§4.5, deferred by user decision).

## 2026-10-07 — `docs/spec/`: implemented-system specification (TODO §4.4)

Plan: `docs/planning/PLAN-2026-10-07-docs-spec.md`. Documentation-only wave: zero Django code, zero
migrations. Closes TODO **§4.4** ("`docs/spec/` is empty"). The spec describes the **shipped** system
through Phase 11, not the plan's intent; the code + `tests/conformance/` are the source of truth and
the spec is the pointer-rich map.

- [x] **Eight files created** under `docs/spec/`: `README.md` (index, drift policy, evidence map),
  `data-model.md` (per-app tables/fields/FKs/constraints/indexes with verbatim constraint names),
  `api.md` (full `/api/v1/` route table, bodies, wire renderers, error envelope),
  `realtime.md` (WS route, 4401/4000 close codes, `sync`/`timeline` frames, ledger choke point),
  `automation.md` (trigger set, dispatch/idempotency, sweep index, executor SSRF safety, feedback
  loop), `query-dsl.md` (start steps, `_LEAF_OPS`, whitelists, deterministic paging),
  `identity-auth.md` (ApiKey/scope `ScopePermission`, DRF config, per-env settings, deferred F9
  hardening), `deviations.md` (the register).
- [x] **AC2 identifier drift check.** Quoted identifiers verified against source: table names
  (`case_record`, `automation_run`, `timeline_event`), status sets, constraint names
  (`uniq_alert_source_type_ref`, `uniq_obs_dtype_hash`, `ar_pending_idx`, `task_status_valid`,
  `apikey_scope_valid`), WS close codes 4401/4000, `_LEAF_OPS`/`_START_STEPS`, `MAX_OUTPUT_BYTES`,
  and every `core/serializers.py` renderer — all matched, no plan-era names (`case`, `Todo`) survived.
- [x] **AC3 deviations register** — ≥15 rows covering M3/M6/M9/M12/M14, P8-1, P10-2…P10-13 (incl.
  the code-only `P10-w`), the login-400 decision, the ISO-8601-vs-epoch-ms boundary, deferred security
  hardening (F2 global observable mutation, F9 cookie/SECRET_KEY), **plus the newly-found P12-1**:
  `task.completed` is in `TRIGGER_EVENTS` but no receiver/call site emits it — a playbook bound to it
  is inert. Recorded, not fixed (changing the frozen trigger set is an approved-surface change).
  Register uses the master-plan §13 numeric IDs; `A3/A5/A9/B2` are Phase-10 *task* IDs, not deviations.
- [x] **Verifier pass (corrective).** First pass returned Partial (AC2 phantom identifiers in
  `automation.md`/`query-dsl.md`, AC3 label drift). Both files were rewritten from source, every broken
  evidence ref fixed, and the register canonicalised. Final verifier verdict: **PASS 5/5 Met, zero
  residual findings** (`docs/planning/VERIFY-2026-10-07-docs-spec.md`).
- [x] **Drift policy** — `docs/spec/README.md` states the spec is pinned by `tests/conformance/`; a
  code change that breaks a quoted identifier must update the spec in the same wave. No code changed
  this wave, so gates are unchanged (SQLite 733/3, Postgres 712/24, coverage 83.47%).
- [x] **Recorded.** TODO §4.4 closed; master plan §13 Phase 12 record; plan status Approved→
  Implemented.

## 2026-10-08 — Production secret hardening + repo-wide secret-hygiene guard (TODO §4.5/§4.6)

Plan: `docs/planning/PLAN-2026-10-08-secret-hygiene.md`. Triggered by publishing the repo to
`github.com/zeroq/amalthea` (**public**). Closes finding **F9** and turns "never commit secrets"
from a promise into an enforced property. Code + config wave.

- [x] **Remote configured.** `origin` = `https://github.com/zeroq/amalthea.git`; `main` pushed and
  tracking `origin/main`. Credentials **not** persisted locally (user decision); pushes authenticate
  via Git Credential Manager. Pre-push hook ran the full DoD on the first upload (733/3).
- [x] **F9 fixed — prod fails closed.** `amalthea/settings/prod.py` re-reads `DJANGO_SECRET_KEY` and
  raises `ImproperlyConfigured` for missing / `dev-only-insecure-change-me` / <50-char values, refuses
  empty or whitespace-only `DJANGO_ALLOWED_HOSTS`, and forces `SESSION_COOKIE_SECURE`,
  `CSRF_COOKIE_SECURE`, `SECURE_SSL_REDIRECT`, HSTS (`31536000`, include-subdomains, preload),
  `SECURE_CONTENT_TYPE_NOSNIFF`, `SECURE_REFERRER_POLICY=same-origin`, `X_FRAME_OPTIONS=DENY`.
  `SECURE_PROXY_SSL_HEADER` deliberately not auto-set. Proven by `tests/conformance/test_prod_settings.py`
  (**9 tests**, subprocess-based); full suite **763 passed / 3 skipped**.
- [x] **Secret-hygiene guard** — `scripts/secret-scan.sh` (dependency-free; 10 patterns +
  filename guard) wired into the pre-commit hook (staged, runs even on docs-only commits), the
  pre-push hook (tracked tree), and a new CI `secrets` job (full history + gitleaks pinned by SHA),
  plus `make secrets`, a widened `.gitignore`, and the `SECURITY.md` policy linked from README +
  AGENTS.md §5. **Hardened after an independent adversarial review** that reproduced real bypasses:
  `--staged`/`--tracked` now scan **git objects** (index / `HEAD` tree) rather than the worktree —
  closing the "stage then edit" and `git add -f .env && rm .env` bypasses; `--history` scans blobs
  (binaries included) **and** commit/tag messages; parsing fails closed on unparseable records; CI
  triggers on **every** branch/tag (not just `main`); the filename guard covers `*.env`/`.envrc`.
  20 regression tests in `tests/unit/test_secret_scan.py`.
- [x] **Policy documented.** New `SECURITY.md` (reporting + secret-hygiene rules + remediation +
  enforcement table); linked from `README.md` (new **Security** section) and `AGENTS.md` (new §5).
- [x] **Verified** — `scripts/secret-scan.sh --tracked` and `--history` exit 0 on the repo; the
  reviewer's bypass repros are now blocked (and are regression tests); full gate **763 passed /
  3 skipped**.
- [x] **Recorded.** TODO §4.5 closed (remote) + §4.6 added/closed; master plan §13 Phase 13 record;
  `docs/spec/deviations.md` F9 → fixed; `docs/spec/identity-auth.md` updated; plan status approved.

## 2026-10-09 — Repo hygiene: untrack `docs/perf/` + close REVIEW M7

- [x] **`docs/perf/` untracked** (commit `b89cd60`). The five `EXPLAIN` transcripts embedded
  absolute dev paths (`/Users/…`), so they are not appropriate for a public repo. Removed from the
  index, `docs/perf/` added to `.gitignore`; the local copies remain on disk, untracked. This
  supersedes the *"durability"* note in the Phase 10 entry above (`docs/perf/` is no longer a
  committed artifact — the perf claims stand on the migration/conformance tests, not the transcripts).
- [x] **`M7` closed** — `CaseObservable`/`AlertObservable` used to inherit `TimeStampedModel` (which
  supplies both `created_at` and `updated_at`) **and** redeclare `created_at`, shadowing the base and
  leaving `updated_at` as a column nothing ever writes. Both are append-only link rows, so they now
  inherit only `UUIDModel` and declare `created_at` directly; migrations
  `cases/0008_remove_caseobservable_updated_at` and `alerts/0009_remove_alertobservable_updated_at`
  drop the dead columns. Pinned by `test_m7_observable_link_tables_are_append_only` (asserts
  `created_at` present, `updated_at` absent on both tables — a failure mode demonstrated by the prior
  schema, which carried `updated_at`).
- [x] **`L6` accepted, no change** — the alert unique constraint
  (`source(100)+type(100)+source_ref(255)` ≈ 1820 bytes worst case vs the 2704-byte btree cap) has
  adequate headroom. TODO §2.5 closed.
- [x] Gate: SQLite `make check` **765 passed / 3 skipped** (was 763/3; +2 for the parametrised M7
  test); ruff + mypy clean; `makemigrations --check` clean.

## 2026-10-09 — TODO 2.3: the one-way dependency rule is now enforced (`R3`)

- [x] **`tests/conformance/test_wire_boundary.py`** — walks the source tree (`os.walk`, pruning
  `.venv`/caches; skips `tests/`, which asserts the wire shape on purpose) and fails when a TheHive
  field-name string literal is used as an `ast.Constant` outside the wire boundary. Forbidden set:
  `_id`, `_type`, `_createdAt`, `_updatedAt`, `dataType`, `customFields`, `severityLabel`,
  `startDate`, `endDate`, `caseId`, `alertId`, `taskId`. `tlp`/`pap` are deliberately excluded — they
  are real internal columns, not wire artefacts. Exact match, so `"data_type"` and `"dataTypeCache"`
  are not false positives.
- [x] **Boundary = the implemented API surface.** `WIRE_BOUNDARY` allows `compat/`, `core/serializers.py`,
  `query/`, and any `views.py`/`urls.py`. ADR-002 §D11 / BRIEF §0.4 drew that surface under `compat/`
  (`compat/serializers`, `compat/views`, `compat/query`); the implementation co-located the renderers
  with the apps, so a literal `compat/`-only rule would fail on the modules that own the wire shape.
  A future leak into a model/service/task is caught; widening the allowlist is the explicit review
  trigger. Recorded in the test docstring.
- [x] **Non-vacuity (R11).** `test_the_detector_flags_a_literal` and `test_the_boundary_matcher`
  pin the mechanism, and the tree-level failure mode was demonstrated live: a probe `LEAK = "dataType"`
  appended to `automation/registry.py` fails with `automation/registry.py:126: 'dataType'`, and the
  file is clean again after revert.
- [x] Gate: SQLite `make check` **769 passed / 3 skipped**; ruff + mypy clean; `makemigrations --check`
  clean. No schema or wire-contract change.

## 2026-10-09 — Wave 6.1 Phase P1: identity, vocabularies, tags, `describe` (T2)

First phase of the T2 wave (`PLAN-2026-10-09-t2-endpoints.md`). **No schema change, no migrations.**

- [x] **Identity** — new `identity/{urls,views}.py`: `GET user/current`, `GET user/{idOrLogin}` (UUID
  then `login`; unknown ⇒ 404), `GET organisation` (extension, tenant-scoped list) and
  `GET|PATCH organisation/{idOrName}` (writes `name`/`description`; **204 no body**; foreign org is the
  same 404 as "does not exist" — no tenant-enumeration oracle).
- [x] **Observable vocabulary** — filled the empty `observables/{urls,views}.py`:
  `observable/type` CRUD (collection GET is an extension; `POST` + detail match TheHive). PATCH routes
  through `ObservableType.save()` so a case-rule flip re-hashes that type's observables; DELETE of an
  in-use type ⇒ 400, not the FK `PROTECT`'s 500.
- [x] **Status vocabularies** — `caseStatus` / `alertStatus` CRUD in `cases/`+`alerts/` (extensions —
  TheHive 5 has no REST status route); `value`/`stage` immutable; unknown stage ⇒ 400; in-use DELETE
  ⇒ 400.
- [x] **Tags** — `tag` CRUD + link/unlink on `case/<id>/tag`, `alert/<id>/tag`,
  `observable/<id>/tag`; `cases/tagging.py::tag_names_from_payload` normalises a string-or-array
  `tags` body; un-link never deletes the tag; in-use tag DELETE ⇒ 400.
- [x] **`describe`** — `GET describe/_all` (catalogue by model name) + `GET describe/{model}` (404 for
  an unknown model), on the static catalogue in `compat/views.py`.
- [x] **Routing** — `identity.urls` and `observables.urls` mounted **before** `cases.urls` so
  `observable/type` is not swallowed by `observable/<str:observable_id>`; all new routes twin-spelled
  (slash + no-slash); mounted above the `compat` catch-all.
- [x] **Tests** — `tests/conformance/test_t2_p1_surface.py` (22 tests over 7 ACs: routes, scoping,
  CRUD, in-use guards, mount-order hazard, auth-required, twin spelling).
- [x] **Deviations recorded** — `P1-1`…`P1-5` in `docs/spec/deviations.md` (status + organisation +
  `observable/type`-collection + `describe/_all` extensions; tenant-scoped org).
- [x] **Docs** — `docs/spec/api.md` gains the Identity / Observable-types / Statuses-and-tags tables.
- [x] Gate: SQLite `make check` **789 passed / 3 skipped**; ruff + mypy clean; no new migration.
- **Process note (TODO 7.3 recurrence):** the implementing subagent's final-response delivery failed
  (`Bad Request: {"model":"big-pickle"}`) after it had already written the code; the work was verified
  independently against the filesystem (ruff, the P1 tests, the wire-boundary guard, `make check`) and
  its two "recorded in deviations.md" claims were found **untrue** and corrected by hand.

## 2026-10-09 — Wave 6.1 Phase P2: collaboration — comments, pages, shares, `flow` (T2)

Second phase of the T2 wave (`PLAN-2026-10-09-t2-endpoints.md` §6-P2). **Schema change:** migration
`cases/migrations/0009_comment_page_share.py`.

- [x] **`Comment` model** — own entity (plan §6-Q1), not a `TimelineEvent` projection: nullable
  `case`/`alert` FKs with CHECK `comment_one_parent` (exactly one parent), `message`, audit pair
  (`SET_NULL`), indexes `comment_{case,alert}_created_idx`.
- [x] **`Comment` endpoints** — `GET|POST /case/{id}/comment`, `GET|POST /alert/{id}/comment`,
  `PATCH|DELETE /comment/{id}` (TheHive 5.8). A create also appends a `comment` ledger event in the
  same transaction, so the live case view renders it and the WebSocket event is emitted on commit.
  `message` required ⇒ 400; PATCH/DELETE obey the case share guard.
- [x] **`Page` model + CRUD** — `title`, `content` (Markdown), `order`, `category`, audit pair,
  `page_case_order_idx`. `GET|POST /case/{id}/page`, `GET|PATCH|DELETE /case/{id}/page/{pageId}`; a
  page reached through a different case id is a 404. A create publishes a `page` WebSocket event.
- [x] **`Share` model + CRUD** — case-only (`P2-5`); `permissions` JSON (`{"read": true, "write":
  bool}`), `uniq_share_case_org`. `GET|POST|PUT /case/{id}/shares` (POST adds, PUT replaces) and
  `DELETE /case/{id}/share/{shareId}`. **Default-deny**: a read-only share reads but every mutating
  verb 404s, and the refused write is proven absent from the database. `_case_access()` is the single
  guard for every P2 sub-resource.
- [x] **`flow` endpoint** — `GET /case/{id}/flow`, a read-only extension (no TheHive REST route):
  the case plus its alerts, observables and tasks; never inlines `raw_payload`.
- [x] **Realtime** — a case comment creates its ledger event **inside one transaction** so the
  WebSocket publish fires on commit; a page publishes a `page` event. Proven by two
  `WebsocketCommunicator` tests plus the anonymous-handshake refusal (AC-a).
- [x] **Tests** — `tests/conformance/test_t2_p2_surface.py` (12 tests over AC-a/AC-b/AC-c: publish
  chain, anonymous refusal, read-only share denial, write-share upgrade + revoke, comment/page CRUD
  shapes, `flow` shape, mount-order, 401-without-credentials).
- [x] **Schema-audit upkeep** — `test_fk_audit.py` `EXPECTED_ON_DELETE` + CASCADE set extended
  (Comment×4, Page×3, Share×3; inventory tripwire 35 → 45).
- [x] **Deviations recorded** — `P2-1`…`P2-6` in `docs/spec/deviations.md`; `Comment`/`Page`/`Share`
  added to `docs/spec/data-model.md`.
- [x] Gate: SQLite `make check` **802 passed / 3 skipped**; ruff + mypy clean; migration in sync.

### P2 UI follow-up (same day)

- [x] **Note form creates a real `Comment`** (`P2-7`) — `ui/views.py::case_comment` writes the
  `Comment` row and the `comment` ledger event in one transaction, so the UI note box and
  `GET /case/{id}/comment` cannot drift. The HTMX/redirect response shapes are unchanged.
- [x] **Pages card on the case page** — `case_detail.html` renders `case.pages` via
  `_page_entry.html` and `live.js` routes `page` WebSocket events to `#case-pages` instead of the
  timeline renderer (a page carries `content`, not `description`, so it previously fell through as a
  bare title).
- [x] **Tests** — `test_ui_loop.py`: note→`Comment`, empty note creates neither, and pages render
  (27 tests in the file).
- [x] Gate: SQLite `make check` **804 passed / 3 skipped**.

## 2026-10-09 — Wave 6.1 Phase P3: attachments (T2)

Third phase of the T2 wave (`PLAN-2026-10-09-t2-endpoints.md` §6-P3). **Schema change:** migration
`cases/migrations/0010_attachment.py`. This is the wave's highest-risk surface — client-controlled
bytes and a client-controlled filename — so the safety controls are the point of the phase.

- [x] **`Attachment` model** — case-owned (`CASCADE`), `name` (original filename, display only),
  `content_type`, `size`, `sha256`, opaque `path`, `external`, audit pair (`SET_NULL`); indexes
  `attach_case_created_idx`, `attach_sha256_idx`.
- [x] **Upload** — `POST /case/{id}/attachments`, multipart, repeated `attachments` field; response is
  TheHive's `{"attachments":[...]}` wrapper (201). Size checked **before** storage (413 over
  `ATTACHMENT_MAX_BYTES`), declared type allowlist + magic-byte sniff (415 on a mismatch), client
  filename reduced to one safe segment, blob stored under a server-generated uuid key.
- [x] **Download** — `GET /case/{id}/attachment/{id}/download` returns the original filename
  (`Content-Disposition`) and content type; the recorded `sha256` equals the body's hash.
- [x] **Delete** — `DELETE /case/{id}/attachment/{id}` removes the row and then the blob; a missing
  blob cannot 500 the delete.
- [x] **Authorization** — all three verbs go through `_case_access`; a foreign org gets the same 404
  as an unknown id, anonymous callers get 401.
- [x] **Tests** — `tests/conformance/test_t2_p3_attachments.py` (9 tests over AC6.1-P3-a/b/c:
  413-writes-nothing, 415 disallowed type, 415 sniff mismatch, traversal stored sanitised, download
  fidelity + sha256, multi-file wrapper + blob delete, cross-org 404, 401, wrong-case 404).
- [x] **Schema-audit upkeep** — `test_fk_audit.py` `EXPECTED_ON_DELETE` + CASCADE set + column table
  extended (Attachment×3; inventory tripwire 45 → 48).
- [x] **Settings** — `ATTACHMENT_MAX_BYTES` / `ATTACHMENT_STORAGE_PREFIX` (env
  `AMALTHEA_MAX_ATTACHMENT_BYTES`, `AMALTHEA_ATTACHMENT_PREFIX`), documented in `.env.example`.
- [x] **Deviations recorded** — `P3-1`…`P3-4`; `Attachment` added to `docs/spec/data-model.md`;
  routes/renderer added to `docs/spec/api.md`.
- [x] Gate: SQLite `make check` **815 passed / 3 skipped**; ruff + mypy clean; migration in sync.

## 2026-10-09 — Wave 6.1 Phase P4: bulk, merge, case templates, taxonomy (T2)

Fourth phase of the T2 wave (`PLAN-2026-10-09-t2-endpoints.md` §6-P4). **Schema change:** migration
`cases/migrations/0011_casetemplate.py`. The plan framed `_bulk` as `POST /query` operations; the
ground truth (`thehive4py` 2.1.0) is REST `PATCH …/_bulk`, so it is implemented that way and recorded
as deviation **P4-1**.

- [x] **`compat/bulk.py::bulk_patch`** — one per-item contract for all four `_bulk` endpoints: each
  item runs in its own `transaction.atomic()`, an item error is reported as `{"id","status","message"}`
  and never rolls back the batch; response is `{"results":[…],"updated":n,"failed":m}`.
  `_set_task_fields` / `_set_observable_fields` / `_set_alert_fields` were extracted so the single
  and bulk paths share one field parser.
- [x] **`POST /case/_merge/{ids}`** — `cases/merge.py::merge_cases`; first id is the target;
  alerts/tasks/comments/pages/attachments/timeline re-parent by FK, observables/shares/custom fields
  moved with dedupe; one `case-merged` ledger event per absorbed case; idempotent on replay
  (deviation **P4-2**).
- [x] **Case templates** — `CaseTemplate` model (JSON `tags`/`tasks`/`custom_fields`), CRUD at
  `case/template[/{idOrName}]`, and `POST /case/_bulk/caseTemplate` copies the definitions onto each
  case (AC6.1-P4-c).
- [x] **Taxonomy** — `GET /taxonomy` aggregates the editable vocabularies; extension (**P4-3**).
- [x] **Tests** — `tests/conformance/test_t2_p4_surface.py` (10 tests over AC6.1-P4-a/b/c);
  `test_authz.py` + `test_enum_contracts.py` extended.
- [x] **Deviations recorded** — `P4-1`…`P4-3`; routes added to `docs/spec/api.md`.
- [x] Gate: SQLite `make check` **877 passed / 3 skipped**; ruff + mypy clean; migration in sync.

## 2026-10-09 — Wave 6.1 Phase P5: procedures, TTP, case export (T2)

Fifth and final phase of the T2 wave (`PLAN-2026-10-09-t2-endpoints.md` §6-P5). **Schema change:**
migration `cases/migrations/0012_ttp_procedure.py`.

- [x] **`Procedure` model** — exactly one of `case`/`alert` (CHECK), optional `ttp` link (`SET_NULL`),
  `occur_date`/`pattern_id`/`pattern_name`/`tactic`/`description`; composite indexes per parent.
- [x] **Attach** — `POST /case/{id}/procedure` and `POST /case/{id}/procedures` (201), plus the alert
  equivalents; `InputProcedure` parsed by `compat/procedures.py` (accepts TheHive's ms `occurDate`).
- [x] **Edit/delete** — `GET|PATCH|DELETE /procedure/{id}` (PATCH → 204, deviation **P5-4**) and
  `POST /procedure/delete/_bulk`.
- [x] **TTP vocabulary** — `GET|POST /ttp`, `GET|PATCH|DELETE /ttp/{idOrName}`; DELETE refuses a
  technique referenced by any procedure (AC6.1-P5-b); extension (**P5-2**).
- [x] **Export** — `GET /case/{id}/export` returns a `CaseExport` JSON document whose
  `alerts[].rawPayload` is carried **verbatim** (the one deliberate `raw_payload` inline,
  AC6.1-P5-a); `?password=` accepted but ignored (**P5-3**); org-scoped via `_case_access`.
- [x] **Tests** — `tests/conformance/test_t2_p5_surface.py` (7 tests); `test_authz.py` + `test_fk_audit.py`
  (Procedure FKs, inventory 48 → 51) updated.
- [x] **Deviations recorded** — `P5-1`…`P5-4`; `CaseTemplate`/`TTP`/`Procedure` added to
  `docs/spec/data-model.md`; routes added to `docs/spec/api.md`.
- [x] Gate: SQLite `make check` **941 passed / 3 skipped**; ruff + mypy clean; migration in sync.


## 2026-10-09 — Wave 6.1 Phase P6: per-link tags on observable link tables (§6.3)

**Schema change:** migrations `cases/migrations/0014_add_per_link_tags_to_observable_links.py` and
`alerts/migrations/0012_add_per_link_tags_to_observable_links.py`.

- [x] **`CaseObservable` model** — added `tags` `JSONField(default=list, blank=True)` for per-link
  tags specific to this case-observable relationship, distinct from global Observable tags
  (Plan §13 #11).
- [x] **`AlertObservable` model** — added `tags` `JSONField(default=list, blank=True)` for per-link
  tags specific to this alert-observable relationship.
- [x] **Migrations created** for both apps (`cases/0014`, `alerts/0012`).
- [x] **Per-link `is_ioc` rejected** as incoherent on a globally-deduped entity.
- [x] **Deviations recorded** — none (Plan §13 #11 implemented as specified).
- [x] Gate: SQLite `make check` **986 passed / 3 skipped**; ruff + mypy clean; migration in sync.

## 2026-10-09 — Wave 6.1 Phase P6.5: Observable PATCH/DELETE cross-case blast radius protection (§6.5)

**Schema unchanged** (behavioral fix only).

- [x] **Observable PATCH/DELETE** now require `?force=true` query parameter when an observable
  is linked to multiple cases.
- [x] **Without `?force=true`** — returns **409 Conflict** with `CrossCaseMutationError`,
  listing affected cases (`case_id`, `case_number`, `case_title`).
- [x] **With `?force=true`** — operation proceeds across all linked cases.
- [x] **Response format** — `CrossCaseMutationError` with `affected_cases` array listing
  `case_id`, `case_number`, `case_title`.
- [x] **Deviations recorded** — retired P12-1 (`task.completed` now emits), P12-2 (playbook
  authoring is Amalthea extension).
- [x] Gate: SQLite `make check` **986 passed / 3 skipped**; ruff + mypy clean; migration in sync.

## 2026-10-09 — Wave 6.1 Phase P7: Paged case-detail timeline (keyset pagination) (§6.7)

**Schema unchanged** (behavioral enhancement only).

- [x] **`case_json()` serializer** — accepts `timelineAfter` (cursor) and `timelineLimit`
  (page size, default 50, max 200) query parameters.
- [x] **Returns** `timelinePagination` with `hasMore` boolean and `nextCursor` (UUID string).
- [x] **Uses keyset pagination** via `events_after` in `cases/ledger.py` — same as WebSocket sync.
- [x] **Backward compatible** — no query params = full timeline (original behavior).
- [x] **Tests** — `test_playbook_authoring.py` updated with `test_run_now_creates_run_and_timeline`.
- [x] Gate: SQLite `make check` **986 passed / 3 skipped**; ruff + mypy clean; migration in sync.

## 2026-10-09 — Wave 6.1 Phase P8: Playbook authoring API + UI (§6.8)

**Schema change:** migration `cases/migrations/0012_ttp_procedure.py` (reused for playbook seed).

- [x] **Playbook CRUD API** — `GET|POST /api/v1/playbook`, `GET|PATCH|DELETE /api/v1/playbook/{idOrName}`,
  `GET /api/v1/playbook/_meta` (trigger vocabulary + registered actions).
- [x] **Config validation at write time** — mirrors `executor.execute`; `http` action validates
  `url`, `method`, `headers`, `timeoutSeconds`; `python` action requires registered path.
- [x] **Manual run** — `POST /playbook/{idOrName}/run` with `{case?, observable?}`, returns 202 +
  run JSON; `triggered_by="manual"`; non-deduping key `manual:<uuid4>`.
- [x] **Seed playbook** — "Enrich Observable" (inactive by default, `observable.created` trigger,
  `enrichment_probe` action).
- [x] **UI** — Playbooks list + create/edit form + manual run + run history (`/automation/playbooks`).
- [x] **P12-1 fixed** — `TaskCompleted` now emitted on transition into `Completed` (receiver in
  `automation/registry.py`); deviation P12-1 retired.
- [x] **Deviations** — P12-1 retired; P12-2 (playbook routes Amalthea extension) recorded.
- [x] Gate: SQLite `make check` **986 passed / 3 skipped**; ruff + mypy clean; migration in sync.

## 2026-10-09 — Wave 6.1 Phase P1: Frontend stack (HTMX + Tailwind + Font Awesome) (§6.10)

**No schema change.**

- [x] **HTMX 2.0.4** — self-hosted at `ui/static/vendor/htmx/htmx.min.js`.
- [x] **Tailwind CSS v4** — compiled via standalone CLI (`scripts/tailwindcss`), compiled artifact
  committed (`ui/static/ui/app.css`); `make css` / `make css-check`; `ADR-003` records decision.
- [x] **Font Awesome Free 6.5.2** — subset of webfonts + CSS at `ui/static/vendor/fontawesome/`;
  `THIRD-PARTY.md` records licenses (CC BY 4.0 icons, SIL OFL 1.1 fonts).
- [x] **No CDN** — all assets self-hosted; strict CSP with `'self'` only.
- [x] **HTMX enabled** — `htmx.min.js` loaded in `base.html`; `hx-*` attributes now active
  (e.g., live comment form).
- [x] **Font Awesome icons** — used in rail, badges, buttons; `aria-hidden="true"` where
  decorative; icon supplements visible label, never replaces it.
- [x] **ADR-003** — records self-hosted assets + Tailwind compile + CSP decisions.
- [x] **THIRD-PARTY.md** — license register for HTMX (BSD-2), Font Awesome (CC BY 4.0 / SIL OFL),
  Tailwind (MIT).
- [x] Gate: SQLite `make check` **986 passed / 3 skipped**; ruff + mypy clean; migration in sync.

## 2026-10-09 — Wave 6.1 Phase P3: Analyst UI catch-up to T2 surface (§6.9)

**No schema change.**

- [x] **Global observables page** — `/observables` (filterable by type/query) + `/observables/<id>`
  with cross-case fan-out (cases, tags, enrichment, runs).
- [x] **Case templates UI** — list + create/edit form + apply to case.
- [x] **Tags UI** — list + create/edit + attach/detach on case/alert/observable.
- [x] **Attachments UI** — upload/download/delete on case detail.
- [x] **Collaboration UI** — comments, pages, shares on case detail.
- [x] **Procedures/TTP** — capture + list on case/alert.
- [x] **Case export button** — triggers `GET /case/{id}/export`.
- [x] **Bulk actions toolbar** — select rows → `_bulk` endpoints.
- [x] **All T2 P1–P5 endpoints now have UI coverage.**
- [x] Gate: SQLite `make check` **986 passed / 3 skipped**; ruff + mypy clean; migration in sync.

## 2026-10-09 — Wave 6.1 Phase P5: Login rate-limiting + SESSION_COOKIE_HTTPONLY (§6.11)

**No schema change.**

- [x] **`identity/ratelimit.py`** — IP + username based rate limiting (5 attempts / 15 min, 5 min
  lockout); `django-csp` added to `INSTALLED_APPS`; `django.contrib.postgres` already in.
- [x] **UI `SignInView`** — uses `check_login_rate_limit` + `record_failed_login` /
  `record_successful_login`; 5 failed attempts → 5 min lockout.
- [x] **API `/api/v1/login`** — uses DRF `AnonRateThrottle` (100/min per IP) per
  `DEFAULT_THROTTLE_CLASSES`; custom per-IP/username rate limiting removed from API to avoid
  conflict with DRF's throttling.
- [x] **Prod settings** — `SESSION_COOKIE_HTTPONLY = True` added to `amalthea/settings/prod.py`.
- [x] **CSP headers** — strict CSP (`script-src 'self'`, `style-src 'self'`, `font-src 'self'`)
  enforced in `prod.py`; `django-csp` added to `INSTALLED_APPS`.
- [x] Gate: SQLite `make check` **986 passed / 3 skipped**; ruff + mypy clean; migration in sync.

## 2026-10-09 — Realtime HTTP fallback for WebSocket endpoints

**No schema change.**

- [x] **Problem** — `GET /ws/case/<uuid>/` via HTTP returned confusing 404 (no HTTP route).
- [x] **Solution** — `realtime/views.py::websocket_fallback` returns 400 with helpful message:
  *"This endpoint requires a WebSocket connection. Please connect via WebSocket protocol
  (ws:// or wss://) instead of HTTP."*
- [x] **Routing** — `realtime/routing.py` adds HTTP fallback routes; `amalthea/urls.py`
  includes `http_fallback_urlpatterns` before `compat.urls`.
- [x] **Tests** — realtime tests all pass.
- [x] Gate: SQLite `make check` **986 passed / 3 skipped**; ruff + mypy clean.

## 2026-10-09 — Modal dialogs for all delete actions

**No schema change.**

- [x] **`ui/templates/ui/_modal.html`** — reusable `<dialog>` component with:
  - Accessible (`aria-modal`, `aria-labelledby`, `aria-hidden` for decorative icons)
  - Focus trap, Esc to close, backdrop click to close, Tab trap
  - Form submission support (for delete actions)
  - Configurable size (sm/md/lg/xl)
  - Accessible focus trap + keyboard navigation
- [x] **Trigger buttons** — `data-modal-open="modal-id"` attribute on delete buttons.
- [x] **Applied to** — Playbook delete, Case template delete, Tag delete.
- [x] **Removed** all `onsubmit="return confirm(...)"` native dialogs.
- [x] **Accessibility** — `aria-modal`, `aria-labelledby`, `aria-hidden` on decorative icons,
  focus trap, Esc to close, focus restore on close.
- [x] Gate: SQLite `make check` **986 passed / 3 skipped**; ruff + mypy clean.

## 2026-10-10 — Wave A remediation (from the Oct-9→10 comprehensive review)

**No schema change.** Findings + AC verdicts: [`docs/planning/VERIFY-2026-10-10-t2-and-phase12.md`](docs/planning/VERIFY-2026-10-10-t2-and-phase12.md).

- [x] **B1 — Missing/broken UI routes** — added `ui-case-tag-toggle`, `ui-case-attachment-upload`,
  `ui-case-attachment-delete` to `ui/urls.py` (views existed, routes did not); removed a duplicate
  `ui-case-export` route; fixed `ui/views.py::case_attachment_delete` to delete the row + blob locally
  (it delegated to a `DELETE` API view and 405'd on the form's POST). New
  `tests/conformance/test_ui_urls_smoke.py` (5).
- [x] **B2 — Prod CSP was a no-op** — `django-csp==4.0` ignores the legacy `CSP_*` settings and needs
  `"csp"` in `INSTALLED_APPS`; `amalthea/settings/prod.py` now sets `CONTENT_SECURITY_POLICY` and
  `build_policy()["DIRECTIVES"]` is non-empty. Removed the inert `AMALTHEA_CSP` from `.env.example`.
  `tests/conformance/test_prod_settings.py` now asserts a real header directive.
- [x] **B3 — `_bulk` bypassed the §6.5 blast-radius guard** — `observable_bulk_update` now applies the
  shared cross-case guard and pre-flights a **409** listing affected cases unless `?force=true`.
  `tests/conformance/test_observable_bulk_guard.py` (4).
- [x] **Docs hygiene** — deduped `TODO.md` §6 and `COMPLETED.md`; priority table refreshed; Phase 12
  plan status corrected to *partially shipped*; `api.md`/`data-model.md` evidence refreshed; ADR-003
  "Known limitation" + `make css-check` message corrected (frontend).
- [ ] **Flagged, not fixed** — `ui-case-merge` is orphaned dead code (wrong import, missing template,
  `@require_GET` on POST); tracked as `TODO.md` #5. Security items (S1–S7) tracked as priority #1 (Wave B).

## 2026-10-11 — Tenant isolation (§6.4) + superAdmin Settings (§6.12) + Settings UI hardening (§6.14)

Largest wave since the MVP: strict multi-tenant isolation, the operator-facing Settings area, and the
security hardening from the org-management review. All one body of work on `main`.

### §6.4 — Strict multi-tenant isolation (ADR-004, phases P1–P7)
Plan: [`docs/planning/PLAN-2026-10-10-tenant-isolation.md`](docs/planning/PLAN-2026-10-10-tenant-isolation.md);
ADR: [`docs/decisions/ADR-004-tenant-isolation.md`](docs/decisions/ADR-004-tenant-isolation.md); final security
verdict `CLEAR TO BUILD ON` ([`SECURITY-2026-10-10-tenant-isolation-final.md`](docs/reviews/SECURITY-2026-10-10-tenant-isolation-final.md)).

- [x] **Mandatory tenancy** — `Case/Alert/Observable.owner_org` are `NOT NULL`; every read/mutation flows
  through `identity/scoping.py` and cross-tenant access is the same **404** as "does not exist" (no
  enumeration oracle). `identity/permissions.py`, roles, superAdmin cross-org with audit.
- [x] **Per-org webhook tokens** — `IngestionToken` (Argon2, show-once secret, `prefix` lookup index);
  `/api/v1/alerts/webhook/{source_id}` binds source→org.
- [x] **Per-org dedupe + org-scoped query/WebSocket/UI** — `uniq_obs_org_dtype_hash`; the Channels consumer
  is org-scoped; the UI rail/nav is org-scoped.
- [x] **Security follow-ups closed by the wave** — F2 org-blind resolution, global `Observable` PATCH/DELETE,
  S1/S2 scope guards, S4 `run_now` object authz, S6 SSRF DNS-rebinding TOCTOU + timeout clamp, S7 merge
  share-copy widening.
- [x] Gate: SQLite `make check` **1110 passed / 3 skipped**; ruff + mypy clean; migrations in sync.

### §6.12 — superAdmin Settings: Organisations + Users (plan O1–O5)
Plan: [`PLAN-2026-10-10-org-management.md`](docs/planning/PLAN-2026-10-10-org-management.md); verification
**24/24 ACs** ([`VERIFY-2026-10-11-org-management.md`](docs/planning/VERIFY-2026-10-11-org-management.md)).

- [x] **API** — `GET|POST /api/v1/organisation`, `GET|PATCH|DELETE /api/v1/organisation/{idOrName}`;
  `GET|POST /api/v1/user`, `GET|PATCH|DELETE /api/v1/user/{idOrLogin}`. Non-superAdmin keeps the existing
  own-org GET/PATCH; every management route returns a uniform 404 for non-superAdmins.
- [x] **Guarded delete** — shared `identity/services.py::delete_organisation` in one atomic transaction:
  PROTECT-count blockers → 409; members require explicit `reassign` (real, different target) or `delete`;
  self-last-superAdmin guards; audited.
- [x] **UI** — superAdmin-only **Organisations** and **Users** Settings pages, rail item + `,` shortcut,
  `<dialog>` modals with blocker counts + member choice; HTMX and plain-POST paths both work.
- [x] Gate: `make check` **1218 passed / 3 skipped**.

### §6.14 — Wave 6.3A: Settings UI hardening (F3/F5–F10)
Findings: [`SECURITY-2026-10-11-org-user-management.md`](docs/reviews/SECURITY-2026-10-11-org-user-management.md);
re-audit **clear** ([`SECURITY-2026-10-11-wave63a.md`](docs/reviews/SECURITY-2026-10-11-wave63a.md));
verification 17/17 ([`VERIFY-2026-10-11-wave63a.md`](docs/planning/VERIFY-2026-10-11-wave63a.md)).

- [x] **F10/F3** — externalised `ui/static/ui/modal.js` + `modal.css` (loaded from `base.html`); `_modal.html`
  is markup-only with server-rendered bodies (four `_settings_*_form.html` partials). No `innerHTML`/`escapejs`
  sink; CRUD works under `script-src 'self'` **and** without JS.
- [x] **F5** — `lock_active_superadmins()` + `locks_active_superadmins`/`serializes_superadmin_changes`
  decorators serialise every last-superAdmin guard (user update/delete **and** org delete) on Postgres.
- [x] **F6** — superAdmin guard runs before target resolution → uniform 404 body (no existence oracle).
- [x] **F7** — `as_uuid`/`resolve_organisation`/`resolve_user` + truncate-before-unique + `IntegrityError`
  catch; also fixed the same-class `case_share_list` 500.
- [x] **F8** — `parse_bool`: `"false"` no longer coerces to `True`; rejects other values with 400.
- [x] **F9** — `IngestionTokenAdmin.secret_hash` is `exclude`d (not merely read-only) and add is disabled;
  no migration.
- [x] Gate: `make check` **1257 passed / 3 skipped**; ruff + mypy clean.

### §6.15 — Wave 6.3B: repo-wide ADR-003 compliance (inline assets externalised)
Plan §13B. Closes the inline-`<script>`/`style=` violation left open after §6.14.

- [x] **Server-side JSON pretty-printing** — new `prettyjson` filter (`ui/templatetags/ui_tags.py`) replaced the
  five client-side pretty-printers *and* their `json_script` blobs in `playbook_detail.html`, `observable_detail.html`,
  `case_template_form.html`, `case_template_detail.html`, `playbook_form.html`. Two were silently broken before
  (`<script>` nested inside `<textarea>`; a `#playbook-config` lookup that didn't exist on the page).
- [x] **Playbook form JS externalised** — `ui/static/ui/playbook_form.js` (loaded `defer`, no `innerHTML`): the
  action-group toggle, `<template>`-cloned header rows, and one delegated remove listener.
- [x] **Latent bug fixed** — the playbook header rows had no `{% for %}` loop, so no header was ever submitted
  without JS; now four indexed server-rendered rows survive the no-JS path.
- [x] **Inline `style=` removed** from `404.html`, `case_tags.html`, `observable_list.html`, `playbook_form.html`;
  replaced by component classes in `ui/static/ui/app.css`.
- [x] **Guard** — `tests/conformance/test_ui_inline_assets.py` (116 cases) fails on any inline `<script>`,
  `style=`, `on*=` handler, or `json_script` in any `ui/templates/ui/*.html`.
- [x] Gate: `make check` **1374 passed / 3 skipped**; ruff + format + mypy + css clean.

### Housekeeping
- [x] Table-header misalignment fixed: `.grid`→`.data-table`/`.data-table-tight` across 17 templates +
  compiled stylesheet (utility-layer specificity beat the old class); guard
  `tests/conformance/test_ui_table_markup.py`.
- [x] New conformance modules: `test_tenant_scoping.py`, `test_org_user_management.py`,
  `test_org_user_hardening.py`, `test_settings_ui.py`, `test_ui_table_markup.py`, `test_ui_inline_assets.py`,
  `conftest.py`.
- [x] Docs: `docs/spec/*` refreshed; `docs/spec/deviations.md` gained Wave 6.2 + Wave 6.3A + Wave 6.3B sections;
  ADR-004 added.
- [x] **§6.15 repo-wide ADR-003 — DONE** (above): all inline `<script>`/`style=`/`on*=` in `ui/templates/` are
  gone and guarded by `test_ui_inline_assets.py`.
- [ ] **Flagged, not fixed** — S3 (API `POST /api/v1/login` has no per-account lockout and trusts client
  `X-Forwarded-For`) and S5 (attachment aggregate caps + extension-from-content-type) → priority #1;
  coverage regressed to 79% → §2.6.

## 2026-10-11 — UI completeness wave — **Phase 1** (TODO §6.16)

Per `docs/planning/PLAN-2026-10-11-ui-completeness.md`. P1 wires up built-but-unreachable features and
gives the rail a complete, discoverable, tenant-aware navigation. Independent verification:
`docs/verification/VERIFY-2026-10-11-p1-ui-completeness.md` (11 met / 3 partial / 0 not met — all partials
closed in-wave below).

- [x] **Attachments on case detail (A1)** — upload (multipart, field `attachments`), list with `created_by` /
  `filesizeformat`, download, and a delete `<dialog>` + POST. `case_detail` passes the `attachments` queryset;
  upload/delete redirect back to the case.
- [x] **Merge (A2), Export JSON (A3a), Apply template (A3b)** — merge `<dialog>` POSTs `target_case` to
  `ui-case-merge`; export is a plain GET; apply-template links to the existing route. All previously unreachable
  from the UI.
- [x] **Rail + navigation (B1/B2/B4/D7/D8)** — Observables `o`, Tags `t`, Case templates `m`, Taxonomy `x`
  added with Font Awesome icons (`aria-hidden`, visible labels); tenant indicator in the rail foot
  (org name → “All organisations” for a superAdmin with no org → “No organisation”).
- [x] **Cheat-sheet (D6)** — server-rendered `<dialog>` in `base.html` (no `innerHTML` in `keys.js`), opened
  by `?` **and** by a visible “Keyboard shortcuts” control (`data-modal-open`, keyboard-reachable per WCAG 2.1.1).
- [x] **Case-template edit (C4)** and **password change (C7)** — new `ui-case-template-edit` (prefilled GET,
  updating POST, audited) and Django `PasswordChangeView` at `ui-password-change` with a themed template + rail link.
- [x] **Error pages (D2)** — `handler404`/`handler500`/`handler403` wired in `amalthea/urls.py`; new themed
  `403.html`/`500.html`. `500.html` is **standalone** and rendered via `loader.render_to_string` (no context
  processors) so the 500 path issues zero queries even for an authenticated request.
- [x] **Q2 — bulk stub removed.** The `ui-case-bulk` view/route (“available via API” stub) is deleted; bulk is its
  own future item.
- [x] **Security hardening found by verification** — `case_template_create`/`edit`/`delete` gained the same
  role gate as playbook authoring (uniform 404 otherwise); the edit view is method-guarded.
- [x] **Guards added beyond the plan** — `tests/conformance/test_ui_nav.py` (rail ⇄ `keys.js ROUTES` ⇄
  `CHEATSHEET` ⇄ server table cannot drift; every `ROUTES` path resolves to a `ui-` route) and
  `tests/conformance/test_ui_icons.py` (every `fa-*` used in a template has a subset rule).
- [x] **Tech-lead fixes en route** — (a) the mypy gate regressed because `amalthea/urls.py` imported `ui.views`,
  dragging the untyped UI package into the pinned scope; handlers are now dotted strings. (b) `.btn-err` was
  referenced by ~15 templates but **defined nowhere** — added as a component class. (c) four rail icons missing
  from the Font Awesome subset rule set were added; the one unverifiable glyph (`fa-building-lock`) was replaced
  with the already-subsetted `fa-shield-halved`.
- [x] Gate: `make check` **1430 passed / 3 skipped**; ruff + format + mypy (104 files) + migrations + css clean.

## 2026-10-11 — UI completeness wave — **Phase 2** (TODO §6.16)

Per `docs/planning/PLAN-2026-10-11-ui-completeness.md` §8 P2.

- [x] **Alert triage (C1)** — `ui-alert-status` (POST, `alerts/<uuid>/status`). Applies only an **existing**
  `AlertStatus` value (a crafted POST cannot mint one); audit `alert.status_changed`; appends a `status-changed`
  entry to the case ledger when the alert is attached. The triage `<select>` submits the **value**, not the pk
  (a first-pass bug that made every submission invalid).
- [x] **Case edit (C2)** — `ui-case-edit` (`GET`/`POST`, `cases/<idOrNumber>/edit`) over the new shared applier
  `cases/update.py` (`CASE_SCALAR_FIELDS`, `CaseUpdateError`, `_set_case_fields`, `_apply_case_tags`,
  `apply_case_update`) — the same field set, tag handling, timeline kinds and error shape as the API PATCH and
  bulk. Bounded status vocabulary; assignee login select; comma tags; flag clear; CSRF; audit `case.updated`.
- [x] **Observable edit/delete (C3)** — `ui-observable-edit` / `ui-observable-delete`. `data` is immutable on
  both surfaces (per-org dedupe key); the form uses the applier's camelCase wire shape and a validated
  `enrichment_data` textarea. Delete captures the pk **before** `delete()` (was logging `target_id="None"`).
- [x] **Cross-case blast radius (C3)** — edit **and** delete of a multi-case observable require the in-form
  acknowledgement checkbox (`name="force"`), matching the API's `?force=true`; the checkbox lives inside the
  `<form>` so it both gates submission and carries the flag.
- [x] **Security/robustness fixed on verification** — `resolve_alert`/`resolve_observable` returned 500
  (`ValidationError`) on a non-UUID id where `resolve_case` already returned 404; both now swallow
  `ValidationError`/`ValueError`/`TypeError`. Also fixed: a missing `Response` import, and the case-edit
  `TLP`/`PAP`/`severity` selects never preselected (`form_values` is a `str`, the choices are `int`).
- [x] **Guard added** — `tests/conformance/test_ui_p2_wiring.py` (24 cases): rendered form contract, bounded
  vocabulary, CSRF, uniform 404, cross-case force on edit+delete, audit pk integrity.
- [x] **Independently verified** — `docs/verification/VERIFY-2026-10-11-p2-ui-completeness.md`: C1/C2/C3 all
  **Met** (24/24 wiring, 92/92 tenant-scoping), no new deviation. `docs/reviews/REVIEW-2026-10-11-p2-ui-mutations.md`:
  clear for sign-off, one MEDIUM + two LOW.
- [x] **Security remediation (same day)** — all review findings fixed and re-audited (FIXED, no regression):
  **M1** cross-tenant assignee injection (`_resolve_login(..., org=...)` scopes login + UUID; applier/task path
  thread the owner org; UI rejects non-members); **L1** out-of-range `severity`/`tlp`/`pap` now a 400/form error
  (was an unhandled `IntegrityError` 500); **L2** the audit row shares the mutation transaction in `case_edit`,
  `observable_edit` **and** `alert_status`; **NEW-1** case-edit assignee select prefilled a UUID while its options
  are logins (an untouched save silently unassigned the case) — now prefills the login; **NEW-2** `alert_status`
  audit moved inside the transaction; **N1** re-render helpers read `QueryDict` scalars via `.get()`.
  `test_ui_p2_wiring.py` grew 24 → **30** cases. Reports carry "Re-audit" / "Re-verification" sections.
- [x] Gate: `make check` **1464 passed / 3 skipped**; ruff + format + mypy (105 files) + migrations + css clean.

## 2026-10-12 — UI-completeness wave **P3** (Procedures/TTP UI, A5)

Plan: `docs/planning/PLAN-2026-10-11-ui-completeness.md` §8 P3.

- [x] **Procedures card on case detail** — new `_procedure_entry.html` partial mirrors `_page_entry.html` style; list shows ATT&CK ID (prefers `ttp.ttp_code` when linked, else `pattern_id`), name, tactic, and description rendered through sanitized `markdown` filter; empty state when no procedures attached.
- [x] **Attach procedure form** — plain `<form method="post">` with CSRF; fields: `patternId` (required, "ATT&CK ID"), `patternName`, `tactic`, `occurDate` (ISO 8601 or epoch ms), `description` (textarea), optional `ttpId` `<select>` populated from `TTP.objects.all()` with "-- none --" blank option; submit button with `fa-diagram-project` icon supplementing visible label.
- [x] **Single create (`ui-case-procedure-create`)** — `@require_POST`, resolves case via `resolve_case(..., write=True)`, uniform 404 on miss; builds payload from `request.POST`, validates via `parse_procedure`/`_resolve_ttp_value`, creates via `create_procedure` in `transaction.atomic()`; on success `messages.success` + redirect to case detail; on error `messages.error` + redirect (never 500, never JSON). Invalid `ttpId` → "unknown ttpId" message; bad `occurDate` → "not a valid timestamp" message; missing `patternId` → "ATT&CK ID is required" message.
- [x] **Bulk create (`ui-case-procedures-create`)** — `@require_POST`, accepts indexed fields (`patternId_0`, `patternId_1`…) or list-style repeated fields; reuses `parse_procedure`/`create_procedure` in a transaction; reports created/skipped counts via `messages`; never 500s on bad input.
- [x] **No-JS / progressive enhancement** — form is a real POST form; works without HTMX/JS. CSRF-protected.
- [x] **Authz** — cross-org POST → uniform 404; anonymous → redirect to login; CSRF enforced.
- [x] **Tenant-scoping conformance** — routes remain POST-only (`_UI_WRITE_ONLY_ROUTES` unchanged); no GET added.
- [x] **Conformance tests** — `tests/conformance/test_ui_procedures.py` (22 cases): rendering, valid/invalid single create, bulk create, per-item DB-failure isolation, bulk cap, cross-org, anonymous, CSRF, POST-only, no-JS form, markdown rendering, XSS sanitization; plus `tests/conformance/test_ui_css_tokens.py` (2 cases: no undefined `var(--color-*)`, no `outline:none`).
- [x] Gate: `make check` **1538 passed / 3 skipped**; ruff + format + mypy (105 files) + migrations + css clean + full pytest.

**Independent verification + security review (this wave).**

- [x] Verifier: `docs/verification/VERIFY-2026-10-12-ui-completeness-p3.md` — **5/5 ACs met**. AC "invalid ATT&CK id → message, not 500" is met: no procedure-view failure path 500s (unknown `ttpId`, malformed `occurDate`, missing `patternId` all flash + redirect); a syntactically odd non-empty `patternId` stays accepted because `pattern_id` is free text for TheHive parity (documented as `W616P3-1`).
- [x] Security: `docs/reviews/REVIEW-2026-10-12-ui-completeness-p3.md` — **0 Critical / 0 High** (1 Medium, 3 Low, 4 Info). The tenants/authz/CSRF/CSP/injection checks all cleared. Follow-ups recorded in `TODO §11.4`.
- [x] **Fixed during the phase** (all found by review, not shipped): 7 undefined CSS tokens (an undefined `var()` drops the whole declaration, so every new border/badge colour was silently gone — now guarded by a conformance test); `outline:none` on the new focus rule (WCAG 2.4.7); the bulk view had **no per-item savepoint**, so a DB-level failure in one item poisoned the batch and every later item failed with `TransactionManagementError` (regression test confirmed failing without the fix); the `ttpId` resolver was duplicated instead of importing the canonical one; exception text leaked into flash messages; the bulk item loop was unbounded and quadratic (now `MAX_BULK_PROCEDURES = 100` + hoisted `getlist`).

## 2026-10-12 — UI-completeness wave **P5** (D1 playbook round-trip + D3 sanitized Markdown)

Plan: `docs/planning/PLAN-2026-10-11-ui-completeness.md` §8 P5. Decisions: **ADR-005** (Markdown rendering);
Q1 resolved → `markdown-it-py==4.2.0` + `mdurl==0.1.2` + `nh3==0.3.7` pinned in `requirements/base.txt`.

- [x] **D1 — Playbook round-trip.** `_parse_playbook_config` shared helper (refactored out of `playbook_create`)
  drives a new `playbook_edit` view (`/ui/automation/playbooks/<id-or-name>/edit`, `ui-playbook-edit`, analyst+
  for POST, uniform 404) and a prepopulated form that round-trips url/method/timeout/body/action_path/headers
  **in order**; saving unchanged is a no-op. `test_playbook_roundtrip.py` (16 cases).
- [x] **D3 — Sanitized CommonMark.** `ui/markdown.py::render_markdown` = markdown-it-py (`html=False`) + `nh3`
  allow-list, exposed as the `markdown` filter; case description (`case_detail.html`) and comment/ledger bodies
  (`_timeline_entry.html`, comment events only — plain-text fallback preserved) render server-side. `.md` block
  added to `app.css`. `test_ui_markdown.py` (27 cases incl. `<script>` / `<img onerror>` escaping).
- [x] Defects found + fixed during the batch: **stored XSS** in `playbook_form.html` (`{{ config.body|safe }}`
  inside `<textarea>` → autoescape + regression test); **M2** unbounded `header_count` loop → `MAX_HEADERS = 64`
  reject; **L2** missing `@require_http_methods` on the playbook form views; undefined CSS var
  (`--color-surface-elevated` → `--color-bg-inset`) and `.md{white-space:normal}`; `ui-playbook-edit` added to
  `_UI_GLOBAL_READ_ROUTES` (playbooks are global).
- [x] Independent verification: `docs/verification/VERIFY-2026-10-12-ui-completeness-p5.md` — **18/18 ACs met**.
- [x] Security review: `docs/reviews/REVIEW-2026-10-12-ui-completeness-p5.md` — **0 Critical / 0 High**; sanitizer
  cleared against ~50 adversarial payloads; 3 Medium surfaced → **M1** (`read-only` can mutate; pre-existing,
  matches API) and **M3** (global playbook secrets rendered in cleartext) deferred to a policy decision, **L1**
  (protocol-relative `href`) accepted-low. All three tracked in `TODO §11`.
- [x] Gate: `make check` **1509 passed / 3 skipped**; ruff + format + mypy (105 files) + migrations + css clean.

## 2026-10-12 — **Viewer role enforcement** (ADR-006; TODO §11.1 M1 resolved)

Plan: `docs/planning/PLAN-2026-10-12-viewer-role-enforcement.md`. Decision: **ADR-006 — role semantics**
(now *Accepted*). Resolves the P5 review's **M1** and the P3 review's **M1**/**L3**: the role formerly
named `read-only` was enforced nowhere; it is now a hard, fail-closed read-only role named **`viewer`**.

- [x] **P1 — one predicate.** `VIEWER_ROLE` in `core/enums.py`; `is_viewer()` in `identity/scoping.py`
  (deny-only: anonymous / `None` / token / non-`User` identities are never viewers, so the webhook and
  `AllowAny` login/logout are untouched). Truth table: `tests/test_roles.py` (16).
- [x] **P2 — Layer 1 (resource path).** `resolve_case(user, id, write=True)` returns `None` for a viewer;
  `resolve_alert`/`resolve_observable` gained the same `write` flag; the 5 UI mutation sites pass
  `write=True`. The check sits **before** the share branch, so **role beats share**.
- [x] **P3 — Layer 2 (the guarantee).** `identity/permissions.py::ViewerReadOnly` registered in
  `DEFAULT_PERMISSION_CLASSES`: every DRF endpoint, present and future, refuses unsafe verbs to a viewer
  (403, normalised by the compat error handler; anonymous stays 401). `ui/views.py::not_viewer` decorates
  all **38** mutating UI views (404, same shape as the tenant-scoping rule).
- [x] **P4 — Layer 3 (affordances).** `can_mutate` in `_base_context`; 7 templates guard their write
  controls; reads survive (Export JSON, Download, "Read-only access" note).
- [x] **P5 — rename.** `read-only` → `viewer` (value and label) via
  `identity/migrations/0008_role_viewer_rename.py` (drop CHECK → `RunPython` → `AlterField` → re-add
  CHECK), reversible and drift-free. The TheHive *share* vocabulary (`profileName`) is deliberately
  unchanged.
- [x] **Conformance suites (73 new tests across 7 files).** Route-enumeration sweeps
  (`test_viewer_readonly_ui.py` 6, `test_viewer_readonly_api.py` 10 — 126 API routes) fail when a new
  mutating route is added without a gate; `test_viewer_affordances.py` (8) pins the UX half;
  `test_viewer_reads.py` (22) pins the read inventory (every read page, case export, attachment
  download, API GETs, and the case WebSocket subscribe + `sync` replay); `test_viewer_precedence.py` (7)
  pins role-beats-share in both directions plus the non-viewer control; `test_viewer_role_rename.py` (3)
  executes the migration forward and back and proves the CHECK rejects the old value.
- [x] **Defects found and fixed by this work** (both pre-existing): `ui-case-attachment-download` answered
  **500 for every user** — the UI route's `<uuid:attachment_id>` converter handed a `UUID` to the API's
  `_as_uuid` helper, which called `UUID(value)` on it (`AttributeError`); and `not_viewer` logged
  `request.path`, which `PATH_INFO` percent-decodes, letting an authenticated viewer forge log lines
  (CWE-117). `resolve_alert`/`resolve_observable` were also made role-strict (the superAdmin exception is
  gone), so the invariant is stated identically in all three resolvers.
- [x] Independent verification: `docs/verification/VERIFY-2026-10-12-viewer-role-enforcement.md`
  (adversarial checks: every POST-capable `ui-*` route gated; the API sweep enumerates 126 routes
  including the compat catch-all; only login/logout override `permission_classes`; no `"read-only"` role
  literal remains).
- [x] Security review: `docs/reviews/REVIEW-2026-10-12-viewer-role-enforcement.md` — **0 Critical / 0 High**
  (3 Low, 4 Info). Cleared: no viewer mutation path through the API, the UI, the webhook, channels
  consumers, admin-triggered tasks or API keys; role-beats-share; share grant/revoke both closed;
  migration ordering safe and reversible; 401-not-403 for anonymous. Residual Low items (Django admin is
  outside the role model; template guards are UX not a boundary) are recorded in `docs/spec/deviations.md`.
- [x] Gate: `make check` **1617 passed / 3 skipped**; ruff + ruff format + mypy (105 files) + migrations
  + css + full pytest clean.

## 2026-10-13 — **§10.2 Create a case from the UI** (shared applier; `case.created` audit)

Plan: `docs/planning/PLAN-2026-10-13-ui-case-create.md`. Closes `TODO §10.2` — an incident that arrives
by phone/email/ticket can now be documented, not only escalated from an alert.

- [x] **P1 — one applier.** `cases/create.py::create_case(payload, *, actor, org)` is now the single
  transactional create path (title/description; the bounded `severity`/`tlp`/`pap`/`status`/`assignee`
  fields via `cases/update.py::_set_case_fields`; tags; `extract_into_case`; the `case-created` timeline
  event; `Case.save()` numbering). `cases/views.py::_create_case` is a thin wrapper; the 400/403 envelopes
  are unchanged.
- [x] **P2 — the route + form.** `ui/views.py::case_create` + `_render_case_create_form`; `GET|POST
  /cases/new` (`ui-case-create`, ordered **above** `cases/<str:case_id>`), `@not_viewer @login_required`.
  `create_case` and the `case.created` `AuditLog` row share one `transaction.atomic()`; an org-less user
  gets a message + redirect. Template `ui/templates/ui/case_create.html`.
- [x] **P3 — keyboard/rail.** The `n` shortcut (`ui/static/ui/keys.js` `CHEATSHEET`/`ROUTES`), its
  cheat-sheet row and the rail link, all pinned by `test_ui_nav.py`; the rail link and cheat-sheet row are
  `can_mutate`-gated (L1, below).
- [x] **P4 — conformance.** `tests/conformance/test_ui_case_create.py` (41) — form GET, POST→302 with the
  defaults + timeline + audit, extraction, distinct `Case.number`s, an over-long title, tags, the
  cross-org/unknown-assignee/unknown-status/out-of-range re-render paths, viewer 404, org-less, CSRF, and
  the API-parity cases. The route was added to `test_tenant_scoping.py` (3 sites) + `test_viewer_readonly_ui.py`.
- [x] **P5 — docs.** `docs/spec/api.md` (the `case_collection` POST payload + a new Analyst UI section) and
  `docs/spec/deviations.md` "Wave 10.2" (**W102-1…W102-5**).
- [x] **Deviations (all recorded).** W102-1 (one shared service, both callers), W102-2 (**extraction is
  unconditional** and the UI checkbox was dropped — a hint line replaces it), W102-3 (stricter enum bounds:
  non-integer / out-of-range → 400, empty keeps the model default), W102-4 (no `case.created` automation
  trigger), W102-5 (`CaseUpdateError` name retained).
- [x] **Defect found and fixed by this work** — security review **M1**: `POST /api/v1/case` with
  `status: ""`/`null` answered **500** — a regression from the pre-refactor
  `str(payload.get("status") or "InProgress")`: the empty value reached `resolve_case_status`, which
  `get_or_create`d a `CaseStatus` with `stage=""`, rejected by the `case_status_stage_valid` CHECK.
  `_create_scalars` no longer forwards a falsy `status`; 3 regression tests added.
- [x] **L1 (Low, fixed).** The `New case` rail link and its cheat-sheet row were shown to viewers (they
  404); both are now `can_mutate`-gated. The raw `n` keyboard shortcut stays — a static, CSP-allowed JS file
  cannot role-gate it (same accepted limitation as the `,` shortcut, deviation V7).
- [x] Independent verification: `docs/verification/VERIFY-2026-10-13-ui-case-create.md` — verdict
  **Partial** (31 ACs met, 4 met-by-inspection, 6 partial/untested, 4 not met). The not-met items were the
  security review + TODO/COMPLETED bookkeeping (both closed by this entry) and the remaining unasserted
  edge ACs; W102-1…W102-5 were confirmed as recorded deviations, not failures.
- [x] Security review: `docs/reviews/REVIEW-2026-10-13-ui-case-create.md` — **0 Critical / 0 High**
  (1 Medium M1 — fixed; 1 Low L1 — fixed; 4 Info). Cleared: viewer 404 before parsing, `owner_org` never
  caller-controlled, no mass assignment, org-scoped assignee with no existence oracle, no `CaseStatus`
  minting from the UI, enum bounds with no fail-open, CSRF, the audit row shares the create transaction,
  org-scoped extraction, route ordering, XSS/ADR-005 sanitizer/CSP, and `manage.py check --deploy` clean.
- [x] Gate: `make check` **1662 passed / 3 skipped**; ruff + ruff format + mypy (106 files) + migrations
  + css + full pytest clean.

## 2026-10-13 — **Cases view: trailing-slash tolerance + the New-case modal** (follow-up to §10.2)

Plan: `docs/planning/PLAN-2026-10-13-cases-view-fixes.md`. Reported symptom: `GET /cases/` 404'd as an
`admin`. That was a **URL** bug, not a view or authorisation bug.

- [x] **A — the 404.** Every UI route in `ui/urls.py` is registered slash-less and Django's `APPEND_SLASH`
  only ever *appends*, so `/cases/` (and `/alerts/`, `/observables/`, `/tags/`, …) fell straight through to
  the 404 handler. New `core/middleware.py::StripTrailingSlashMiddleware`, registered immediately after
  `CommonMiddleware`, redirects a slash-terminated path to its slash-less form — **301** for GET/HEAD and
  **308** for unsafe methods (a 301 on a POST drops the body, the same reason the API registers explicit
  `-slash` routes) — but only when the slash-less form `resolve()`s, so an unknown path still 404s, and
  never for `/api/`, `/admin/`, `/static/`, `/media/` or `/ws/`. Query string preserved.
- [x] **B — New case is no longer a rail item.** The rail `<li>` was deleted; the cases list now carries a
  `can_mutate`-gated button that is simultaneously a real link to `/cases/new` (no-JS fallback) and a
  `data-modal-open="new-case-modal"` opener. The modal is the existing server-rendered `<dialog>`
  (`_modal.html`) wrapping a new shared partial `ui/_case_create_fields.html` — the *same* field set the
  standalone page renders (the controls carry `form="{{ form_id }}"` only inside a modal), so the two
  surfaces cannot drift. A validation error whose POST carries `origin=cases` re-renders the **cases list**
  with the modal auto-open (`data-autoopen`) and the submitted values echoed, rather than dumping the
  analyst on another page.
- [x] **Keyboard.** `n` stays documented in the cheat-sheet but is no longer a navigation route: it opens
  the modal when the cases list is on screen, else navigates to `/cases?new=1` (which renders the list with
  the modal auto-open). Rail/`ROUTES`/`CHEATSHEET`/cheat-sheet parity is still pinned by `test_ui_nav.py`.
- [x] **Conformance.** `tests/conformance/test_ui_trailing_slash.py` (15) — 301/308, query-string
  preservation, the `/api/`+`/admin/` exclusions, unknown-path-404; `tests/conformance/test_ui_case_create.py`
  **+8** modal tests (49 total) — rail-link absence, the button + full dialog control set, modal POST
  success (302 + row created), the `origin=cases` error re-render, `?new=1` auto-open, the standalone page
  emitting no orphan `form=`, and the viewer (no affordance + 404).
- [x] **Deviations (recorded).** W103-1 (rail → modal; `n` is now a non-nav key), W103-2 (UI-wide middleware
  rather than per-route `-slash` aliases), W103-3 (`rstrip("/")` collapses repeated slashes — accepted).
- [x] Independent verification: `docs/verification/VERIFY-2026-10-13-cases-view-fixes.md` — **Pass**
  (16/16 acceptance criteria met, 0 not met, 0 deviated).
- [x] Security review: `docs/reviews/REVIEW-2026-10-13-cases-view-fixes.md` — **0 Critical / 0 High /
  0 Medium** (2 Low, 3 Info). Cleared: the `resolve()` guard + prefix exclusions prevent an open redirect,
  308 preserves CSRF (the token is re-sent and `CsrfViewMiddleware` runs on the redirected target), the
  middleware sits after CSP/Security so headers apply to redirects, `origin=cases` is a server-controlled
  literal never reflected into HTML or logs, no XSS/`innerHTML`/inline script in the new template or JS,
  progressive enhancement intact, and log hygiene maintained. LOW-01 (CRLF in the preserved query string)
  is **not exploitable** — `iri_to_uri` percent-encodes CR/LF (`'/cases?a=1%0D%0AX-Injected:%20yes'`) and
  Django's `BadHeaderError` is the backstop; LOW-02 (repeated slashes collapse) is the accepted W103-3
  behaviour. `manage.py check --deploy` clean.
- [x] Gate: `make check` **1689 passed / 3 skipped**; ruff + ruff format + mypy (107 files) + migrations
  + css + full pytest clean.

## Summary Statistics (as of 2026-10-13)

| Metric | Value |
|--------|-------|
| **Total tests** | 1689 passed / 3 skipped / 0 failed (1692 collected) |
| **Secret scan** | Clean (387 tracked files at HEAD; every new file passes the pre-commit hook, and CI scans full history) |
| **Ruff** | Clean |
| **Mypy (strict)** | Clean (107 source files) |
| **Ruff format** | Clean |
| **Migrations** | All in sync (`makemigrations --check --dry-run` clean) |
| **Coverage** | 79% — **below the `fail_under = 80` gate** after the tenant-isolation + org-management waves (non-blocking by decision; reopened as `TODO §2.6`) |
| **Pre-commit hooks** | Installed + verified (ruff + pytest) |
| **Pre-push hooks** | `make check` + secret scan + mutation guard |
| **CI** | GitHub Actions: `make check` + Postgres suite + coverage + lock check + pip-audit + secret scan |


## Pre-existing failures in the full suite: **none** (as of 2026-10-10)

The former single full-suite failure — `test_zzz_probe.py::test_z_delete_the_seed_row` (SQLite
`no such table: case_record` after a seed-rollback test) — was a **scratch/diagnostic probe**, not a
product test: its one unique assertion (`New` CaseStatus seeded) is subsumed by
`test_seed_migrations.py::test_the_seed_rows_are_present_after_a_normal_migrate`, and its "delete a
seed row" assertion tested no product behaviour and is invalid on SQLite by construction. It was
**removed** (`git rm tests/conformance/test_zzz_probe.py`) rather than left as a knowingly-red test —
a red DoD signal that cannot be made green on the local engine is exactly the "gate you can't trust"
failure mode this project rejects.

The underlying SQLite limitation is unchanged and still tracked as **H3-2** (the seed-rollback path is
not cleanly reversible on SQLite; `observables/0003` + `alerts/0004`), recorded in
`docs/reviews/REVIEW-2026-10-05-phase3-schema-gate-round3.md` and `TODO.md` §3.1 — it is a property of
the engine, not of any test, and does not fail the suite on either engine (the affected behaviour is
asserted on PostgreSQL).

Full suite (2026-10-10, after the probe removal): see the Summary Statistics row above.
All tests pass on PostgreSQL (verified in CI and manual re-gate 2026-10-06/07).

---

*Last updated: 2026-10-13 — **cases view: `/cases/` trailing-slash fix + the New-case modal** (rail item
removed; verified + security-reviewed), on top of **§10.2 manual case creation from the UI** (shared
applier, `case.created` audit; security review M1/L1 fixed), **viewer role enforcement** (ADR-006; resolves
`TODO §11.1` M1 + §11.4 M1/L3), the UI-completeness wave **P1–P3 + P5** (Procedures/TTP UI, D1 playbook
round-trip + D3 sanitized Markdown), tenant isolation (§6.4, ADR-004), superAdmin Settings (§6.12),
Settings UI hardening (§6.14).*
*Next review: after §12.1/§12.2 (pagination + a truthful observables filter) or the S3/S5 security
follow-ups — see the top of [`TODO.md`](./TODO.md).*

---

## 2026-10-20 — **§10.1 Org-scoped user management** + Settings/Cases/Alerts UI refinements

- [x] **§10.1 role-scoped user management — SHIPPED 2026-10-20.**
  `docs/planning/PLAN-2026-10-20-org-scoped-user-management.md` (approved; ADR-010 accepted). An `admin`
  now manages every user of their **own** organisation (list/create/edit/delete/deactivate, change role
  within the org); `superAdmin` keeps cross-org reach via a **per-org table** layout. All §6.12 guards hold
  per-scope: uniform **404** for out-of-scope ids (never a 403 existence oracle), **no escalation** to
  `superAdmin` (server-side role-subset guard; the edit allow-list rejects a present-but-empty/forged role),
  the last-superAdmin guard preserved, and every mutation audited via `identity.services`
  (`record_user_change`, `delete_user` → `user.deleted` with `target_org`). A lower role never *sees* a
  higher-role user (the admin list adds `.exclude(role=SUPER_ADMIN_ROLE)`; edit/delete of a superAdmin were
  already 404'd). New nav entry **Users** (`Organisations · Users · Sources`).
  - **Verified:** `docs/verification/VERIFY-2026-10-20-org-scoped-user-management.md` — **24/24 ACs MET**,
    READY TO COMMIT.
  - **Security:** `docs/verification/SECURITY-2026-10-20-org-scoped-user-management.md` — 0 Critical / 0 High;
    SA-01 (edit allow-list accepted a present-but-empty role) **fixed**; SA-06 rejected as a false positive
    (the edit view intentionally serves a GET form); SA-02/03 accepted as backlog notes.
  - **Tests:** new `tests/conformance/test_settings_users_scoping.py` (41 tests: role gates, org binding,
    escalation attempt, per-org layout, audit, nav, superAdmin-hidden, empty/absent role); stale pins updated
    in `test_settings_ui.py` / `test_tenant_scoping.py` / `test_ui_pagination_edge_cases.py` /
    `test_ui_urls_smoke.py` (route class `superadmin_only` → `admin_or_superadmin`).
  - **No schema change; no API change.**

- [x] **UI refinements (user-requested).**
  - **Sources** — "New token" moved into the card header (`<h2>Ingestion tokens</h2>` + button), matching
    Users' in-card placement.
  - **Cases + Alerts** — the scope filter is now a real `<form method="get" class="inline-form filter-bar">`
    in its **own card above the table** (the `observable_list.html` convention): select + **Filter** +
    **Clear**. Cases' card also hosts the **right-aligned** "New case" (`.btn-end`); the table card gained a
    `.card-header` heading.
  - **Cases scope is now tri-state `?scope=open|all|closed`** — fixing a pre-existing mislabel where the
    "All" tab actually rendered *closed-only* and the union set was unreachable. `?closed=1` → `?scope=closed`
    across tests. New `tests/conformance/test_case_scope_filter.py` (10 tests; non-vacuity proven).
  - New CSS utility `.filter-bar .btn-end { margin-left: auto }` (defined → AC-9 undefined-class backlog
    unchanged at 42); `app.css` regenerated.
  - `make check` green; layout wave committed separately at `42d5a55`.

## 2026-10-20 — **Case detail → Observables: clickable "Seen in" count → linked-cases modal**

- [x] **Clickable "Seen in" count on the Observables tab — SHIPPED 2026-10-20.**
  `docs/planning/PLAN-2026-10-20-observable-seen-in-modal.md` (approved) +
  `docs/planning/BRIEF-2026-10-20-observable-seen-in-modal.md`. The per-artifact **"Seen in"** cell is now
  a quiet `btn-ghost` control that opens a read-only modal listing the cases the artifact was seen in:
  **Case** (link), **Title** (also a link), **Status**. Available to **all roles** (viewers included — the
  modal is rendered outside the `can_mutate` guard). Zero-visible links render plain `0 cases` with no
  control. The list is capped at `RAIL_CAP` with an honest *"Showing latest N of M cases"* line.
  - **Tenant-safe:** the payload is scoped by `case_visible_q(user)`
    (`.filter(case__in=Case.objects.filter(case_visible_q(request.user)))`) so a share/cross-org link can
    never leak a case number/title. Dedicated cross-org leak test added (+ falsifiability proven).
  - **Perf:** replaces the previous per-row `case_observables.count()` N+1 with **one** bounded query,
    grouped in Python and keyed by observable UUID.
  - **Files:** `ui/views.py` (`_case_detail` context), `ui/templates/ui/_tab_observables.html`,
    new `ui/templates/ui/_observable_cases_modal_body.html`; new
    `tests/conformance/test_ui_observable_seen_in_modal.py` (7 tests); `test_ui_loop.py` count assertion
    updated to the new control markup.
  - **Fixes folded in (QA-caught, invisible to `make check`):** `case_visible_q` must be applied via
    `case__in=...` (it references `Case` fields, not `CaseObservable` — a direct filter raised `FieldError`);
    and `Case.get_status_display()` does not exist (FK to `CaseStatus` without `choices`) → use
    `case.status.value`. Recorded in plan §11.1.
  - **No schema change; no API change; no new CSS** (undefined-class backlog unchanged at 42).
  - `make check` green; targeted regression: `test_ui_observable_seen_in_modal` (7),
    `test_tenant_scoping` (100), `test_ui_loop` (44), wiring/table/viewer/pagination (178) — all pass.

## 2026-10-20 — **Case detail → Similar: "Similar alerts" card with one-click linking**

- [x] **"Similar alerts" card on the case-detail Similar tab — implemented + independently verified 2026-10-20.**
  `docs/planning/PLAN-2026-10-20-similar-alerts-card.md` (approved) +
  `docs/planning/BRIEF-2026-10-20-similar-alerts-card.md`; verified in
  `docs/verification/VERIFY-2026-10-20-similar-alerts-card.md` (**11/11 ACs MET, READY TO COMMIT**).
  Below the existing "Similar cases" card, a second card lists **unlinked, same-org alerts** that share
  signals with the signals of the alerts already attached to the case, each with a one-click
  **Link to case** button.
  - **Algorithm** (`cases/correlation.py`: `alerts_similar_to_case(case, *, user, limit=None)` + `SimilarAlert`):
    signals drawn from the case's attached alerts' `correlation_key` (typed synthetic findings) **and**
    payload-extracted findings (`find_observables`/`json_leaves`, same vocabulary as
    `candidate_cases_for_alert`); candidates strictly `case__isnull=True` + `org_q("owner_org", user)`;
    ranked by `shared_count` desc then newest `date`; bounded (`MAX_CORRELATION_OBS = 1000`,
    `WEBHOOK_MAX_BODY_SIZE`/`WEBHOOK_MAX_DEPTH`, exception-safe).
  - **Linking** (`ui/views.py: case_alert_link`, `@not_viewer @login_required @require_POST`; route
    `cases/<str:case_id>/link-alert` → `ui-case-alert-link`): `transaction.atomic` around
    `merge_alert_into_case` + `record_alert_bundled(source="merge")`; already-linked → info message,
    no duplicate ledger (idempotent).
  - **Tenant-safe:** cross-org alerts never surface (helper org filter **and** `resolve_alert`
    org-scoping on POST — cross-org POST → 404). Falsifiability proven (tenant + attached-exclusion tests
    fail when the guard is removed).
  - **RBAC:** viewers see the card + rows but **no** Link button (`can_mutate` gate); viewer POST refused.
  - **Tab-gated:** the Similar-alerts query runs only when `active_tab == "similar"` (mock-verified).
  - **Fixes folded in (AC-11):** `Case.get_status_display()` does not exist → `status.value` in
    `_tab_similar.html:25` and `observable_detail.html:201` (blank status pills).
  - **Files:** `cases/correlation.py`, `ui/views.py`, `ui/urls.py`,
    `ui/templates/ui/_tab_similar.html`, `ui/templates/ui/observable_detail.html`; new
    `tests/conformance/test_ui_similar_alerts.py` (16 tests, incl. cross-org + viewer + idempotence +
    falsifiability + AC-11).
  - **No schema change; no API change; no new CSS** (undefined-class backlog unchanged at 42).
  - `make check` green; targeted `pytest tests/conformance/test_ui_similar_alerts.py` → 16 passed.
- [x] **UI refinement (2026-10-20):** the **"Similar cases"** card no longer renders the per-case shared
  observable chips (`data_type: value`), which cluttered the row; it now shows only the **"N shared"** count.
  `SimilarCase.shared` remains available (still used by the alert-detail merge dropdown). Dead CSS removed:
  `.shared-chips` / `.shared-chip` (and the responsive `.shared-chips` rule) deleted from `app.src.css`
  and the compiled `app.css` regenerated. No test asserted the removed markup; `make check` green,
  `test_correlation_similar_cases` + `test_ui_similar_alerts` (36) and UI-loop/tenant-scoping (137) pass.

---

## 2026-10-21 — **Fuzzy alert similarity (SSDEEP) replaces exact-signal "Similar alerts" basis**

- [x] **"Similar alerts" card now ranks by SSDEEP fuzzy similarity (`ppdeep`) instead of exact signal
  overlap — implemented, independently verified, security-audited 2026-10-21.**
  `docs/planning/PLAN-2026-10-20-alert-fuzzy-similarity.md` (approved) +
  `docs/planning/BRIEF-2026-10-20-alert-fuzzy-similarity.md`; verified in
  `docs/verification/VERIFY-2026-10-20-alert-fuzzy-similarity.md` (**22/22 ACs MET, READY TO COMMIT**);
  audited in `docs/security/AUDIT-2026-10-20-alert-fuzzy-similarity.md` (**APPROVE WITH NOTES**).
  This plan **supersedes** the exact-signal basis of `PLAN-2026-10-20-similar-alerts-card.md` (the card and
  its one-click linking remain; only the *matching algorithm* changed).
  - **Hash at ingest** (`alerts/hashing.py`: `canonicalize_payload`, `compute_payload_ssdeep(summary, payload)`):
    drops `VOLATILE_KEYS` (28 casefold-matched id/timestamp keys), recursively key-sorts, sorts scalar
    lists, deterministic JSON; bounds via `WEBHOOK_MAX_BODY_SIZE`/`WEBHOOK_MAX_DEPTH`; catches
    `(Exception, RecursionError, MemoryError)` → `""` (never fails ingest). Depth probe is **iterative**
    (`_max_json_depth`, security FIND-02 fix). Stored on new field `Alert.payload_ssdeep`
    (`alerts/models.py`; migration `0017_alert_payload_ssdeep`, additive).
  - **Decision (A) — `title` is EXCLUDED from the hash.** Measured: including `title` made the 80-threshold
    fragile because SIEM/EDR titles often embed per-event tokens (title with timestamp → score 33; title
    with ID → 22; different title + identical payload → 22). Hashed text is **`summary` + canonical
    payload**; after the change, different title + identical summary+payload → **100**. Trade-off (FIND-05)
    documented; open remediation (opt-in `ALERT_FUZZY_INCLUDE_TITLE` / title-fingerprint) tracked in `TODO.md`.
  - **Similarity** (`cases/correlation.py`: `alerts_fuzzy_similar_to_case(case, *, user, threshold=None,
    limit=None)`, `SimilarAlert{alert, similarity}`): candidates strictly `case__isnull=True` +
    `org_q("owner_org", user)` + non-empty hash, capped `MAX_FUZZY_COMPARISONS = 500`; score =
    `max(ppdeep.compare(candidate, case_hash))`; keep `>= threshold` (settings
    `ALERT_FUZZY_SIMILARITY_THRESHOLD`, default 80, env `AMALTHEA_ALERT_FUZZY_THRESHOLD`); rank similarity
    desc then newest `date`. The retired exact-signal stub `alerts_similar_to_case` was deleted (zero callers).
  - **UI** (`ui/templates/ui/_tab_similar.html`): the "Similar alerts" table columns are now
    Source / Title / Severity / Status / Received / **Similarity** (`{{ sa.similarity }}%`) / Action; empty
    states reworded; viewer gating, hidden `tab=similar`, one-click link form, truncation line preserved.
  - **Backfill** (`alerts/management/commands/backfill_alert_ssdeep.py`): `--batch-size` (500), `--org`,
    `--dry-run`, `--force`; idempotent; per-row `save(update_fields=…)`. **Runbook note: existing rows hashed
    under the pre-decision-(A) scheme must be re-hashed once after deploy — `backfill_alert_ssdeep --force`.**
  - **Dependency:** `ppdeep==20260221` (pure-Python, no transitive deps) pinned + hash-pinned in
    `requirements/base.txt`; `--require-hashes` install verified; supply chain audited (FIND-01, Info).
  - **Tenant-safe / RBAC / tab-gated:** cross-org alerts never surface; viewers read-only; query runs only
    when `active_tab == "similar"`. Falsifiability proven for the org filter, `case__isnull=True`, and the
    threshold gate (removing each fails the corresponding test).
  - **Files:** `alerts/hashing.py` (new), `alerts/models.py`, `alerts/views.py`, `ingest/pipeline.py`,
    `cases/correlation.py`, `alerts/management/commands/backfill_alert_ssdeep.py` (new),
    `alerts/migrations/0017_alert_payload_ssdeep.py` (new), `amalthea/settings/base.py`, `ui/views.py`,
    `ui/templates/ui/_tab_similar.html`, `requirements/base.txt`; new
    `tests/conformance/test_alert_fuzzy_similarity.py` (**22 tests**: determinism, volatile-key
    insensitivity, decision (A), threshold boundary, cross-org (+superAdmin refusal), attached-exclusion,
    threshold gate, viewer, link-idempotence, backfill-idempotence, unhashable/iterative-depth, empty states,
    tab-gating; 4 falsifiability proofs).
  - **No API change; no CSS change** (undefined-class backlog unchanged at 42). `make check` green;
    targeted pytest → 24 passed (`test_alert_fuzzy_similarity` + `test_ui_similar_alerts`).
- [x] **Bug discovered during verification (pre-existing, out of scope; tracked in `TODO.md`):**
  `ui/views.py::case_alert_link` shows a false **success** banner on a refused cross-org merge
  (`record_alert_bundled` raises `PermissionDenied` for every role incl. superAdmin; the `messages.success`
  runs after the `except`). The security invariant is correct; only the feedback is wrong.

---

## 2026-10-21 — **Similar tab: lazy-load on click + combined-count badge**

- [x] **Case-detail "Similar" tab now fills on click (no manual refresh) and its tab label carries a
  combined-count badge — implemented + independently verified 2026-10-21.**
  `docs/planning/PLAN-2026-10-21-similar-tab-lazy-badge.md` (approved) +
  `docs/planning/BRIEF-2026-10-21-similar-tab-lazy-badge.md`; verified in
  `docs/verification/VERIFY-2026-10-21-similar-tab-lazy-badge.md` (**21/21 ACs MET, READY TO COMMIT**).
  - **Root cause fixed:** tabs are `<a href="?tab=...">` links and `tabs.js` intercepted the click and only
    toggled `hidden` (no fetch), while the server computed `similar_cases`/`similar_alerts` **only** when
    `active_tab == "similar"` — so the panel was empty until a real navigation. Now the Similar panel
    lazy-loads its fragment on first activation.
  - **New fragment endpoint** (`ui/views.py::case_similar_fragment`, `@login_required @require_GET`;
    route `cases/<case_id>/similar` → `ui-case-similar`): returns the two cards as HTML with a root
    `<div data-similar-count|data-similar-cases|data-similar-alerts>`. Viewer-allowed (read-only);
    cross-org/unknown → 404.
  - **Shared helper** `_similar_for_case(case, user)` (`ui/views.py`): one source of truth for both the
    page and the fragment (no drift); `case_detail` calls it **once per render**.
  - **Badge (D1):** the Similar tab label shows `<span class="count">` with the **combined** count
    (`similar_total + similar_alerts_total`) computed on every case-detail load, rendered **only when
    > 0**. Reuses the existing `.count` chip (no new CSS).
  - **Client (P4):** `#panel-similar` emits `data-lazy-src` only when the server did **not** render the
    tab (else `data-loaded`); `tabs.js` fetches the fragment once on first activation, swaps the panel
    content, sets `data-loaded`, and collapses concurrent requests (silent failure, retry allowed, focus
    unchanged). Progressive enhancement preserved: `?tab=similar` still renders fully with JS off.
  - **Template split:** `_tab_similar.html` is now an include-only wrapper of `_similar_cases_card.html` +
    `_similar_alerts_card.html` (unchanged output); fragment wrapper `_similar_tab_fragment.html`.
  - **Bug fixed during review:** the badge was first assigned to the `counts` dict **after** the
    `counts`→`tabs` loop, so it never rendered; corrected to set the `tabs` entry directly (plan §14.4).
  - **Superseded test updated:** `TestTabGating` now asserts the helper runs once on **every** case-detail
    load (decision D1), replacing the old "not on general" contract (plan §14.5).
  - **Files:** `ui/views.py`, `ui/urls.py`, `ui/templates/ui/case_detail.html`,
    `ui/templates/ui/_tab_similar.html`, `ui/templates/ui/_similar_cases_card.html`,
    `ui/templates/ui/_similar_alerts_card.html`, `ui/templates/ui/_similar_tab_fragment.html`,
    `ui/static/ui/tabs.js`; new `tests/conformance/test_ui_similar_tab_lazy.py` (15 tests, incl. authz
    matrix + 4 falsifiability proofs); `test_alert_fuzzy_similarity.py` tab-gating test updated.
  - **No schema change; no API change; no new CSS** (undefined-class backlog unchanged at 42).
    `make check` green; targeted pytest → **39 passed**.
  - **Known minor edge (documented, not fixed):** `tabs.js`'s collapse `return` skips `pushState` on a
    rapid second activation during an in-flight fetch (visual state correct) — plan §14.6.

---

*Last updated: 2026-10-21 — **Similar tab lazy-load + combined-count badge** (fills on click without a
manual refresh; tab label badge = similar cases + similar alerts; 21/21 ACs verified), on top of the
**fuzzy alert similarity (SSDEEP/`ppdeep`)** work that replaced the exact-signal basis of the same card
(title excluded per decision (A); 80-threshold; tenant-safe, viewer read-only, 22/22 ACs verified, security
APPROVE WITH NOTES). Plus the earlier **"Similar alerts" card** (11/11 ACs), the **clickable "Seen in" →
linked-cases modal**, **§10.1 org-scoped user management** (ADR-010) and the Settings/Cases/Alerts UI
refinements.*
---

## 2026-11-08 — TODO cleanup: closed items moved out of TODO.md

Historical closed work removed from `TODO.md` when it was cut down to open items only. Recent closed sections are copied verbatim; earlier one-line closures are preserved as a title index (full text remains in git history at `f2212a9`). Open items stayed in `TODO.md`.

### §15 closed items (15.1–15.6, 15.9)

## 15. Alert observables from source mappings (2026-11-06)

Plan: [`PLAN-2026-11-06-alert-observables.md`](docs/planning/PLAN-2026-11-06-alert-observables.md)
(APPROVED; decisions §14; 28 ACs). This is the P6 candidate from
`PLAN-2026-10-16-source-field-mapping.md`. **Do not commit unless explicitly requested.**

- [x] **15.1 — P1: pure schema + extraction.** `ingest/observable_rules.py` and
  `ingest.mapping.extract_all_by_jsonpath`; observable validation in `validate_config`. AC1–AC4.
- [x] **15.2 — P2: ingest persistence.** `observables/alert_sync.py::sync_alert_observables` called
  from `store_ingested_alert` for create and replay. AC5–AC9.
- [x] **15.3 — P3: remap.** Observables re-extracted in `remap_alerts`; `observables_added` in
  `RemapResult` and the flash message. AC10–AC12.
- [x] **15.4 — P4: alert detail tab.** Observables tab, card moved out of General, honest empty
  state. Two provenance UI assertions moved to `?tab=observables`. AC13–AC16.
- [x] **15.5 — P5: case copy.** Copy on merge/import, reconcile proposed suggestions, dispatch once
  per new link, timeline counts. AC17–AC21.
- [x] **15.6 — P6: source editor.** Observable-rules card and save path preserving unrelated config;
  audit/no-op/error handling. AC22–AC25.
- [x] **15.9 — P7: verification.** 56 focused tests + relevant suites + `make check` green; independent
  verifier passes AC1–AC28 (`docs/verification/VERIFY-2026-11-06-alert-observables.md`); security
  review PASS with one pre-existing Medium residual risk
  (`docs/reviews/SECURITY-2026-11-06-alert-observables.md`). AC26–AC28.

### §16 closed items (16.1–16.5)

## 16. Source detail: Mapping + Raw data tabs (2026-11-06)

Plan: [`PLAN-2026-11-06-source-detail-raw-data.md`](docs/planning/PLAN-2026-11-06-source-detail-raw-data.md)
(IMPLEMENTED; decisions §4; ACs SRC-RAW-1..8). Impl brief:
[`IMPL-2026-11-06-source-detail-raw-data.md`](docs/planning/IMPL-2026-11-06-source-detail-raw-data.md).
**Do not commit unless explicitly requested.**

- [x] **16.1 — View.** `settings_source_detail` reads `?tab=` (`mapping` default; invalid → `mapping`),
  computes `latest_alert` (`-date, -created_at` for the source) and pretty-printed `latest_raw_payload`;
  `_source_detail_context` forwards `active_tab`, `latest_alert`, `latest_raw_payload`.
- [x] **16.2 — Template.** Reuses `.tabs`/`.tab`/`.tab-on` under the messages block; Mapping content
  wrapped in `{% if active_tab == "mapping" %}`, Raw data card with identity `<dl>` and auto-escaped
  `<pre class="json">`, plus "No raw data yet." empty state (no alert link, per §4).
- [x] **16.3 — Tests.** `tests/conformance/test_source_detail_raw_data.py` (7): default tab, latest
  payload/identity, latest-wins ordering, auto-escaped payload, empty state, invalid-tab fallback,
  analyst 404. `test_settings_source_mapping.py` (53) still green — 60 total.
- [x] **16.4 — Gates.** `make check` green.
- [x] **16.5 — Independent verification.** PASS WITH NOTES, 8/8 ACs met
  (`docs/verification/VERIFY-2026-11-06-source-detail-raw-data.md`).

### §17 Raw-data click-to-map

## 17. Raw-data click-to-map (IMPLEMENTED, 2026-11-07)

Status: **IMPLEMENTED & VERIFIED (2026-11-07).** Verifier: PASS WITH NOTES, 10/10 ACs
(`docs/verification/VERIFY-2026-11-07-raw-click-map.md`); security: PASS WITH NOTES, no Critical/High
(`docs/security/SECURITY-2026-11-07-raw-click-map.md` — M1 GET-without-CSRF and M2 key-names-in-URL are
accepted). Decisions in §17.6 are locked; §17.9 has files, deviations, and test evidence. Not committed
yet. A full `docs/planning/PLAN-<date>-raw-click-map.md` may be written when scheduled for release.

### 17.1 Goal
On the source detail **Raw data** tab, make JSON scalar values clickable. Clicking a value opens a modal
("Map this field to…") offering the seven general targets (Title, Description, Summary, Severity, Date,
Type, Source reference) and, last, **Observable extraction**. Choosing one adds that value's JSONPath to
the matching mapping row, which the operator then reviews and saves.

### 17.2 Why "append in place" does not work as-is
- CSP is `script-src 'self'`, no inline/nonce (ADR-003): interaction must live in an external
  `ui/static/ui/*.js` file; templates must not build HTML from payload data.
- The source tabs are **server-rendered and mutually exclusive**: on `?tab=raw-data` the Mapping form is
  not in the DOM (`{% if active_tab == "mapping" %}`), and SRC-RAW-2 asserts mapping content is absent
  there — so a click cannot append to a textarea that does not exist.
- A click that wrote the stored config directly would bypass the reviewed "Save mapping" flow.

### 17.3 Recommended model (prefill, then Save)
1. Render the raw payload server-side as a structured, pretty JSON tree; each scalar carries
   `data-json-path="<jsonpath>"`. Keep a collapsible "Raw JSON" `<pre>` for copy/paste and fallback.
2. External `json-map.js` enhances scalar nodes (`role=button`, `tabindex=0`, Enter/Space); on activation
   it fills a hidden `map_path` in a server-rendered `<dialog>` and opens it.
3. The dialog offers the seven targets as radios, plus "Observable extraction" (reveals a server-rendered
   type `<select>`), and submits a **GET** to the same page:
   `?tab=mapping&map_target=<t>&map_path=<p>[&map_observable_type=<type>]`.
4. The view validates the target and path (starts with `$`, `jsonpath-ng` parses it, ≤ `MAX_PATH_LEN`=200)
   and renders the Mapping tab with the path appended to that row's textarea (deduped, **not saved**) plus
   a hint/highlight: "Added from raw data — review, then Save mapping."
5. Nothing persists until the existing "Save mapping" / "Save observable rules" POST (CSRF unchanged).

This keeps one writer per form, no silent writes, no new endpoint, and preserves SRC-RAW-2.

### 17.4 Components
- `ui/json_tree.py` (new, pure): `jsonpath_for(parts)` (dot for identifier keys, `[n]` for indices,
  `["…"]` with `"`/`\` escaping for everything else; round-trip tested with `jsonpath-ng`); a bounded
  tree builder (`MAX_NODES`≈1000, `MAX_DEPTH`≈12, truncation flag).
- `ui/templatetags/ui_tags.py`: a `json_tree` inclusion tag rendering `_json_tree.html` recursively.
- `ui/templates/ui/source_detail.html`: raw panel uses the tree + `<details>` raw `<pre>`; include
  `_json_map_modal.html` on the raw tab; Mapping tab shows the prefill hint/highlight.
- `ui/templates/ui/_json_tree.html`, `_json_map_modal.html` (new partials).
- `ui/static/ui/json-map.js` (new, external, CSP-safe; DOM text/value only, no `innerHTML`).
- `ui/templates/ui/base.html`: add a `{% block scripts %}` before `</body>` so page-specific JS loads once.
- `ui/views/ingestion_sources.py`: parse/validate the GET prefill; append to `editor_rows` /
  `observable_rows`; pass `map_targets`, `observable_types`, prefill state.
- `ui/static/ui/app.src.css` (+ regenerate `app.css` via `make css`): `.json-tree`, `.json-key`,
  `.json-val`, hover/focus treatment, truncation note.

### 17.5 Security
- All output auto-escaped; no `|safe` from payload data; no `innerHTML`.
- `map_path`/`map_target`/`map_observable_type` validated against allow-lists and length caps; invalid
  input silently ignored (normal Mapping render). GET prefill is non-persistent; the only writer remains
  the CSRF-protected Save POST.
- Node/depth caps prevent a huge payload from bloating the page.
- Note: the prefill URL exposes payload **key names** (not values) in browser history/server logs. Keys
  only; accepted unless the user prefers a POST/session alternative.

### 17.6 Open questions (answered 2026-11-07)
1. **Interaction model:** prefill + navigate to Mapping (recommended) vs. true in-place edit (needs both
   panels in the DOM, breaks SRC-RAW-2) vs. direct save (new write endpoint). Which?
2. **Path order on an existing target:** append (lower priority; first match wins) or prepend (higher
   priority)? Recommend append.
3. **Observable type:** choose from existing `ObservableType`s via a dropdown (recommended); also
   auto-suggest a type from the value (IP/hash/mail)? Allow free-text types, or known types only?
4. **Arrays:** clicking an element gives a concrete `[n]`; also offer an "all items" `[*]` option?
5. **Clickable nodes:** scalars only (string/number/bool/null), not objects/arrays? Recommend scalars.
6. **Raw fallback:** keep the collapsible "Raw JSON" `<pre>` for copy/paste/accessibility? Recommend yes.
7. **Caps:** ~1,000 nodes / depth 12 with a truncation notice — acceptable?
8. **Prefill transport:** GET query (simple; key names in history/logs) vs. sessionStorage/HTMX POST?
9. **After add:** scroll/focus the target textarea and show an "unsaved" hint — confirm.
10. **Scope:** admin/superAdmin only (inherits the source-page gate) — confirm.

### 17.7 Phases and acceptance criteria
- **P1 — pure helpers.** `jsonpath_for` + bounded tree builder + tests. `RCM-1` paths round-trip through
  `jsonpath-ng` and select exactly that value (incl. dots, spaces, quotes, unicode, indices); `RCM-2`
  node/depth truncation is flagged.
- **P2 — tree UI.** Template tag + partials + CSS + raw fallback. `RCM-3` scalars expose valid
  `data-json-path`; raw `<pre>` preserved.
- **P3 — modal + JS.** Dialog, radios (7 targets + Observable extraction), type select, external JS.
  `RCM-4` activation opens the dialog with the path; `RCM-5` keyboard operable (focus trap, Esc,
  Enter/Space, labels, no color-only).
- **P4 — prefill view.** Validation + append/dedup + hint. `RCM-6` target/path/type accepted → Mapping
  textarea holds the path (unsaved); `RCM-7` invalid/missing → normal Mapping render, no error page;
  `RCM-8` stored config unchanged until Save.
- **P5 — verification.** Focused tests + `make check`; independent verifier + security review.
  `RCM-9` autoescape/XSS-safe; `RCM-10` no-JS raw data still readable, CSRF/writes unchanged.

### 17.8 Testing
- Pure: `jsonpath_for` round-trip matrix; tree cap/truncation; escaping.
- View: prefill general target, dedup, invalid target/path, observable type prefill, no persistence,
  raw tab still hides mapping (SRC-RAW-2), analyst 404, reflected-value escaping.
- Template: raw tree `data-json-path` present; modal lists all seven labels + Observable extraction.
- JS: no harness in-repo — add a template-presence conformance test and document manual keyboard checks.

**Answers (locked):** (1) prefill + navigate; (2) append; (3) dropdown of existing `ObservableType`
names only, no auto-suggest, no free text; (4) concrete `[n]` **and** an "all items" `[*]` option;
(5) scalars only; (6) keep the collapsible Raw JSON `<pre>`; (7) 1,000 nodes / depth 12 with a
truncation notice; (8) GET query; (9) scroll/focus the textarea and show the unsaved hint; (10) admin/
superAdmin only (inherits the source-page gate).

### 17.9 Implementation result (2026-11-07)
- **Backend:** `ui/json_tree.py` (pure `jsonpath_for`, `all_items_path`, `is_valid_jsonpath`,
  `build_json_tree`, `JsonNode`/`JsonTree`; caps `MAX_TREE_NODES=1000`, `MAX_TREE_DEPTH=12`,
  `MAX_VALUE_CHARS=200`); `json_tree` inclusion tag in `ui/templatetags/ui_tags.py` +
  `ui/templates/ui/_json_tree.html`; `ui/views/ingestion_sources.py` validates the GET prefill and
  appends (deduped) to the unsaved editor rows, exposing `latest_raw_data`, `map_targets`,
  `observable_types`, `prefilled`.
- **Frontend:** dedicated `ui/templates/ui/_json_map_modal.html` (GET, no CSRF); `ui/static/ui/json-map.js`
  (external, no `innerHTML`/`eval`; role/tabindex + Enter/Space; path choice; observable select toggle);
  `{% block scripts %}` in `base.html`; raw panel renders `{% json_tree latest_raw_data %}` with the
  `<details>` raw fallback; Mapping tab renders the prefill hint and `data-prefilled` marker; `.json-tree`
  styles in `app.src.css`, `app.css` regenerated (`make css`).
- **Deviations:** (a) `_json_map_modal.html` is a dedicated `<dialog>`, not `_modal.html`, because the
  shared footer form injects `{% csrf_token %}` and defaults to POST — a GET form must not put the token
  in the URL; (b) `is_valid_jsonpath` lives in `ui/json_tree.py` (as planned) and is imported by the view,
  not duplicated in `ingest/mapping.py`.
- **Tests:** `tests/conformance/test_raw_click_map.py` (helpers + view prefill/dedup/invalid/observable/
  escaping/404) and `test_raw_click_map_template.py` (tree paths incl. `[*]`, modal labels + observable
  options, external script/no inline script, payload escaping, prefill hint + `data-prefilled`). Focused
  run: **88 passed**; `make css-check` green; ruff clean. Two test bugs fixed during integration: a missing
  `ObservableType` fixture and a dedup assertion that counted the new prefill hint as a duplicate.
- **Verification:** independent verifier PASS WITH NOTES (10/10 ACs) and security PASS WITH NOTES
  (no Critical/High; M1/M2 accepted). **Still needed:** a manual browser pass (keyboard, focus trap,
  scroll-to-textarea) and a dark-theme contrast check, then a commit once approved.

---

### §20 Raw-data JSON tree

## 20. Raw-data JSON tree on the source mapping detail page (PLAN, 2026-11-07)

Status: **IMPLEMENTED 2026-11-07 — verification pending.** Corrects a defect in the shipped §17
click-to-map tree.

### 20.1 Problem (confirmed)
`source_detail.html` (`?tab=raw-data`) already calls `{% json_tree latest_raw_data %}`, but
`ui/json_tree.py::_build()` appends **every** node to the top-level `nodes` list, always with
`key=""` and `children=()`. The template's recursive `node.children` branch therefore never runs.
Result: the tab renders a **flat list of clickable values**, with no keys and no object/array
structure — exactly the reported symptom. Paths, `[*]` variants, caps, and the click-to-map modal
are otherwise correct.

### 20.2 Goal
Render the real JSON structure (objects, arrays, keys, indices, expandable branches) and keep the
existing scalar-click-to-map behaviour, accessibility, and the `[*]` alternative.

### 20.3 Fix — builder (`ui/json_tree.py`)
- `_build()` returns a `JsonNode`; children are attached to the parent (`children=(...)`) instead of
  being appended to the root list. `JsonTree.nodes` remains the **top-level roots**.
- Carry the dict key / list index on the node (`key`; add `is_index: bool = False`,
  `count: int = 0` for containers). Root `key=""`.
- Keep `MAX_TREE_NODES=1000`, `MAX_TREE_DEPTH=12`, `MAX_VALUE_CHARS=200`, per-branch `truncated`,
  and `path`/`all_path` generation exactly as-is (`[*]` for array positions).
- Containers are **not** clickable (expand/collapse only); scalars keep `.json-val` +
  `data-json-path` / `data-json-path-all`.

### 20.4 Fix — template + CSS (`django-frontend`)
Rewrite `_json_tree.html` as valid, nested markup (no inline JS — CSP):
- `<ul class="json-tree" role="tree"><li class="json-node" role="treeitem">` per node.
- scalar: `<span class="json-key">key</span><span class="json-punct">:</span>
  <span class="json-val" data-json-path=… data-json-path-all=…>value</span>`.
- object/array: `<details class="json-branch" open><summary><span class="json-key">key</span>
  <span class="json-brace">{…}</span> <span class="json-count">N keys</span></summary>
  <ul class="json-tree children">…</ul></details>`; root shows a `$` label.
- array items render `[0]:`; truncation hint stays; `<details>` gives native keyboard collapse.
- CSS in `ui/static/ui/app.src.css`, regenerate `ui/static/ui/app.css` with `make css` (verify
  `make css-check`): indentation/guides, summary marker, dim keys/braces/counts, keep
  `.json-val-map` hover/focus.
- a11y: `role="tree"`/`treeitem`; JS keeps adding `role="button"`, `tabindex`, `aria-label` to values.

### 20.5 Decisions (locked 2026-11-07)
1. Branch state: **all expanded**; `<details>` per branch.
2. Root row: **show `$` root**.
3. Type hints: **counts** (`{…} 3 keys` / `[…] 2 items`).
4. Container click: **expand only** (not clickable).
5. Key display: **plain dim `key:`**; array `[0]:`.
6. Caps: **keep** 1000 nodes / 12 depth / 200 chars + truncation hint.

### 20.6 Implementation Brief (ready on approval)
- **django-backend** — `ui/json_tree.py`: nest children, carry key/index/count, preserve caps and
  paths; update `tests/conformance/test_raw_click_map.py` (nesting/keys/index/count + existing caps).
- **django-frontend** — `ui/templates/ui/_json_tree.html` (valid nested `<ul>/<li>/<details>` keep
  `.json-val[data-json-path]`), `ui/static/ui/app.src.css` + `make css`, update
  `tests/conformance/test_raw_click_map_template.py` (keys, branch nesting, leaf paths + `[*]`,
  containers not clickable, escaping, modal still opens).
- **Constraints:** no inline JS (`script-src 'self'`); Django autoescape (never `|safe` on
  keys/values); keep `ui/static/ui/json-map.js` contract unchanged; `.venv/bin/pytest` on the two
  conformance files; `make check-fast`; `make css-check`.
- **ACs:** `TREE-1` nested DOM with keys/indices and >1 level of children; `TREE-2` clicking a scalar
  still opens the map modal with the right path; `TREE-3` `data-json-path-all` (`[*]`) still offered;
  `TREE-4` node/depth/value caps still truncate with a hint; `TREE-5` keyboard/a11y works and no CSP
  violation; `TREE-6` hostile keys/values are escaped.
- **Note:** record the §17 flat-builder correction as a deviation in the plan/verification docs.

### 20.7 Implementation result (2026-11-07)
- `ui/json_tree.py`: `_build()` returns a `JsonNode`; children nest under the parent; `key` /
  `is_index` / `count` (real container size) / per-branch `truncated` carried; caps and
  `jsonpath_for`/`all_items_path` output unchanged. 6 new tests added.
- `ui/templates/ui/_json_tree.html`: valid `<ul role="tree|group"><li role="treeitem">` markup with
  `<details open>` branches, `$ {…} N keys` / `[0]:` display, container counts, truncation hints;
  scalars keep `.json-val[data-json-path]` (+ `data-json-path-all`) so `json-map.js` is untouched.
- `ui/static/ui/app.src.css` → `app.css`: list reset, indentation guide, summary/brace/count styling;
  `.json-val-map` hover/focus preserved.
- Tests: `tests/conformance/test_raw_click_map.py` **28 passed**; `test_raw_click_map_template.py`
  **7 passed** (nesting, keys/index, containers not clickable, counts, escaping); `test_ui_urls_smoke`
  **6 passed**; `make css-check` + `make check-fast` green.
- Deviation note: a frontend sub-agent reported a non-existent `TemplateSyntaxError` for the
  `<li>`/`data-json-path-all` markup and reverted the template. The valid markup compiles and the
  rendered response passes the template tests — the revert was discarded.
- Fixed a visible template comment: `_json_map_modal.html` used a **multi-line** `{# … #}`, which
  Django does not treat as a comment (only single-line `{# #}` is), so it rendered as text on the
  raw-data tab. Replaced with `{% comment %}…{% endcomment %}`; the modal test now asserts `{#` and
  the comment text never appear in the response.

---

## 18. Case JSON export v2 + import (IMPLEMENTED 2026-11-08)

- **Export v2** — shared by `GET /api/v1/case/{id}/export` and `GET /ui/cases/{id}/export`:
  `version: 2`, all case scalars/classification/tags/custom fields, top-level observables,
  tasks + notes, full timeline (capped), comments, pages, procedures, share/attachment metadata,
  full §19 alert documents and automation runs. Caps are reported in `truncated`; no secrets or
  `payload_ssdeep`.
- **Import** — `cases/importing.py`: parse/bound-check (5 MiB, 10k nodes, depth 20), then one
  atomic `import_case_document`. Actor org is forced; tags create-missing; sharers/attachments/
  automation are skipped with warnings; exported `task-note` rows are skipped and imported notes
  mirror once; duplicate embedded alerts roll the whole case back. Provenance and a
  `Case imported from JSON` ledger entry are written; unknown classification tokens fall back with
  warnings.
- **UI** — admin/superAdmin-only `/cases/import` (`ui-case-import`, ordered before the detail
  route), standalone upload page, 400/409 errors, success redirect, and a secondary
  “Import from JSON…” link in the new-case surface.
- **Verification** — `docs/verification/VERIFY-2026-11-08-case-json-import.md`: IMP-1..IMP-7 MET.
  `tests/conformance/test_case_export_import.py` **17 passed**; adjacent case/UI suite **111
  passed**; `test_tenant_scoping` route assertions fixed. Committed in `ff139692`.

---

## 19. Alert JSON export/import (IMPLEMENTED 2026-11-08)

- **Export** — `GET /ui/alerts/<uuid>/export` (`ui-alert-export`) emits `AlertExport` v1:
  scalars + raw payload, observables, tags, custom fields, comments and procedures; never
  `payload_ssdeep` or secrets.
- **Import** — `POST /ui/alerts/import` (`ui-alert-import`, GET page + POST upload): 5 MiB /
  node / depth caps, NaN rejection, status-by-value + fallback, in-org assignee, recomputed
  SSDEEP, atomic duplicate failure on `(owner_org, source, type, source_ref)`, provenance under
  `ingestion_warnings["imported"]`. Tags create-missing; unknown custom fields/observable types
  are skipped with warnings.
- **UI** — Export JSON on alert detail; Import JSON outer-right in the alert filter card with an
  upload modal (`data-modal-open`); the standalone page is the no-JS fallback; `_modal.html`
  gained `form_enctype` support.
- **Verification** — `docs/verification/VERIFY-2026-11-08-alert-json-import.md`: AIMP-1..AIMP-7
  MET; 23 focused tests passed; `tests/conformance/test_alert_export_import.py` (13) +
  `test_alert_export_import_ui.py` (4). Committed in `ff139692`.
- **Deviations** — one route handles GET + POST; import is gated on `is_admin`; `Tag`/`CustomField`
  are global vocabularies; no `alerts/create.py` extraction (the import service is the single
  writer).
- **Security review (2026-11-13)** — `docs/reviews/REVIEW-2026-11-13-alert-import.md`: **PASS**;
  no Critical/High/Medium findings. Accepted informational residual: the API import assignee
  resolution is not org-filtered (the UI path is org-filtered and admin-gated).

---

## 2026-11-12 — Playbook script picker on-change refresh (retired TODO §20)

- **Problem** — `automation/scripts/` is deploy-only with no watcher, so a newly deployed `.py`
  did not appear in the PYTHON Script dropdown without a process restart; the interim GET-time
  `refresh=True` re-imported scripts on every form load, including HTTP-only playbooks.
- **Endpoint** — `GET /automation/playbooks/scripts` (`ui-playbook-scripts`; literal route before
  `automation/playbooks/<str:playbook_id>`): `discover_scripts(refresh=True)`, loadable-only,
  name-sorted `{name, description, trigger_hint}`; admin/superAdmin only, uniform 404 otherwise.
- **Client** — `ui/static/ui/playbook_form.js` fetches on Action type → `PYTHON` and on load for an
  existing python playbook; rebuilds options with DOM APIs (no `innerHTML`), preserves selection,
  description and empty state, and uses a request sequence so the last response wins. HTTP forms
  never re-import; `playbook_create`/`playbook_edit` GETs stay cached for the no-JS baseline.
- **Verification** — `tests/conformance/test_playbook_script_ui.py` (endpoint refresh/broken-script/
  authz + template hooks): **29 passed + 2 subtests**; loader + authoring + script UI **77 passed +
  2 subtests**; playbook round-trip/delete/tenant + MVP loop **47 passed**; `test_ui_loop.py` **38
  passed**; `make check` green. Manual check at the time: `list_playbook_scripts` discovered
  `enrichment_probe`, `test_playbook`, and a local untracked `test_playbook_2` (3/3 OK), so a newly
  deployed script is selectable without a restart. The local copy was deleted on 2026-11-13; the
  current discovery is 2/2 (`enrichment_probe`, `test_playbook`).
- **Plans** — `docs/planning/PLAN-2026-11-12-playbook-script-fetch-on-change.md` (implementation);
  `PLAN-2026-11-12-playbook-script-picker-refresh.md` (superseded).

---

## 2026-11-02 — Global search (`/search` + `GET /api/v1/search`) — **implemented; verified**

- **UI** — `/search` (`ui-search`) with a **Search** rail entry below Cases (`s`), page-level form,
  `/` focus when the form is present, grouped `type=all` results (top 10 per kind, counts), typed
  views at 50/page, safe `<mark>` highlighting, and an owning-organisation column for superAdmin.
  The earlier header-search-box experiment was intentionally superseded by
  `docs/planning/PLAN-2026-11-02-search-page-rail-entry.md`; `test_ui_search.py` asserts the form is
  absent from other pages.
- **API** — `GET /api/v1/search` and its slash twin, backed by the same `query/search.py` service:
  org-scoped (`case_visible_q` for cases, `org_q` for alerts/observables), envelope + `X-Total`,
  named 400s, typed paging, and one `cross_org_read_search` audit row per `(kind, target org)` for
  superAdmin cross-org hits. Raw text only.
- **Fields** — cases `number/title/description/summary`, alerts `title/description/summary`,
  observables `data`; case-insensitive substring, AND across terms, max 200 chars / 8 terms.
- **Digit-only refinement (2026-11-13)** — a digit-only term now matches `Case.number` exactly **and**
  still matches case title/description/summary (previously number-only). Exact-number ordering is
  unchanged. Regression tests cover text matches and exact-first ordering.
- **Verification** — focused search suites `test_search_api.py` + `test_ui_search.py`: **34 passed**;
  adjacent tenant/nav/URL/inline suites: **779 passed**; `make check` green. Full suite on 2026-11-14:
  **3699 passed, 3 skipped, 2 subtests passed** (16m01s; 15 pre-existing warnings). Independent
  verification (`docs/verification/VERIFY-2026-11-01-global-search.md`) and T6 security review
  (`docs/reviews/REVIEW-2026-11-13-global-search.md`) are **PASS**. Postgres
  `EXPLAIN`/trigram-index follow-up closed 2026-11-26 in
  `docs/verification/VERIFY-2026-11-26-global-search-performance.md`.
- **Adjacent test classification** — `test_tenant_scoping.py` and `test_ui_urls_smoke.py` now classify
  `ui-playbook-scripts` as admin-only; the route shipped in `481a6225` and made those enumerators fail
  for analysts. Test-only fix; no behavior change.

---

## 2026-11-13 — Alert fuzzy title gate (FIND-05) — **implemented and verified**

- **Decision** — Option B: keep `title` out of the payload SSDEEP hash, but require a normalized-title
  gate alongside it. This resolves the High FIND-05 false-positive trade-off without changing the
  payload hash or forcing operators to rehash existing alerts.
- **Behavior** — A candidate qualifies only when the **same** case alert passes payload SSDEEP
  >= `ALERT_FUZZY_SIMILARITY_THRESHOLD` (default 60) **and** title Jaccard >=
  `ALERT_FUZZY_TITLE_SIMILARITY_THRESHOLD` (default 70). The gate is on by default;
  `AMALTHEA_ALERT_FUZZY_TITLE_GATE=false` restores payload-only behavior. Empty normalized titles
  fall back to payload-only. `SimilarAlert.similarity` is the max payload score among qualifying pairs.
- **Implementation** — `alerts/title_similarity.py` (NFKC/casefold, UUID/timestamp/hex stripping,
  numeric-token dropping, domain-safe tokenization, Jaccard); `cases/correlation.py` pairwise gate;
  `amalthea/settings/base.py` title-gate settings and corrected 60-default comment.
- **No migration/backfill** — title tokens are computed on demand for the bounded candidate set. No
  schema, API, or UI contract change.
- **Tests** — new normalization/correlation coverage (different titles excluded, gate-off restores
  payload-only, cross-pair mixing rejected, 70/60 boundary, empty-title fallback, qualifying-score
  semantics); existing fuzzy/UI tests updated to same-title true positives. Focused suites:
  `test_alert_fuzzy_similarity.py` + `test_ui_similar_alerts.py` **46 passed**;
  `test_ui_similar_tab_lazy.py` + `test_correlation_similar_cases.py` **35 passed**;
  `make check-fast` green. Full suite remains the standing CI gap (§12.11).
- **Verification** — `docs/verification/VERIFY-2026-11-13-alert-fuzzy-title-gate.md` — **PASS**,
  20/20 ACs met, 0 deviations.
- **Docs** — `docs/planning/PLAN-2026-11-13-alert-fuzzy-title-gate.md`,
  `docs/planning/IMPL-2026-11-13-alert-fuzzy-title-gate.md`, `docs/runbook.md`; FIND-05 marked resolved
  in `docs/security/AUDIT-2026-10-20-alert-fuzzy-similarity.md`.

---

### Other closed checkbox items (title index)

- **6.16 P6 — Global search — implemented 2026-11-02; verification and security review PASS; Postgres measurement closed 2026-11-26 (§6.16-fu1).**
- **12.12-fu1 — Alert fuzzy title gate (FIND-05) — RESOLVED 2026-11-13 (Option B; verified PASS).**
- **1.1 — `Case.save()` number allocation**
- **1.2 — `manage.py` default settings module**
- **1.3 — Replace the four vacuous schema tests**
- **1.4 — `Alert.source_ref` digest fallback**
- **1.5 — Enum `choices` + `CheckConstraint`s**
- **1.6 — Drop the redundant indexes**
- **1.7 — Rename `Alert.source_id` → `ingestion_source`**
- **1.8 — `Observable.data_hash`**
- **1.12 — Mutation guards could not mutate UNIQUE/CHECK constraints**
- **1.13 — Mutation 5 was a no-op; the guard lied about itself**
- **1.14 — FK `on_delete` audit is blind to `CASCADE`**
- **1.15 — `M1` over-pruned: two indexes are still needed**
- **1.16 — Postgres-only corruption: sequence not advanced for explicit numbers**
- **1.17 — `data_hash` backfill uses a different hash function than the runtime**
- **1.18 — Pin a runnable static-analysis command; "mypy clean" was not one**
- **1.19 — Smaller round-2 items**
- **1.20 — Round-3 Highs**
- **1.11 — Re-run the `db-postgres` gate**
- **2.1 — Coverage → ≥ 80%**
- **2.2 — mypy strict clean**
- **2.3 — Enforce the one-way dependency rule with a lint check**
- **2.4 — Reverse-direction link-table indexes**
- **2.5 — Remaining Medium/Low cleanups**
- **3.1 — Postgres verification**
- **3.2 — Multi-tenancy timing**
- **3.3 — Markdown dialect**
- **3.4 — `Alert.type` vs `dataType` taxonomy**
- **3.5 — Alert severity default when unmapped**
- **3.6 — Multi-signal correlation default**
- **4.1 — `README.md` missing but referenced by `pyproject.toml`**
- **4.2 — Local git repository**
- **4.5 — Move to a real GitHub-hosted remote**
- **4.6 — Production secret hardening + repo-wide secret-hygiene guard**
- **4.3 — Hash-pin the requirements**
- **4.4 — `docs/spec/` populated with the implemented-system spec**
- **5.1 — Phase 4: Ingestion**
- **5.2 — Phase 5: Escalation, Observables, Tasks, Timeline**
- **5.3 — Phase 6: Orchestration Gateway**
- **5.4 — Phase 7: Realtime Ledger**
- **5.5 — Phase 8: Query API**
- **5.6 — Phase 9: Minimal UI**
- **5.6 — Phase 9: Conformance, Security & Performance**
- **5.7 — Phase 10: Conformance, Security & Performance**
- **5.8 — AC1.3 / AC1.4 verification**
- **5.9 — §3.1 Postgres gate executed (2026-10-06)**
- **6.1 — T2 endpoints**
- **6.2 — Postgres-only indexes**
- **6.3 — Per-link tags on observable link tables**
- **6.4 — Tenant isolation**
- **6.5 — Observable PATCH/DELETE cross-case blast radius**
- **6.6 — Production cookie/secret hardening**
- **6.7 — Paged case-detail timeline**
- **6.8 — Orchestration authoring surface**
- **6.9 — Analyst UI catch-up to the T2 surface**
- **6.10 — Frontend stack actually in place (HTMX + Tailwind + Font Awesome)**
- **6.11 — Login rate-limiting / brute-force hardening**
- **6.12 — Settings: organisations + users (superAdmin)**
- **6.14 — Wave 6.3A: Settings UI hardening — scoped fix (CSP / progressive enhancement)**
- **P1 — DONE 2026-10-11**
- **P2 — DONE 2026-10-11**
- **P3 — DONE 2026-10-12**
- **P3–P7**
- **6.15 — Wave 6.3B: repo-wide ADR-003 compliance (externalise all inline scripts/styles)**
- **6.17 — Retro-mapping: re-apply a feed's field mapping to its existing alerts.**
- **6.18 — Dead-code observation from the field-mapping plan (P5): `ingest/views.py::_verify_secret` — DONE 2026-10-17.**
- **8.1 — Every mutation guard must prove its own mutation landed**
- **8.2 — The standard is enforced mechanically, for all tests, not by convention**
- **8.3 — `make check` is the single Definition of Done**
- **8.4 — Pre-commit and pre-push hooks installed**
- **8.6 — Guard the CI invocation itself**
- **9.1 — Stale `__pycache__` from deleted scratch tests**
- **9.2 — `tests/conformance/test_zzz_probe.py`**
- **10.1 — Role-scoped user management.**
- **10.2 — Create a case manually from the UI.**
- **10.3 — Case `scope`.**
- **10.4 — Case `type`.**
- **10.5 — Case `data classification`.**
- **10.6 — Case `phase` (IR lifecycle).**
- **10.8 — Ingestion-token surface + stale webhook copy (mostly absorbed by §6.16 P4).**
- **10.12 — Ingestion-token lifecycle (§10a–§10c): both outstanding passes discharged 2026-10-19.**
- **11.1 — M1: does `read-only` mean read-only?**
- **11.2 — M3: playbook action secrets are global and rendered in cleartext — DONE 2026-11-01.**
- **11.3 — L1: protocol-relative `href` survives the sanitizer — FIXED 2026-10-17.**
- **M1 (duplicate of §11.1)**
- **L3 — the attach form is visible to read-share viewers.**
- **12.1 — Every UI list was silently truncated at `PAGE_SIZE = 200`, with no pager — FIXED 2026-10-18.**
- **12.2 — The observables-list filter is decorative — FIXED 2026-10-15.**
- **12.3 — No cross-case / correlation surface (AGENTS.md §2 Modules B + C) — SHIPPED 2026-10-18 (read-only Similar panel + correlation-ranked, audited attach; automatic bundling deferred).**
- **  12.5 — Case pages are renderable but not authorable in the UI.**
- **12.5-fu2 — Enumerate cross-tenant 404 for the three page write routes (observation O1).**
- **12.6 — Taxonomy: three cards break the monospace convention for their values — FIXED 2026-10-17.**
- **12.7 — Cases list: make the case title clickable.**
- **12.8 — Case Details (General): inline edits, Tags, Verdict, and enforced close flow — CLOSED 2026-10-19**
- **12.8-fu1 — Independent verification re-run of §12.8 — DISCHARGED 2026-10-17.**
- **12.8-fu3 — Deviation D-N1 RESOLVED 2026-10-18: amended, not implemented.**
- **12.8-fu2 — Security review of the §12.8 surface — DISCHARGED 2026-10-18 (verdict CONDITIONAL PASS).**
- **12.8-fu4 — Clear the §12.8 security-review conditions — DONE 2026-10-19 (M1 and L2 were real; M2 re-graded Medium → Info).**
- **14.5 — Show and remove the alert's current tags.**

## 2026-11-16 — MCP server Phase 0 + Phase 1 — **implemented and verified**

- **Read-only MCP gateway** at `/mcp` and `/mcp/` in the same Daphne/ASGI process as Django +
  Channels. Static-bearer `McpCredential` (Argon2, 12-char indexed prefix, expiry/revocation),
  org-scoped scoping derived from the credential, audit/rate/timeout/row limits, 13 read tools,
  4 resource templates, and 3 prompts. No OAuth, no Phase 2 writes, no raw payloads, no server-side
  LLM, no cross-org superAdmin reads.
- **Settings → Agent access** at `/settings/agent-access`: admin/superAdmin gates, org-bound service
  user, optional expiry, show-once plaintext modal (`Cache-Control: no-store`), revoke, audit rows.
- **Live Daphne lifecycle fix:** Daphne does not send ASGI lifespan. `McpLifecycleApp` starts the
  session manager lazily on the first `/mcp` request and still handles lifespan when present. Covered
  by `tests/conformance/test_mcp_phase0.py::test_mcp_round_trip_without_asgi_lifespan`.
- **CrewAI 1.15.41** smoke in isolated Python 3.13.18 against Daphne 4.2.3: 13 tools discovered,
  `list_cases(limit=5)` returned `is_error=false`; smoke credential revoked.
- **Evidence:** full suite **3773 passed, 3 skipped, 0 failed, 0 errors, 2 subtests passed** in
  891.73s (`/tmp/amalthea-full-pytest.log`); focused suite **167 passed**; `make check` passes.
  Security review **PASS** (`docs/security/SECURITY-2026-11-15-mcp-phase1.md`); independent
  verification **READY — PASS** (`docs/planning/VERIFICATION-2026-11-15-mcp-phase1.md`).
- **Deferred:** Phase 2 proposal-first writes/approvals/auto-posted summaries, Phase 3 OAuth,
  Phase 4 autonomy remain in `TODO.md` §22.

## 2026-11-17 — Fast CI gate repaired (TODO §12.11)

- `.github/workflows/ci.yml` now has two independent jobs, each capped at **5 minutes**:
  **Fast verify** (pinned install, `make check-ci`, lock-currentness) and **Secret scan (full
  history)**. Full suite, Postgres, coverage and pip-audit are local/manual gates and are no
  longer implied by CI step names.
- Added `make check-ci`: static DoD checks plus a 50-test fast conformance subset.
- Optimized `scripts/secret-scan.sh --history` to scan each unique blob with a bounded fixed-string
  candidate pass and exact regex rescan, skipping legacy dependency/cache blobs. The authoritative
  secret check now completes in ~1m50s locally instead of timing out.
- Evidence: CI run `44158684927` on `f8abbf9f` — **success** in **2m24s**; Fast verify **2m20s**,
  secret scan **1m07s**. Local: `make check-ci` 52s / 50 passed, history scan 111s, lock check 105s,
  `tests/unit/test_secret_scan.py` 20 passed.

## 23. Rejected Observables Management (2026-11-22)

> Imported from upstream `992f316d` (2026-11-14). Plan:
> [`PLAN-2026-11-14-rejected-observables.md`](docs/planning/PLAN-2026-11-14-rejected-observables.md).

- [x] **23.1 — Implement a standalone `RejectedObservable` model.**
  `observables/models.py` defines `RejectedObservable` (UUID/timestamps, `owner_org`, `data_type`,
  `normalized_data`, nullable `alert`, reason enum/token, `is_promoted`) with tenant constraints/indexes.
  Entity is audit/suppression-oriented and not part of cross-case observable correlation.

- [x] **23.2 — Integrated Suppression Check.**
  `ingest/observable_rules.py` suppresses extracted candidates when a matching
  `RejectedObservable` exists for the same org/type/normalized value **and** `is_promoted=False`.
  Promoted rows do not suppress extraction, allowing re-surfacing for manual review.

- [x] **23.3 — Administrative Review & Promotion.**
  Rejected-observables list/UI and API promotion endpoints exist. Promotion is idempotent, does not
  auto-create an `Observable`, and marks the row promoted so future ingest can re-surface it.

- [x] **23.4 — Organization-specific visibility.**
  Scoping uses `identity.scoping.org_q`; own-org users see own-org rows, superAdmin can see cross-org.
  Viewer access is denied by API/UI permission checks.

- [x] **23.5 — Promotion Confirmation.**
  UI promotion uses a `<dialog>` confirmation modal (`ui/templates/ui/_rejected_promote_modal_body.html`
  via `ui/_modal.html`), no native browser confirm.

**Verification:** `tests/conformance/test_rejected_observables_api.py` and
`tests/conformance/test_rejected_observables_ui.py` pass (30 passed after promoted-not-suppressed regression).

---

## 2026-11-26 — TODO cleanup: completed items moved out

Moved from `TODO.md` so the tracker contains only open work. Original section IDs are preserved:
historical plans and verification reports still cite the TODO IDs recorded here.

### §2.6 — Restore coverage ≥ 80%
- Closed 2026-11-23. Settings UI conformance added cross-tenant/role guards, org-delete member handling,
  and no-JS/plain-POST admin create role/org-pinning guards in `tests/conformance/test_settings_ui.py`;
  §10.11 nonce-aware token-create tests and observable-list `next_url` sanitization were also updated.
- Evidence: `make check` green; targeted 170 passed; `/tmp/amalthea-full-pytest.log` **4175 passed,
  3 skipped, 15 warnings, 2 subtests in 950.47s**; `coverage report --fail-under=80` → **TOTAL 80%**.

### §2.7 — Phase 12 / T2 test hardening
- Closed 2026-11-23. Added/strengthened guards for delete-reference-then-delete mutations, merge
  children/provenance/idempotency, attachment boundaries, playbook timeout boundaries, synchronous
  run-now execution, prod `SESSION_COOKIE_HTTPONLY`, UI login throttle lockout/reset, and Python-only
  `ui-*` URL smoke coverage.
- Evidence: `make check` green; targeted 71 passed; `/tmp/amalthea-full-pytest.log` **4175 passed,
  3 skipped, 15 warnings, 2 subtests in 947.31s**.

### §6.13 — Ingestion tokens + audit-log viewer
- Done 2026-11-23. Settings → Ingestion tokens ships under Settings → Sources
  (`ui/views/ingestion_tokens.py`, `ui/templates/ui/settings_sources.html`): per-org
  create/revoke/deactivate/activate/delete, show-once secret, org scoping, audit rows. Read-only
  Settings → Audit log added at `ui-settings-audit-log` (`ui/views/audit_log.py`,
  `ui/templates/ui/settings_audit_log.html`), superAdmin-only, filterable/paginated, no mutation/export.
- Conformance: `tests/conformance/test_settings_audit_log.py` plus existing token tests; targeted 53 passed.
  Full suite at the time: **4194 passed, 3 skipped, 15 warnings, 2 subtests**.

### §8.7 — Timestamp-unit wording in plan §7.1
- Done 2026-11-23. `PLAN-2026-10-03-thehive-compatible-mvp.md` §7.1 now states the P10-2 boundary:
  input is epoch-ms; entity JSON output is ISO-8601; timeline/event wire output is epoch-ms.

### §10.9 — Human labels for status vocabularies
- Done 2026-11-23. Added `label`/`display_label` to `CaseStatus`/`AlertStatus` with migrations
  `cases/0025_add_status_label.py` and `alerts/0019_add_status_label.py`; default labels seeded and
  stored `value`/`stage` unchanged for automation/compat. API status JSON exposes `label`,
  taxonomy/API create-update accept `label`, UI renders `status.display_label` / task
  `get_status_display()`, and `TASK_STATUS_CHOICES` labels are human-readable.
- Targeted: `test_t2_p1_surface.py -k status` (4 passed). Full suite: **4194 passed, 3 skipped**.

### §10.11 — Reload no longer mints a second ingestion token
- Fixed 2026-11-23. `settings_token_create` requires a one-shot per-user cache nonce
  (`ui:token-create-nonce:{user}:{nonce}`, 15-minute TTL) rendered in
  `_settings_token_create_form.html`; POST claims it atomically via `cache.delete()`. Replay returns
  409 without minting. Regression: `tests/conformance/test_settings_ingestion_tokens.py::TestTokenCreateNonce`.

### §10.12-fu3 — Paused-token display in Django admin
- Done 2026-11-23. `identity/admin.py` `IngestionTokenAdmin` includes `deactivated_at` in
  `list_display`, `list_filter`, and `readonly_fields`. Test: `tests/conformance/test_admin_ingestion_token.py`.

### §11.5-L2 / §11.5-I1 — Viewer admin guard and log-forging sanitization
- **L2:** viewer role + `is_staff`/`is_superuser` is hard-rejected in `identity/services.py` and
  `User.clean()`; Django admin `has_permission` denies viewer-role users. Test:
  `tests/conformance/test_viewer_admin_guard.py`.
- **I1:** `amalthea/logging.py::SanitizeRequestPathFilter` escapes CR/LF in `django.request`
  messages/args, wired in `amalthea/settings/base.py`. Test:
  `tests/conformance/test_logging_sanitization.py`.

### §12.4 — Bulk actions in the UI
- Shipped. Bulk UI exists for alerts, cases, observables, and case-detail tasks via
  `compat/bulk.py::bulk_patch`; selection controls are hidden until selection; `<dialog>` confirmation
  uses `_modal.html` `confirm_form` (no native `confirm()`); `picker.js` skips the assignee filter in
  `.bulk-action-bar`; alert bulk excludes `Imported`/`Closed`; case bulk blocks `Closed`.

### §12.9 — UI layout/style standardization
- Fixed 2026-11-23. Added `docs/spec/ui-style.md` with reusable 34px control rows, icon-only action
  rules with accessible names, list-table/filter-card conventions, no-native-dialog and severity-not-colour-only
  guidance. Generalized `.action-row` as an alias alongside `.case-actions` in `ui/static/ui/app.css`.

### §12.11 — CI repaired
- Closed 2026-11-16. `.github/workflows/ci.yml` runs two independent 5-minute jobs: `verify`
  (`make check-ci`, lock check) and `secrets` (full-history scanner). `make check-ci` is static checks
  plus a 50-test conformance subset; full suite, Postgres, coverage and pip-audit are local/manual.
  Secret scanner scans each unique blob once and skips legacy dependency/cache blobs. Evidence:
  CI run `44158684927` on `f8abbf9f` success in 2m24s; local `make check-ci` 52s / 50 passed,
  history scan 111s, lock check 105s, `tests/unit/test_secret_scan.py` 20 passed.

### §13.21 — Redundant pagination guards removed
- Done 2026-11-23. Removed `page_obj.paginator`/`page_obj` wrappers where views always pass a
  `Page`: `case_list.html`, `observable_list.html`, `automation_list.html`, `case_share_list.html`,
  `settings_users.html` (admin branch), `tag_list.html`, `sources_list.html`, `playbook_list.html`,
  `settings_sources.html`, `settings_organisations.html`. SuperAdmin per-organisation card path left intact.

### §14.1 / §14.2 / §14.9–14.11 — Alert-tag follow-ups
- **14.1:** UI POST contract uses `tags` (names) + `new_tags` (comma string); `existing_tag_ids` and
  `new_tag_names` removed, so UUID validation is unnecessary.
- **14.2:** `alerts/views.py::alert_tag_add` rejects non-object JSON bodies with 400
  `{"type":"BadRequest","message":"Request body must be a JSON object"}` before parsing.
- **14.9:** truncation message now reads `Showing the first {{ available_tags|length }} tags; type to add others.`
- **14.10:** picker markup uses `<fieldset><legend>Existing tags</legend>` instead of an orphan label.
- **14.11:** picker fetches `PICKER_PAGE_SIZE + 1` distinct rows, drops `Count` annotations and the
  sliced `.count()`, and no longer passes `alert_tags_total`.

### §22 — MCP server for AI agents (Phases 0–4)
- **22.1–22.3:** plan, Phase 0/1 brief, dependency/ASGI/protocol/CrewAI spikes, read-only gateway,
  org-bound `McpCredential`, audit/rate limits, tools/resources/prompts, and Settings → Agent access.
  Security review `docs/security/SECURITY-2026-11-15-mcp-phase1.md` PASS; independent verification
  READY — PASS (23 ACs Met). Full suite then: **3773 passed, 3 skipped**.
- **22.4:** proposal-first writes, `McpActionProposal`, `/approvals` inbox, four-eyes/expiry/idempotency,
  direct labelled `ai-summary` case summaries, rate limits, and UI. Final security re-audit
  `docs/security/SECURITY-2026-11-19-mcp-phase2-final.md` PASS; independent verification
  `docs/reviews/VERIFY-2026-11-19-mcp-phase2-final.md` READY — PASS (37/37 ACs). Full suite:
  **3873 passed, 3 skipped, 15 warnings, 2 subtests**.
- **22.5:** OAuth 2.1 resource-server profile, protected-resource metadata, binding UI, metadata/challenge,
  proxy/SSE/multi-worker hardening, ADR/docs. Security `docs/security/SECURITY-2026-11-20-mcp-phase3.md`
  PASS; verification `docs/planning/VERIFY-2026-11-20-mcp-phase3.md` READY — PASS (55 ACs evaluated).
- **22.6:** `McpOrgPolicy`, shadow-mode evaluation, low-risk allowlist, kill switch, autonomy UI, no
  autonomous closure. Focused suite 284 passed; security
  `docs/reviews/MCP-PHASE4-SECURITY-REVIEW-2026-11-22.md` PASS; verification
  `docs/planning/VERIFICATION-2026-11-22-mcp-phase4-autonomy-144831.md` PASS (42/42 ACs).

### §23 — Rejected Observables Management
- Already recorded above as §23. The TODO stub was removed; no duplicate implementation record added.

### §24 — Alert detail Similar tab
- Implemented 2026-11-25. Lazy Similar tab after Observables and before Raw data, bounded to 20 recently
  closed alerts from SSDEEP/title-gate plus shared stored observables, with count badge and honest truncation.
- Backend: `cases/correlation.py::alerts_similar_to_alert()` and `SimilarAlertMatch`; `ui/views/alerts.py`
  computes the count once, exposes a read-only GET fragment, and shares `_similar_display_rows()` with
  the inline panel. Route `ui-alert-similar` added.
- Gates: 20 new tests, 214 targeted tests green, `make check-fast`, Django/migrations and secret scans clean.
  User-provided full suite on 2026-11-26: **4282 passed, 3 skipped, 15 warnings, 2 subtests in 1188.41s**.
- Verification `docs/planning/VERIFICATION-2026-11-25-alert-similar-tab.md` (all evaluable ACs Met);
  security `docs/security/SECURITY-2026-11-25-alert-similar-tab.md` PASS. No Q24 deviations.

### §25 — Source mapping per-type submappings
- Implemented 2026-11-25. `mapping_config` gains optional v2-only `submappings` keyed by raw top-level
  `payload["type"]`; exact match fully replaces the master config, master fallback otherwise, no nested
  submappings, max 50 keys, key length ≤100. MAP-9 preserved.
- Backend: `ingest/mapping.py::resolve_mapping_config()`, `MappingResolution`, `submapping_count()`,
  recursive v2 validation; webhook, pipeline, remap/preview, and observable-apply paths use the same
  effective config. UI/docs show override counts, raw vs mapped type, MAP-10a.
- Gates: 415 targeted conformance tests green; `make check-fast` green; secret scans clean.
  User-provided full suite on 2026-11-26: **4282 passed, 3 skipped, 15 warnings, 2 subtests in 1188.41s**.
  The full static gate was subsequently satisfied in `c14b8311`.
- Verification `docs/planning/VERIFICATION-2026-11-25-source-mapping-submappings.md` (full pytest Met;
  MAP-10a and shallow-copy/strip deviations recorded); security `docs/security/SECURITY-2026-11-25-submappings.md` PASS (7/7).

### §12.1-fu1 — Observable list COUNT performance measured on Postgres
- Closed 2026-11-26. `docs/verification/VERIFY-2026-11-26-observable-count-performance.md` records a
  100k-row benchmark against the user-provided PostgreSQL 14.24 endpoint, with baseline and post-index
  `EXPLAIN (ANALYZE, BUFFERS)` plans.
- Added `benchmark_observable_count` (`observables/management/commands/benchmark_observable_count.py`)
  and tightened `observable_list` so the unfiltered `COUNT` is computed only when a filter is active;
  pagination edge-case tests pin both query shapes.
- Baseline decision was `index-candidate` (three page cases above the 500 ms p95 threshold). Added
  `obs_data_upper_trgm_idx` on `UPPER(data::text)` with `gin_trgm_ops` plus a Postgres-only migration;
  final p95 is below threshold for every case and the planner uses the trigram index for selective
  `icontains` matches.
- Also corrected the historical JSONB GIN migrations, which emitted invalid btree DDL with
  `gin_jsonb_ops`, while keeping SQLite migration-compatible.
- Gates: `make check` passed; `127 passed, 1 skipped` across index and pagination suites. Full pytest
  was not run per the standing user instruction. `VERIFY-2026-10-18-ui-pagination.md` Q7 and
  `REVIEW-2026-10-18-ui-pagination.md` O1 are updated to resolved.

### §6.16-fu1 + §6.16 P7 — Global search measurement and realtime/HTMX breadth
- Closed 2026-11-26. Plan: `docs/planning/PLAN-2026-11-26-section6-realtime-and-search.md`.
- **Search measurement:** `query/management/commands/benchmark_global_search.py` plus shared helpers in
  `core/db_benchmark.py` measure 18 count/page shapes at 100k rows/entity on PostgreSQL 14.24 with
  `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)`. Evidence:
  `docs/verification/VERIFY-2026-11-26-global-search-performance.md` and `/tmp/global-search-*.json`.
  Final realistic p95 values are all below the 500 ms threshold. Earlier runs justified per-field
  trigram indexes; the adoption deviation and residual stress breaches are recorded in
  `docs/spec/deviations.md`.
- **Realtime:** added `/ws/org/<org_id>/` with server-side owner-org publish, auth before accept,
  `4401/4404/4000` close codes, cross-org superAdmin audit, and count-only case presence with Redis
  HMAC members. Spec: `docs/spec/realtime.md`.
- **HTMX:** scoped partials for alert/case/observable lists, dashboard fragments, and selected
  case-detail mutations; plain GET/POST fallback and CSRF preserved.
- **Regressions fixed:** case timeline publishes and `insertBefore` pins restored in `live.js`;
  presence ping/disconnect frames no longer fire on join; dev/test presence store shared per process.
  A user-run full suite later exposed 17 failures, all remediated: SQLite-safe expression GIN DDL,
  seed-safe migration dependencies, restored delete modals in bulk list branches, canonical HTMX
  filter URLs, restored full index-audit tests, and `db_index=False` on search-order FK left prefixes.
- Evidence: `docs/verification/VERIFY-2026-11-26-section6-realtime-and-search.md` (§1.1 records the
  full-suite failure and remediation) and `docs/reviews/REVIEW-2026-11-26-section6-realtime-and-search.md`
  (no new High/Medium; one accepted Low dev-secret HMAC fallback).
- Gates: `make check` green (`151 source files`); post-remediation regression suite `291 passed,
  1 skipped`; user's final full pytest run green (`4390 passed, 3 skipped, 15 warnings, 2 subtests
  passed`). The implementation agent did not run full pytest.

### §12.3-fu1 — Automatic ingest-time alert bundling
- Closed 2026-11-26 after the user accepted deviations W63-16 and W63-17. Plan:
  `docs/planning/PLAN-2026-11-26-auto-ingest-bundling.md`; implementation brief:
  `docs/planning/IB-2026-11-26-auto-ingest-bundling.md`.
- Added per-org `CorrelationRule` (`cases/models.py`, `cases/migrations/0029_correlation_rule.py`) with
  `enabled=False` default, `correlation_key`/`shared_observable` modes, 1..60 minute window, and DB
  CHECK constraints. Added the Settings → Correlation UI with admin/superAdmin guards, break-glass
  audit, kill-switch help on source pages, and keyboard/dark-theme-compliant markup.
- Implemented the ingest-time service in `cases/correlation.py`: replay/already-linked/tenant/rule/source
  skips, bounded correlation-key and shared-observable candidate queries, server-time windows, atomic
  re-fetch with `select_for_update()`, merge, `record_alert_bundled()` ledger entry, and no partial rows
  on refusal. `ingest/views.py` adds the fail-soft `auto_bundle` response contract; no payload or
  exception text is exposed.
- Verified with `test_auto_ingest_bundling.py` (25 passed), `test_auto_ingest_bundling_settings.py`
  (16 passed), focused/regression suites, Postgres-focused suites against the `.env` dev database
  (`135 passed, 1 skipped`), and the `.env`-backed Postgres benchmark (`accept-no-index`; p95
  226.813/14.566/81.022 ms; all indexed-seek checks pass). Full user-run pytest is green:
  `4441 passed, 3 skipped, 15 warnings, 2 subtests passed in 1508.09s`.
- Accepted deviations: **W63-16** (Postgres chose equivalent indexes instead of the two plan-named
  indexes) and **W63-17** (verifier/QA/security agents unavailable; work done manually and labelled).
  **W63-18** is resolved via `POSTGRES_TEST_DB_NAME` + `--reuse-db` in the dev database.
  **W63-19** is resolved by implementation commit `72c52e6f`, which supplies the plan’s commit-hash evidence.
- Full-suite guard failures found during verification (enum/FK inventories, UI route inventories,
  `fa-link` subset CSS) were remediated. The dashboard layout regression introduced by `235bc004`
  was also repaired while preserving the live chip and HTMX partial refresh, with DOM-structure and
  partial-root regression tests. Evidence:
  `docs/verification/VERIFY-2026-11-26-auto-ingest-bundling.md`,
  `docs/verification/VERIFY-2026-11-26-auto-ingest-bundling-performance.md`, and
  `docs/reviews/REVIEW-2026-11-26-auto-ingest-bundling.md`.

### §13.1 — Split `cases/views.py` into a `cases/views/` package
- Closed 2026-11-26. Plan: `docs/planning/PLAN-2026-11-26-cases-views-modularization.md`; implementation
  brief: `docs/planning/IB-2026-11-26-cases-views-modularization.md`.
- Converted the 2,990-line monolith into a `cases/views/` package with `_common.py` plus 13 domain
  modules and a compatibility-only `__init__.py`. All 105 top-level definitions, 42 `@api_view`
  handlers, 71 route names/order, and the 44-name `__all__` are preserved; `cases/urls.py` is
  byte-identical.
- The only test edits are the `parse_timestamp` patch target in `tests/conformance/test_errors.py`
  and the `cases/views/` wire-boundary allowlist/matcher in
  `tests/conformance/test_wire_boundary.py`.
- Verification: AST comparison against `HEAD:cases/views.py` reports no missing, extra, or changed
  definitions and no decorator drift; import smoke passed; targeted suites **634 passed**;
  `make check` passed (ruff, format, mypy over 168 files, Django/migrations/CSS/playbook gates);
  `scripts/secret-scan.sh --tracked` clean; `git diff --check` clean. User-provided full pytest log
  `/tmp/amalthea-full-pytest.log` is green: **4444 passed, 3 skipped, 15 warnings, 2 subtests passed
  in 681.75s**.
- Deviations **D-13.1-1 through D-13.1-5** are recorded in the approved plan; no new deviation.
- Implementation commit: `14e108b8`, which supplies the plan’s commit-hash evidence.

### §13.2 — Split `ui/taxonomy_views.py` into taxonomy-view modules
- Closed 2026-11-27. Plan: `docs/planning/PLAN-2026-11-27-taxonomy-views-modularization.md`; implementation
  brief: `docs/planning/IB-2026-11-27-taxonomy-views-modularization.md`.
- Converted the 787-line module into `ui/taxonomy_views/` with `_common.py`, `case_statuses.py`,
  `alert_statuses.py`, `observable_types.py`, `terms.py`, and a compatibility-only `__init__.py`.
  All 20 functions, 3 constants, 12 decorated handlers, and 12 route names are preserved;
  `ui/urls.py`, `ui/views/taxonomy.py`, and `ui/views/__init__.py` remain byte-identical.
- No test edits were needed. Verification: AST comparison showed no missing, extra, changed, or
  decorator-drifted definitions; targeted suites **241 passed**; `make check` passed; secret scan and
  `git diff --check` clean. User-provided full pytest log `/tmp/amalthea-full-pytest.log` is green:
  **4444 passed, 3 skipped, 15 warnings, 2 subtests passed in 675.92s**.
- Deviations **D-13.2-1 through D-13.2-4** are recorded in the approved plan; no new deviation.
- Implementation commit: `a65a3f20`, which supplies each plan’s commit-hash evidence.

### §13.3 — Split `ui/views/cases.py` into sibling modules
- Closed 2026-11-27. Plan: `docs/planning/PLAN-2026-11-27-ui-case-views-modularization.md`; implementation
  brief: `docs/planning/IB-2026-11-27-ui-case-views-modularization.md`.
- Split the 1,274-line module into `case_list.py`, `case_edit.py`, `case_actions.py`, and
  `case_shares.py`; `ui/views/cases.py` is now a compatibility re-export shim. All 24 functions,
  `logger`, and 18 `ui-case-*` routes are preserved; `ui/urls.py` and `ui/views/__init__.py` remain
  byte-identical.
- No test edits were needed. Verification: AST comparison showed no missing, extra, changed, or
  decorator-drifted definitions; route resolution confirmed all 18 handlers; targeted suites
  **553 passed**; `make check` passed; secret scan and `git diff --check` clean. User-provided full
  pytest log `/tmp/amalthea-full-pytest.log` is green: **4444 passed, 3 skipped, 15 warnings, 2
  subtests passed in 675.92s**.
- Deviations **D-13.3-1 through D-13.3-6** are recorded in the approved plan; D-13.3-5 and D-13.3-6
  were discovered during implementation.
- Implementation commit: `a65a3f20`, which supplies each plan’s commit-hash evidence.

### Extra — Case ledger modularization (approved as “§13.4”)
- Closed 2026-11-27. Plan: `docs/planning/PLAN-2026-11-27-ledger-modularization.md`; implementation
  brief: `docs/planning/IB-2026-11-27-ledger-modularization.md`.
- Replaced `cases/ledger.py` with `cases/ledger/` containing `event_log.py` (`append_timeline_event`),
  `read.py` (`events_after`), and a compatibility `__init__.py` with `__all__`. The direct-create
  choke point now lives at `cases/ledger/event_log.py`; the two guard tests were updated to the new
  writer path and publisher module.
- Verification: AST comparison showed both functions unchanged; direct-create literal occurs only in
  the new writer file; targeted suites **246 passed**; post-`__all__` guard recheck **3 passed**;
  `make check` passed (mypy over 170 files); secret scan and `git diff --check` clean. User-provided
  full pytest log `/tmp/amalthea-full-pytest.log` is green: **4444 passed, 3 skipped, 15 warnings, 2
  subtests passed in 675.92s**.
- Numbering correction: this work was approved as §13.4, but `TODO.md` §13.4 is the `alerts/views.py`
  split; that item remains open. Deviations **D-13.4-1 through D-13.4-6** are recorded in the plan,
  with D-13.4-5 updated to document the required `__all__`.
- Implementation commit: `a65a3f20`, which supplies each plan’s commit-hash evidence.

### §13.4 — Split `alerts/views.py` into an `alerts/views/` package
- Closed 2026-11-27. Plan: `docs/planning/PLAN-2026-11-27-alerts-views-modularization.md`; implementation
  brief: `docs/planning/IB-2026-11-27-alerts-views-modularization.md`.
- Replaced the 782-line module with `_common.py`, `alerts.py`, `observables.py`, `merge.py`, `bulk.py`,
  `procedures.py`, `statuses.py`, `tags.py`, `comments.py`, and a compatibility `__init__.py`. All 30
  functions, 15 decorated functions (14 routed handlers), 21 route names and 11 `__all__` entries are
  preserved; `alerts/urls.py` is unchanged.
- Guard path/doc updates were limited to `tests/conformance/test_realtime_org.py`,
  `test_unknown_fields.py` and `test_wire_boundary.py`.
- Verification: AST comparison showed no missing, extra, decorator-drifted or changed definitions;
  targeted suites **292 passed in 281.49s**; `make check`, `git diff --check` and secret scan clean.
  User-provided full pytest log `/tmp/amalthea-full-pytest.log` is green: **4464 passed, 3 skipped,
  15 warnings, 2 subtests passed in 675.28s**.
- Implementation commit: `6b47c4be` (`refactor: complete section 13 modularization backlog`).

### §13.5 — Split `ingest/mapping.py` into `ingest/mapping/`
- Closed 2026-11-27. Plan: `docs/planning/PLAN-2026-11-27-mapping-engine-modularization.md`;
  implementation brief: `docs/planning/IB-2026-11-27-mapping-engine-modularization.md`.
- Replaced the 842-line module with `jsonpath.py`, `values.py`, `config.py`, `apply.py`,
  `correlation.py`, and a compatibility `__init__.py` exporting 24 names. All original top-level
  symbols remain available; the 17-name external import surface is unchanged.
- Added `tests/conformance/test_mapping_engine_characterization.py` (20 tests) before the move and
  reran it unchanged after the move. Targeted suites **459 passed, 7 warnings in 96.58s**;
  `make check`, `git diff --check` and secret scan clean. Same green full pytest log applies.
- Deviations **D-13.5-1 through D-13.5-3** are recorded in the plan: user overrode the §13.4 gate,
  `__all__` additions are additive, and the characterization test was added.
- Implementation commit: `6b47c4be` (`refactor: complete section 13 modularization backlog`).

### §13.6 — Split `core/serializers.py` by domain
- Closed 2026-11-27. Plan: `docs/planning/PLAN-2026-11-27-serializers-modularization.md`.
- Replaced the 720-line module with `_common.py`, `alerts.py`, `cases.py`, `observables.py`,
  `identity.py`, `taxonomy.py`, `automation.py`, and a 30-name compatibility `__init__.py`. AST check
  showed all 30 functions present with no body changes.
- `tests/conformance/test_wire_boundary.py` now recognizes `core/serializers/` and asserts
  `is_wire_boundary("core/serializers/cases.py")`. Targeted suites **513 passed in 250.64s**;
  `make check`, `git diff --check` and secret scan clean. Same green full pytest log applies.
- Deviations **D-13.6-1 and D-13.6-2** are recorded in the plan: additive private helper exports and
  `procedure_json` ownership in `taxonomy.py`.
- Implementation commit: `6b47c4be` (`refactor: complete section 13 modularization backlog`).

### §13.7 — Split `ui/views/automation.py`
- Closed 2026-11-27. Plan: `docs/planning/PLAN-2026-11-27-automation-ui-modularization.md`.
- Replaced the 688-line module with `playbook_config.py`, `playbooks.py`, and a compatibility
  `__init__.py` with 12 exports. AST check showed 11/11 functions present with no body changes.
- Targeted suites **203 passed, 2 subtests passed in 188.64s**; `make check`, `git diff --check`
  and secret scan clean. Same green full pytest log applies.
- Deviation **D-13.7-1** is recorded in the plan: explicit additive `__all__`.
- Implementation commit: `6b47c4be` (`refactor: complete section 13 modularization backlog`).

### §13.8 — Split `identity/views.py` into organisation and user views
- Closed 2026-11-27. Plan: `docs/planning/PLAN-2026-11-27-identity-views-modularization.md`.
- Replaced the 617-line module with `common.py`, `organisations.py`, `users.py`, and a compatibility
  `__init__.py` with 19 exports. AST check showed 18/18 functions present with no body changes.
- Targeted suites **492 passed in 227.67s** plus tenant org/user subset **44 passed, 59 deselected**;
  `make check`, `git diff --check` and secret scan clean. Same green full pytest log applies.
- Deviation **D-13.8-1** is recorded in the plan: additive `__all__` expansion.
- Implementation commit: `6b47c4be` (`refactor: complete section 13 modularization backlog`).

### §13.9 — Split `ui/views/observables.py`
- Closed 2026-11-27. Plan: `docs/planning/PLAN-2026-11-27-observable-ui-modularization.md`.
- Replaced the 726-line module with `observables.py`, `case_observables.py`, and a compatibility
  `__init__.py` with 12 exports. AST check showed 11/11 functions present with no body changes.
- Targeted suites **281 passed in 348.69s** plus tenant observable subset **7 passed, 96 deselected**;
  `make check`, `git diff --check` and secret scan clean. Same green full pytest log applies.
- Deviation **D-13.9-1** is recorded in the plan: explicit additive `__all__`.
- Implementation commit: `6b47c4be` (`refactor: complete section 13 modularization backlog`).

### §13.10 — Split `ui/views/settings.py`
- Closed 2026-11-27. Plan: `docs/planning/PLAN-2026-11-27-settings-ui-modularization.md`.
- Replaced the 594-line module with `settings_home.py`, `settings_orgs.py`, `settings_users.py`, and a
  compatibility `__init__.py` with 9 exports. AST check showed 8/8 functions present with no body changes.
- Targeted settings/identity suites **322 passed**, tenant settings subset **44 passed, 59 deselected**,
  and URL/viewer/fk smoke suites **65 passed**; `make check`, `git diff --check` and secret scan clean.
  Same green full pytest log applies.
- Deviation **D-13.10-1** is recorded in the plan: explicit additive `__all__`.
- Implementation commit: `6b47c4be` (`refactor: complete section 13 modularization backlog`).

### §13.11 — Decision not to split `query/engine.py`
- Closed 2026-11-27. Current file is **759 lines** but cohesive: field specs, Q building, sorting and
  execution around a stable public `QueryEngine` surface.
- No DSL growth or new public surface justifies the move risk. Target modules (`fields.py`,
  `filters.py`, `execution.py`) remain documented only if the query DSL expands later.
- No code change, no deviation.

### §13.12 — Split `tests/conformance/test_tenant_scoping.py` by resource
- Closed 2026-11-27. Plan: `docs/planning/PLAN-2026-11-27-tenant-scoping-test-modularization.md`.
- Replaced the 3,702-line module with `tests/conformance/test_tenant_scoping/` containing
  `helpers.py`, `test_core.py`, `test_routes.py`, `test_regressions.py`, `test_ui.py`, and `__init__.py`.
- All shared factories, route allow-lists and discovery helpers moved to `helpers.py`. AST comparison
  showed 24/24 classes/functions present with no body changes; collection parity is **103 tests**.
- Full package run **103 passed in 187.90s**; `make check`, `git diff --check` and secret scan clean.
  Same green full pytest log applies.
- Deviations **D-13.12-1 and D-13.12-2** are recorded in the plan: additive ruff suppressions to keep
  the original local migration import pair, and no compatibility module at the old test path.
- Implementation commit: `6b47c4be` (`refactor: complete section 13 modularization backlog`).

### §13.15 — Split `cases/correlation.py`
- Closed 2026-11-27. Plan: `docs/planning/PLAN-2026-11-27-correlation-modularization.md`.
- User-provided final full `pytest` log is green: **4464 passed, 3 skipped, 15 warnings, 2 subtests passed in
  670.27s (0:11:10)**. The three skips are the known Postgres-only cases; warnings are pre-existing naive-datetime
  and CSS-token warnings.
- The P3 trigger was met: auto-bundling grew the audited 518-line module to 1,215 lines. Replaced it with
  `_constants.py`, `_types.py`, `similarity.py`, `bundling.py`, and a compatibility `__init__.py` exporting
  all 21 original definitions plus `merge_alert_into_case`.
- AST comparison against `HEAD:cases/correlation.py` showed **15/15** classes/functions and **5/5** constants
  present with no body or value changes. Patch-forward smoke confirmed historical `cases.correlation.*`
  targets still affect the owning submodules.
- Targeted suites **177 passed in 98.27s** across correlation, fuzzy/similar alerts, auto-bundling, observable
  linkage and MCP tools; consumer import smoke passed. `make check`, `git diff --check` and secret scan clean.
- Deviation **D-13.15-1** is recorded in the plan: a `ModuleType` subclass forwards assignments so old
  `monkeypatch.setattr("cases.correlation.*")` targets remain effective.
- Implementation commit: `6b47c4be` (`refactor: complete section 13 modularization backlog`).

### §13 P3 — reviewed and closed as no-action
- Closed 2026-11-27 after reassessment. No code changes for these items; their stated triggers were not met.
- **13.13 `cases/models.py`:** 677 audited lines, 806 current. Model-module splits risk migration/app-registry
  churn; reopen only if the case domain grows substantially.
- **13.14 `observables/extractor.py`:** 570 audited lines, 585 current. Extraction/normalization/linking remains
  cohesive; reopen only when a new extraction stage is added.
- **13.16 `ui/views/ingestion_sources.py`:** 1,172 audited and current lines; not next touched. Reopen when
  preview/apply or source-detail work changes this module.
- **13.17 `observables/views.py`:** 488 audited lines, 555 current. Small growth; reopen when observable-type or
  suggestion UI work touches it.
- **13.18 `identity/services.py`:** 471 audited lines, 511 current. Shared locking logic remains cohesive; reopen
  when next modified.
- **13.19 `ui/static/ui/app.src.css`:** 1,396 audited lines, 1,591 current. Cohesive Tailwind source; no component
  CSS churn justifies splitting. Preserve `make css-check` and the `@source` contract.
- **13.20 templates:** `taxonomy.html` 647 → 726 lines and `_tab_observables.html` 479 → 484 lines. Prefer partials
  only when those templates are next edited.
- No deviations for these no-action items. The final full `pytest` after all §13 changes was green:
  **4464 passed, 3 skipped, 15 warnings, 2 subtests passed in 670.27s (0:11:10)**.
- Commit: `6b47c4be` (docs closeout only for these no-action items).

### §15 — Alert observables follow-ups
- Implemented 2026-11-27. Plan: `docs/planning/PLAN-2026-11-27-alert-observables-followups.md`.
- **15.7:** `alerts/views/observables.py` now serves GET and POST on `alert/<id>/observable`; GET returns
  200 with the existing `observable_json` list, tenant-scoped by `_resolve_alert_scoped`. API spec, authz
  matrix and tenant route discovery were updated.
- **15.8:** decided not to add `AlertObservable.source_path`; no migration. The link plus canonical
  `raw_payload` and mapping config are sufficient until a concrete migration-backed provenance wave exists.
- **15.10:** `FieldWarning` no longer stores/renders raw warning values. Structured warnings use
  `value_preview: "[redacted]"` and `value_fingerprint: sha256:<16>`; free text uses the fingerprint. UI,
  API/data-model specs, deviations and the security review were updated.
- Targeted suites **859 passed in 412.55s**; `make check`, `git diff --check` and secret scan clean.
- Deviation **D-15.1** records the additive fingerprint key while retaining the historical key.
- User-owned full `pytest` for this change is green: **4470 passed, 3 skipped, 15 warnings, 2 subtests passed in 630.05s (0:10:30)**; skips and warnings are the known pre-existing Postgres-only and naive-datetime/CSS-token cases.
- Implementation commit: `76e1e4e3`.

### §11.4 — Procedure audit and flash-message hygiene
- Implemented 2026-11-27. Plan: `docs/planning/PLAN-2026-11-27-section-11-4-procedure-audit-and-flash-hygiene.md`.
- **L1:** case-scoped procedure attachment now goes through `cases.procedures.attach_case_procedure` for
  both the UI and API, single and bulk. Each created procedure writes one `AuditLog` row via
  `identity.audit.record_procedure_change` and one `procedure-attached` case ledger entry via
  `cases.ledger.append_timeline_event`. Audit and ledger metadata contain only ids and ATT&CK fields.
- **I1:** bulk case/task/alert updates and autonomy-policy validation no longer flash raw exception text;
  details go to logs and the analyst sees stable messages. User-facing domain validation messages were
  deliberately preserved.
- Targeted suites **331 passed in 482.71s** plus **97 passed in 87.49s**; `make check` green.
- Final user-run full `pytest` is green: **4511 passed, 3 skipped, 15 warnings, 2 subtests passed in 718.65s**; implementation commit `76e1e4e3`.

### §12.12 — Fuzzy-similarity follow-ups
- Implemented 2026-11-27. Plan: `docs/planning/PLAN-2026-11-27-section-12-12-fuzzy-followups.md`.
- **fu2:** `ALERT_FUZZY_MAX_TEXT_SIZE` (default 256 KiB) truncates text before `ppdeep.hash`;
  `ALERT_FUZZY_MAX_CASE_SIGNALS` (default 50) caps Similar-tab case signals, reducing the worst case
  to 25,000 comparisons. Async/cached computation and Postgres timing remain deferred.
- **fu3:** `ALERT_FUZZY_EXTRA_VOLATILE_KEYS` plus an opt-out UUID/timestamp/epoch scalar-value heuristic
  removes vendor-specific noise. Changing canonicalization settings requires `--force` backfill.
- **fu4:** command help and runbook document that `--force` preserves stale hashes on recomputation
  failure, list sorting can collapse order-significant arrays, and `--clear-on-failure` is the explicit
  opt-in to blank such hashes.
- **fu5:** `make lock` / `make lock-check` now delegate to the existing `scripts/lock.sh`; no regeneration
  was run here.
- **fu6:** cross-org merge refusal feedback is pinned to an error message, never a success banner.
- Targeted suites **89 passed in 74.87s**; broader integration selection **415 passed in 309.49s**; `make check`, `git diff --check`, secret scan clean.
- Final user-run full `pytest` is green: **4511 passed, 3 skipped, 15 warnings, 2 subtests passed in 718.65s**; implementation commit `76e1e4e3`.

### §10 — Open follow-ups (custom fields, webhook pre-auth, token hardening)
- Implemented 2026-11-27. Plan: `docs/planning/PLAN-2026-11-27-section-10-open-followups.md`.
- **10.7-fu1:** `cases/custom_fields.py` is now the single coercion/update service for the UI and
  `PATCH|PUT /api/v1/case/{id}`; the wire decoder lives at the boundary in
  `core/serializers/cases.py`, so services see internal keys only. API writes validate existing
  case-scoped value ids, reject invalid types/foreign ids/malformed items as 400, and emit the same
  `custom-field-updated` ledger event.

  Independent record: `docs/verification/VERIFY-2026-11-27-case-custom-field-api-parity.md`.
- **10.10:** `WEBHOOK_PREAUTH_RATE_IP_PER_MIN` (`AMALTHEA_WEBHOOK_PREAUTH_IP`, 600/min default,
  fail-closed in production) adds `wh:preauth:ip:{ip}:{window}` before token lookup. The post-auth
  source/IP/token budgets are unchanged, so bad secrets cannot starve a legitimate sender.
- **10.12-fu1/fu2:** token creation and last-token deletion lock the parent `IngestionSource` row
  inside their transactions; the per-token webhook bucket hashes the prefix. The 12-char prefix is
  unchanged (no migration) and its 3-retry collision window is accepted/documented.
- **10.12-fu4:** the lifecycle helper no longer orphans feed rows, the active-state Revoke action is
  pinned, and foreign-source creation plus mid-transaction rollback are tested.
- Evidence: focused combined suites **156 passed in 84.69s**; final user-run full suite **4511 passed,
  3 skipped, 15 warnings, 2 subtests passed in 718.65s**; `make check`, `git diff --check` and secret
  scan clean. Overall verification:
  `docs/verification/VERIFY-2026-11-27-section-10-followups.md`.
- The first user-run full suite found only a wire-boundary leak in the new service; decoding was
  moved to the serializer boundary and the final full suite is green.
- Deferred: a real Postgres concurrency harness for the M1 race (SQLite cannot exercise
  `select_for_update`); implementation commit `76e1e4e3`.

### §7 — Delivery workflow and CSS pipeline closeout
- Implemented 2026-11-28. Plan: `docs/planning/PLAN-2026-11-28-section-7-delivery-standards.md`.
- **7.1 / R11:** `AGENTS.md §7` and `docs/spec/delivery-standards.md` require every AC to record its
  failure mode and the probe/mutation that proves the evidence can fail. The existing
  `tests/conformance/_mutation.py` / `test_mutation_standard.py` mechanism remains the enforcement
  backbone.
- **7.2:** delivery standard adds a domain-expert gate table for plan, implementation, verification,
  and handoff, with reviewer, decision and residual risk per phase.
- **7.3:** subagent report contract added: the final message must contain the promised report; a task
  id or bare “done” is insufficient and the planner must resume the same task to request it.
- **7.4:** verified the already-shipped Tailwind split from
  `PLAN-2026-10-19-ui-layout-standardization.md`: `app.src.css` is the sole input, `make css`
  regenerates `app.css`, `css-check` byte-compares to a temp file, and `source(none)` plus explicit
  `@source` declarations prevent repo-wide phantom utilities. ADR-003 and deviation W63B-3 now mark
  the original limitation superseded.
- **7.5:** base-commit reproduction procedure added for “pre-existing/unrelated” claims; otherwise
  the claim is “unverified”. Full suite is the final gate; targeted subsets are diagnostics only.
- Evidence: `tests/conformance/test_delivery_standards.py` pins all rules and the CSS invariants with
  synthetic negative controls; focused suite **216 passed in 33.97s**; final user-run full suite
  **4528 passed, 3 skipped, 15 warnings, 2 subtests passed in 696.86s**. Overall verification:
  `docs/verification/VERIFY-2026-11-28-section-7-delivery-standards.md`.
- Implementation commit: `d79ee587`.

### §Open items without open questions — alert tags and orphaned attachment routes
- Implemented 2026-11-28. Plan:
  `docs/planning/PLAN-2026-11-28-non-question-open-items.md`.
- **14.4** closed as moot: the global tag catalog decision in
  `PLAN-2026-11-24-alert-tag-picker-parity.md` already settled picker scope.
- **14.6** alert tag writes now use `alerts.tagging.add_alert_tags` /
  `remove_alert_tags`: UI and API mutations share one transaction with an alert-targeted
  `AuditLog` row and, for linked alerts with real changes, one case `tags-changed` timeline event.
  No-op writes add neither audit nor timeline rows.
- **14.7** stale plan reference corrected; supported `/api/v1/alert/<id>/tag` observability contract
  documented; UI/API audit, linked/unlinked ledger and failure-mode probes added. `/tag/add`
  documentation remains deferred with §14.8.
- **Orphaned routes** removed: `ui-case-attachment-list` and `ui-case-attachment-detail` URLs,
  views, exports and the standalone template are gone. Case-detail Attachments tab remains the
  viewer-readable evidence surface; deviation updated with the typed-URL compatibility note.
- Evidence: focused suite **114 passed in 119.74s** plus tenant route suite **15 passed in 108.65s**;
  R11 probes patch out the audit write and ledger call and assert the real behavior disappears.
  Final user-run full suite **4530 passed, 3 skipped, 15 warnings, 2 subtests passed in 708.44s**.
  Overall verification:
  `docs/verification/VERIFY-2026-11-28-non-question-open-items.md`.
- Implementation commit: `b762bb84`.

### Moved from `TODO.md` during the 2026-11-28 open-only cleanup
- **§7.5 incident narrative (now a standing rule).** A 2026-10-15 subagent called
  `test_case_description_renders_as_markdown` “pre-existing/unrelated”, but its template refactor had
  deleted both the case **description** and **ingestion-warnings** blocks from
  `ui/templates/ui/_tab_general.html`. Only feature-specific subsets had been run, so collateral
  damage survived review. Both blocks were restored and the warnings block gained its first test.
  The three resulting rules are now binding in `AGENTS.md §7` and
  `docs/spec/delivery-standards.md`: reproduce on the base commit before claiming “pre-existing”
  (otherwise “unverified”), run the full suite as the final gate, and diff-review removed template
  blocks against positive assertions.
- **§10.7 Custom tab closeout evidence.** The missing Custom tab shipped 2026-11-03 under
  `PLAN-2026-11-02-case-custom-fields-tab.md`: conditional on at least one
  `CaseCustomFieldValue`, placed after General with a count, editable via a plain-POST modal, and
  `GET /api/v1/case/{id}` returned ordered `customFields`. Evidence at the time: 65 targeted tests
  and `make check` green; full suite green on worktree `4bab358` (**3305 passed, 3 skipped**).
  Independent verification and API write parity closed 2026-11-27 under §10.7-fu1.
- **§11.4 accepted-info notes.** The P3 review’s “Fixed in P3 (no action)” items were the bounded /
  quadratic bulk procedure loop (`MAX_BULK_PROCEDURES = 100` plus hoisted `getlist`) and undefined
  CSS tokens (fixed and guarded). The “Accepted (Info)” items were the missing lazy-loading cursor
  cue and the `aria-label` on the Monaco menu button; source:
  `docs/reviews/REVIEW-2026-10-12-ui-completeness-p3.md` §§62–63, 246.
- Cleanup plan: `docs/planning/PLAN-2026-11-28-todo-cleanup.md`. Verification:
  `docs/verification/VERIFY-2026-11-28-todo-cleanup.md`. Implementation commit: `ad9c4e75`.

### Stale priority rows removed
- §10.1 role-scoped user management (record already in the 2026-10-20 COMPLETED entry), §12.1-fu1,
  §12.4, §6.13, §10.9, §10.11, §12.9, §22, §23, §24, and §25. §10.12-fu3 and §14 subitems were closed
  individually.
- 2026-11-28 cleanup: stale priority rows for §10.12-fu1/fu2/fu4, §13 and orphaned attachment routes
  were removed after their detailed entries/check boxes were confirmed closed.

### §10.12-fu1-residual — Postgres token reap race harness
- Closed 2026-11-28. Plan: `docs/planning/PLAN-2026-11-28-pg-token-reap-race-harness.md`.
  Verification: `docs/verification/VERIFY-2026-11-28-pg-token-reap-race-harness.md`.
- Added `tests/conformance/test_ingestion_token_concurrency_pg.py` with real Postgres races for
  create-wins and delete-wins ordering. The harness uses event coordination, `pg_stat_activity`
  lock-wait checks, separate thread-local connections, and strict failure-mode mutation coverage.
- `settings_token_create()` now handles `IngestionSource.DoesNotExist` from `_lock_source()` by
  re-provisioning the validated source and retrying under a fresh lock; exhaustion has a dedicated
  message. `_lock_source()` semantics are unchanged.
- Evidence: SQLite targeted suite **58 passed, 3 skipped in 65.56s**; Postgres harness **3 passed, 1
  warning in 54.88s** using `.env` credentials with `POSTGRES_TEST_DB_NAME="$POSTGRES_TEST_NAME"`
  and `--reuse-db` for the remote `pg_hba.conf` restriction. `make check`, ruff, `git diff --check`
  and secret scan clean. Final user-run full suite **4533 passed, 6 skipped, 15 warnings, 2 subtests
  passed in 704.44s**.
- Implementation commit: `038f1360`.
