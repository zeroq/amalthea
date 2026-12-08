# PLAN — §8.5 Extend mutation coverage to the remaining contract assertions

- **Status:** Implemented 2026-12-07 — pending independent verification
- **Date:** 2026-12-07
- **Owner:** planner
- **Closes:** `TODO.md` §8.5
- **Binding inputs:** `AGENTS.md` §7; `docs/spec/delivery-standards.md` §1 (R11);
  `tests/conformance/_mutation.py`; `tests/conformance/test_mutation_standard.py`
- **Decisions taken (operator, 2026-12-07):**
  1. **Approach A only** — extend the in-repo, mechanically enforced R11 mechanism. Do **not** add a
     third-party mutation engine in this wave.
  2. **Initial contract set** — the eight critical invariants listed in §5.5.
  3. **Future tool-tier bar (recorded, not built)** — if a mutation engine is ever added, its gate is
     **zero surviving mutants on changed lines**. This plan records the policy; it adds no tool.

---

## 1. Summary

Today R11 ("a passing AC is only evidence once its failure mode is demonstrated") is enforced
**mechanically for schema guards only**. Behaviour contracts — webhook idempotency, escalation
atomicity, tenant scoping, SSRF refusal, audit rollback, ledger events, dedupe, mapping — rely on
ad-hoc probes written by hand and remembered by reviewers. Nothing requires those probes to exist, to
be named consistently, or to still be non-vacuous.

This plan extends the existing mechanism instead of adopting a mutation engine:

1. A checked-in **contract registry** names the critical contracts, the test that proves each one, and
   the guard that proves that test can fail.
2. A **behaviour-mutation helper** patches a mechanism, proves the patch landed, restores it, and
   fails loudly if it did not.
3. The existing **AST standard** learns to analyse behaviour guards and to resolve registry entries, so
   a registered contract with a missing or vacuous guard fails `make check-ci`.

The result: the eight critical contracts carry an always-on, mechanically enforced failure-mode proof,
with no new dependency and no measurable runtime cost.

## 2. Goals

- G1. Make "the contract test can fail" a **mechanical** property for the eight critical contracts,
  not a documentation convention.
- G2. Reuse the existing `_mutation.py` / `test_mutation_standard.py` design and vocabulary so there is
  one mental model (mutate → prove the mutation landed → assert the consequence).
- G3. Keep the gate **fast and dependency-free**: it runs inside the normal conformance suite and
  `make check-ci`; no network, no new pinned package.
- G4. Make adding a new critical contract a one-line registry entry plus its guard, enforced by tests.

## 3. Non-goals

- **No mutation tool** (`mutmut`, `cosmic-ray`, etc.) in this wave. Decision A.
- **No numeric mutation score** and no coverage of every assertion in the 172 conformance files. The
  bar is "every *registered* contract has a non-vacuous guard," expanded deliberately over time.
- **No product code changes.** This is test/standard plumbing; if a guard reveals a real defect, that
  becomes a separate TODO item, not a silent fix in this wave.
- **No CI budget increase.** The standard stays in the fast gate.
- **No Postgres-only behaviour.** Guards run on the default SQLite test settings, like the rest of the
  conformance suite.
- **No tool-tier implementation.** The "zero surviving mutants on changed lines" policy is recorded in
  §11 for a future wave.

## 4. Current state (facts that shape the design)

- `tests/conformance/_mutation.py` implements verified **schema** mutations and raises
  `MUTATION DID NOT LAND` when the DDL did not move.
- `tests/conformance/test_mutation_standard.py` parses the guards module with `ast` and requires every
  `test_mutation_*` there to both mutate and verify; six negative self-tests pin the analyser.
- `test_no_unverified_schema_mutation_anywhere` already parses **every** conformance file, so a
  file-wide AST pass is an established, cheap pattern.
- Ad-hoc behaviour probes already exist, e.g.
  `tests/conformance/test_alert_tag_add_regressions.py::test_failure_mode_probe_without_audit_write`
  and `..._without_case_event`. They are not registered, uniformly named, or analysed.
- 172 conformance files / ~67.5k test LOC; full suite ~12 min; CI budget 5 min. Full tool-based
  mutation is infeasible as a gate (see §3).

## 5. Design

### 5.1 Contract registry — `tests/conformance/contracts.py` (new)

```python
@dataclass(frozen=True)
class Contract:
    id: str  # stable slug, e.g. "webhook-idempotency"
    summary: str  # one line, analyst-readable
    test: str  # node id of the contract test: "tests/conformance/x.py::test_y"
    guard: str  # node id of the guard: "tests/conformance/x.py::test_mutation_y"


CONTRACTS: tuple[Contract, ...] = ...
```

Rules (enforced in §5.3):
- `id` is unique and stable; it is the key used in verification reports.
- `test` and `guard` are plain pytest node ids (`path::function`, no parametrisation).
- The guard function name **must** start with `test_mutation_` so it is discoverable and greppable.
- Both paths must exist and both functions must be defined in the named file.

### 5.2 Behaviour-mutation helper — `tests/conformance/_behaviour_mutation.py` (new)

```python
@contextmanager
def behaviour_mutation(target: str, replacement: object) -> Iterator[None]:
    """Patch `target` (a dotted path to an existing attribute) and refuse to pass unless it landed."""
```

Contract of the helper:
1. Resolve the **longest importable module prefix** plus the remaining attribute path, so both
   `ingest.pipeline.resolve_source_ref` and `alerts.tagging.AuditLog.objects.create` work.
2. `hasattr` the target; raise a clear error if it does not exist (a typo must not silently no-op).
3. Set the attribute, then `assert getattr(parent, name) is replacement` — the "mutation landed"
   check, mirroring `MUTATION DID NOT LAND`.
4. On exit, restore the original (and delete the shadowing attribute when it was inherited), then
   assert the original is back. A failed restore fails the guard.
5. Never touches the network, the filesystem, or real credentials.

A second helper `method_mutation(owner, name, replacement)` is optional sugar for class attributes;
the dotted-path helper is the required interface.

### 5.3 Standard extension — `tests/conformance/test_mutation_standard.py`

Additive changes; the existing schema tests and negative self-tests stay.

- Extend `SELF_VERIFYING_HELPERS` with `behaviour_mutation` (and `method_mutation` if added). Calling
  one satisfies the "mutation + verified" requirements by construction.
- When the mutation is a behaviour helper, require a **consequence assertion**: at least one
  `assert` or `pytest.raises` in the guard that is not merely a read-back of the patched name and is
  not a tautology (`assert True` / `assert 1`). This is the difference between "the patch landed" and
  "the contract test can fail."
- Resolve registry node ids by parsing the named file (no imports of test modules; no fixture side
  effects).
- New tests:
  - `test_contract_registry_is_well_formed` — non-empty, unique ids, guards named `test_mutation_*`.
  - `test_every_contract_resolves_to_a_test_and_a_guard` — both node ids resolve to a real function.
  - `test_every_registered_guard_satisfies_the_standard` — parametrised over `CONTRACTS`.
  - `test_every_mutation_guard_in_the_suite_is_analysed` — widen discovery to every
    `test_mutation_*` under `tests/conformance/`, not just the schema module. (Currently a guard in
    another file is invisible to the standard.)
  - `test_the_behaviour_standard_rejects_vacuous_guards` — negative controls: patch-and-assert-nothing;
    helper name only in a comment/string; tautology assert; patch a nonexistent target; restore not
    checked. Plus two positive controls so the analyser cannot degenerate into rejecting everything.

### 5.4 Where guards live

Guards are **colocated with the contract test** that owns the relevant fixtures, not centralised. This
keeps setup local and reuses existing factories. The registry is the index; the standard is the
enforcer. The two existing ad-hoc probes are adopted (renamed to `test_mutation_*`) rather than
duplicated.

### 5.5 The initial eight contracts

| # | `id` | Contract (observable) | Contract-test anchor | Guard mutation (candidate mechanism) |
|---|---|---|---|---|
| 1 | `webhook-idempotency` | A replayed payload is accepted but not re-stored (one row). | `test_webhook_hardening.py::test_a_replay_is_accepted_but_not_re_stored` | Replace `Alert.objects.get_or_create` in `ingest.pipeline` with create-only → replay errors/duplicates. |
| 2 | `escalation-atomicity` | Escalating an alert records the case and its `alert-imported` timeline entry. | `test_mvp_loop.py::test_mvp_loop_ingest_escalate_extract` | No-op `append_timeline_event`; assert the case exists without its ledger evidence (a half-written escalation). |
| 3 | `observable-dedupe` | Canonicalization + `(data_type, data_hash)` uniqueness collapse duplicates; a case-sensitivity flip re-hashes existing rows. | `test_observable_rehash.py` / `test_observable_hashing.py` | Replace `canonical_value` with identity; assert a duplicate is admitted or the re-hash does not occur. |
| 4 | `tenant-scoping` | A cross-org row is denied (404/empty), never leaked. | `tests/conformance/test_tenant_scoping/` read contract | Drop one org filter; assert the foreign row becomes visible. |
| 5 | `automation-ssrf-guard` | `assert_safe_url` refuses private/metadata targets; redirects are re-validated; output is capped. | `test_automation_executor.py::test_a_host_that_resolves_into_private_space_is_refused` | Replace `assert_safe_url` with a no-op; assert the private target is dialled (fake opener). |
| 6 | `audit-rollback` | A failed audit insert rolls back the status mutation. | `test_ui_p2_wiring.py::test_alert_status_audit_failure_rolls_back` | Replace the view's `transaction.atomic` with `nullcontext` and let the audit fail; assert the status change now persists. |
| 7 | `ledger-event` | Every mutation appends its case/alert timeline event. | ledger assertion in the tag/case contract tests | No-op `append_timeline_event`; assert the event is absent (existing probes adopted). |
| 8 | `mapping-correlation` | A configured JSON-path populates the alert's `correlation_key`. | `test_correlation_key_derivation.py::test_correlation_key_derived_from_mapping_config_flat` | Replace `extract_correlation_key` with an empty result; assert the stored alert has an empty key. |

The exact contract-test node id and patch target are filled in by the implementer and made real by
`test_every_contract_resolves_to_a_test_and_a_guard`. If a chosen guard turns out to be an equivalent
mutation (cannot fail), the contract's mechanism is re-chosen — the registry entry is not weakened.

## 5.6 Implementation record (2026-12-07)

Delivered files:

- `tests/conformance/_behaviour_mutation.py` — `behaviour_mutation(target, replacement)`, resolving
  the longest importable module prefix so both module functions and manager methods
  (`ingest.pipeline.Alert.objects.get_or_create`) work. It asserts the patch landed, restores
  inherited attributes with `delattr`, and raises on a missing target or failed restore.
- `tests/conformance/contracts.py` — `Contract` + `CONTRACTS` with the eight entries below.
- `tests/conformance/test_mutation_standard.py` — recognises `behaviour_mutation`, requires a
  consequence assertion, resolves every registry entry, and analyses **every** `test_mutation_*` under
  `tests/conformance/`. Negative and positive controls were added for the behaviour analyser.
- Eight guards, colocated with their contract tests (see §5.5).
- `docs/spec/delivery-standards.md` §1 — documents the registry and helper.
- `Makefile` — `tests/conformance/test_mutation_standard.py` added to `CI_SMOKE_TESTS`.

Evidence:

- `test_mutation_standard.py`: **255 passed**.
- Eight guards + standard together: **263 passed**.
- `make check`: green. `make check-ci`: **309 passed**.
- R11 neutralisation probe: replacing `behaviour_mutation` with a no-op made **all eight guards
  fail** (8 failed); the helper was then restored byte-identically.

### Deviations from the draft

1. **Escalation anchor moved** from `test_mvp_loop_automation.py` to
   `test_mvp_loop.py::test_mvp_loop_ingest_escalate_extract`, which is the real end-to-end
   escalation test. The guard no-ops the ledger write and shows the case is left without its
   `alert-imported` evidence. **Residual risk:** the guard proves the ledger half of the contract,
   not the `@transaction.atomic` decorator itself (a decorator applied at import cannot be mutated
   meaningfully from a test).
2. **Audit-rollback mutation corrected.** The first attempt (audit → no-op) did not make the
   contract test fail, because with a successful audit the status still changes. The guard now drops
   the view's transaction wrapper (`nullcontext`) while the audit fails; the status persists, so the
   contract's "stays New" assertion can fail. This is the correct failure mode.
3. **Only the ledger probe was adopted/renamed.** The other existing probe
   (`test_failure_mode_probe_without_audit_write`) belongs to the tag-add audit event, not the
   status-rollback contract, so it was left unchanged.
4. **`method_mutation` not needed.** The dotted-path helper handles manager methods, so the optional
   second helper in §5.2 was not added.
5. **No new delivery-standards needles.** The existing `test_delivery_standards.py` passed unchanged
   after the spec edit (16 passed), so no guard change was required.


## 6. Data model / API / UI

Not applicable. This plan adds test infrastructure only: one registry module, one helper module, and
standard extensions. No database, endpoint, or template changes. If a guard exposes a product defect,
it is filed as a separate item with its own plan; it is not fixed here.

## 7. Phases, tasks, and acceptance criteria

Every AC states its **failure mode** and how that failure mode is demonstrated, per delivery-standards
§1.

### Phase 0 — Foundations

- **T0.1** Add `tests/conformance/_behaviour_mutation.py` with `behaviour_mutation`.
  - **AC0.1 (statement):** Patching an existing dotted target changes it, and the helper raises if the
    target is absent or the patch does not take.
  - **Failure mode:** A typo'd target silently no-ops and the guard "passes" without mutating anything.
  - **Evidence:** unit tests in `test_mutation_standard.py` (or a small dedicated conformance test).
  - **Failure-mode demonstration:** call the helper with a nonexistent path and with a replacement that
    fails the identity check; assert `AssertionError`. Also patch a real attribute and assert the
    original is restored after exit.
- **T0.2** Add `tests/conformance/contracts.py` with the registry shape and the eight entries.
  - **AC0.2:** The registry is importable, ids are unique, and each entry has a summary.
  - **Failure mode:** Duplicate ids or a malformed entry makes the index ambiguous.
  - **Evidence:** `test_contract_registry_is_well_formed`.
  - **Failure-mode demonstration:** temporarily duplicate an id; the test fails; restore.

### Phase 1 — Standard extension

- **T1.1** Teach `analyse_guard` about `behaviour_mutation` and the consequence-assertion rule.
  - **AC1.1:** A guard that patches via the helper and asserts a contract outcome is accepted; one
    that patches and asserts nothing (or only `assert True`) is rejected.
  - **Failure mode:** A patch-only "guard" is counted as evidence, recreating the round-3 loophole in
    behaviour form.
  - **Evidence:** `test_the_behaviour_standard_rejects_vacuous_guards` (negative + positive controls).
  - **Failure-mode demonstration:** neuter the consequence rule; the negative controls start passing;
    restore.
- **T1.2** Registry resolution and suite-wide guard discovery.
  - **AC1.2:** Every registry entry resolves to a real test and a real `test_mutation_*` guard; every
    `test_mutation_*` anywhere under `tests/conformance/` is analysed.
  - **Failure mode:** An entry points at a deleted/renamed guard, so the contract is no longer proven.
  - **Evidence:** `test_every_contract_resolves_to_a_test_and_a_guard`,
    `test_every_mutation_guard_in_the_suite_is_analysed`.
  - **Failure-mode demonstration:** delete/rename one guard; the resolution test fails; restore.

### Phase 2 — The eight guards

- **T2.1–T2.8** Add (or adopt and rename) one `test_mutation_*` guard per contract in §5.5.
  - **AC2.x (each):** The guard patches the named mechanism, proves the patch landed, and asserts the
    contract's failure appears (e.g. duplicate admitted, foreign row visible, private target dialled,
    event missing).
  - **Failure mode:** Removing the guard leaves the contract test unproven; a vacuous guard is rejected
    by the standard.
  - **Evidence:** the guard itself, registered in `contracts.py`.
  - **Failure-mode demonstration:** for each guard, run it with the helper neutered (patch becomes a
    no-op) and confirm the guard fails; restore. The planner records the command and result per guard
    in the verification report.
  - **Adoption note:** contracts 6 and 7 reuse the existing probes in
    `test_alert_tag_add_regressions.py`; they are renamed to `test_mutation_*` and registered, not
    duplicated.

### Phase 3 — Wiring, docs, and close-out

- **T3.1** Run the standard inside the fast gate.
  - **AC3.1:** `make check-ci` executes the standard test file; a vacuous or missing guard turns CI red.
  - **Failure mode:** The standard exists but is not invoked, so it cannot block anything.
  - **Evidence:** `Makefile` `CI_SMOKE_TESTS` includes `tests/conformance/test_mutation_standard.py`
    (or `check-ci` runs it explicitly); removal makes CI miss a seeded vacuous guard.
  - **Failure-mode demonstration:** add a deliberately vacuous guard in a scratch file, run
    `make check-ci`, observe failure; delete it.
- **T3.2** Document the mechanism in `docs/spec/delivery-standards.md` §1 and the module docstrings.
  - **AC3.2:** The spec names `contracts.py`, `_behaviour_mutation.py`, and the registry workflow.
  - **Failure mode:** A future contributor adds a contract without a guard because the process is
    undocumented.
  - **Evidence:** spec diff + the delivery-standards conformance guard (if it pins headings, extend it).
  - **Failure-mode demonstration:** the existing delivery-standards guard fails when the new required
    section/needle is removed; restore.
- **T3.3** Close §8.5: move it to `COMPLETED.md` with the verification report and test evidence.
  - **AC3.3:** `TODO.md` has no §8 open item; `COMPLETED.md` links the verification report.
  - **Failure mode:** The item stays open or is closed without evidence.
  - **Evidence:** diff + `rg` for §8.5.
  - **Failure-mode demonstration:** the TODO-closeout guard (if any) or `rg '8\.5' TODO.md` returns no
    open item after the change.

## 8. Security

- No new network calls, no new dependency, no secrets. Guards patch in-process attributes and run
  under the test settings.
- Guards must not log or persist credentials; the existing `secret-scan` and executor redaction remain
  the boundary.
- A guard that patches a security control (tenant filter, SSRF guard, secret verifier) must assert the
  **negative** outcome (the control is bypassed) and then restore, so the mutation cannot leak into
  another test. The helper's restore assertion is the safety net.
- No production settings or `.env` values are read.

## 9. Testing strategy

- **Unit-level:** helper semantics (patch landed / missing target / restore) and analyser semantics
  (accept sound, reject vacuous) with negative and positive controls.
- **Registry-level:** well-formedness, uniqueness, resolvability.
- **Suite-wide:** every `test_mutation_*` under `tests/conformance/` is analysed; the existing
  `test_no_unverified_schema_mutation_anywhere` continues to forbid unverified schema edits.
- **Gate:** `make check-ci` includes the standard; `make check` and the full suite remain the final
  gate (full suite is user-owned).
- **R11:** each task's failure mode is demonstrated by mutation of the mechanism or the analyser, and
  recorded in `docs/verification/VERIFY-2026-12-07-mutation-coverage.md`.

## 10. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Guards become shallow (patch + tautology) | False confidence, the exact failure R11 exists to stop | Consequence-assertion rule + negative controls + review |
| Patching internals makes tests brittle | Guard breaks on refactor, gets deleted | Patch the narrowest mechanism; assert observable outcome; registry forces re-resolution |
| Registry drifts from real tests | Contract silently unproven | Resolution test fails closed on missing/renamed nodes |
| Guard side effects leak between tests | Flaky suite | Helper restores and asserts restoration; guard-local patches only |
| Scope creep into every assertion | Months of work | Explicit non-goal; registry expands deliberately |
| Guard exposes a real product defect | Scope confusion | File a separate TODO item; fix under its own plan/ACs |

## 11. Deferred policy — future tool tier

If a mutation engine is later added (e.g. `cosmic-ray`, preferred for test selection and a session
store), the operator-set bar is: **zero surviving mutants on changed lines**. That policy is recorded
here so a future plan does not re-litigate it. It is not implemented in this wave, adds no dependency,
and does not affect the 5-minute CI budget.

## 12. Open questions

None blocking. Resolved at implementation: the escalation anchor is `test_mvp_loop.py`, the mapping
anchor is `test_correlation_key_derivation.py`, and `method_mutation` was not needed because the
dotted-path helper covers manager methods.

## 13. Domain-expert gate

| Phase | Reviewer | Decision | Notes / residual risk |
|---|---|---|---|
| Plan | planner | Approved 2026-12-07 (operator: proceed) | Design reuses R11; no product change; scope bounded by the registry |
| Implementation | qa-tester (planner-recovered after interruption) | Complete | Guards patch in-process only; no product code changed |
| Verification | verifier | Pending | Each AC needs its failure-mode demonstration; see §5.6 evidence |
| Handoff | planner | Pending | TODO/COMPLETED/verification must agree |

## 14. Handoff

On approval, the implementation brief is:

- **Files to create:** `tests/conformance/_behaviour_mutation.py`,
  `tests/conformance/contracts.py`.
- **Files to edit:** `tests/conformance/test_mutation_standard.py`,
  `tests/conformance/test_alert_tag_add_regressions.py` (rename two probes),
  `docs/spec/delivery-standards.md` §1, `Makefile` (`CI_SMOKE_TESTS`),
  the eight contract-test files (add one guard each where missing).
- **DoD:** `make check` green; `make check-ci` green; `test_mutation_standard.py` green with the eight
  registry entries; full suite user-run green; verification report with per-guard failure-mode evidence.
- **Deviation rule:** any deviation is recorded in this plan before merge, per delivery-standards.
