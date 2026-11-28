# TODO — Amalthea

Open work only. Shipped work and closed-item history live in [`COMPLETED.md`](./COMPLETED.md).
Last updated: 2026-11-28 — completed history purged from this file; deferred follow-ups recorded as
open items. Latest user-run full suite: **4530 passed, 3 skipped, 15 warnings, 2 subtests passed in
708.44s**. The priority table below is the source of truth for open work.

---

## 🎯 NEXT HIGHEST-IMPACT ITEMS (Priority Order)

Ordered by impact on the analyst: daily IR loop first, then deployment security, then engineering
hygiene.

| Priority | Item | Description | Impact |
|----------|------|-------------|--------|
| **1** | **S3 + S5 + M3 residual** | API login per-account lockout / `XFF` trust; attachment aggregate caps and extension-from-content-type; accepted same-org cleartext playbook secrets awaiting a policy decision. | **Medium (security)** |
| **2** | **§8.5 — Mutation coverage scope** | Mutation tool, contracts and acceptance bar are undefined. | **None** — engineering hygiene. |
| **3** | **§14.3 / 14.8 / 14.12 — Alert tag follow-ups** | Idempotency contract, fate of `/alert/{id}/tag/add`, and approval-gated `.swp` history purge. | **Low.** |
| **4** | **§16.6 — Empty-payload edge** | `{}` renders instead of “No raw data yet.” | **Low.** |
| **5** | **Deferred follow-ups** | Postgres token-reap harness and fuzzy-similarity timing/config decisions. | **Low.** |
| **6** | **§26 — RDAP enrichment script** | Backlog blocked on Q1–Q5 confirmation. | **Low.** |

---

## Security follow-ups

- [ ] **S3 — API login hardening.** Add per-account lockout on `POST /api/v1/login` and stop trusting
  a client-supplied `X-Forwarded-For` header for throttling decisions. Needs a policy decision on
  lockout thresholds/duration and trusted-proxy configuration before implementation.
- [ ] **S5 — Attachment aggregate controls.** Add aggregate file-count/byte caps and derive stored
  extensions from validated content type. Decisions still needed: per-request vs per-case limits,
  status codes/batch semantics, canonical MIME-to-extension map, display-name behavior, and whether
  existing blobs are backfilled.
- [ ] **M3 residual — same-org cleartext secrets.** The tenant-scoping work shipped, but playbook
  secrets remain visible in cleartext to same-org users. Needs a secret-reference/masking policy.

## §8 — Standards

- [ ] **8.5 — Extend mutation coverage to the remaining contract assertions.** `Low` — Postponed
  2026-11-23: scope is not clearly defined (which mutation tool, which contracts, what acceptance
  bar). Revisit only with a concrete contract-assertion gap or mutation-testing target.

## §10.12 — Token follow-up residue

- [ ] **10.12-fu1-residual — Postgres concurrency harness for the last-token reap race.** The code
  fix shipped (`_lock_source()` serialises create/delete on the parent feed row), but SQLite cannot
  exercise `select_for_update()`. Add a real Postgres harness that races token creation against feed
  deletion and proves no token is silently lost and no FK violation leaks to the caller.

## §12.12 — Fuzzy-similarity deferrals

- [ ] **12.12-perf — Postgres timing and async/cached computation.** Bounds shipped, but Postgres
  timing measurement and async/cached Similar-tab computation were explicitly deferred.
- [ ] **12.12-sort-config — per-source list-sort configuration.** Scalar-list sorting can collapse
  order-significant arrays; per-source configuration remains a future decision.

## §14 — Alert tag follow-ups

### P2 — correctness and API contract

- [ ] **14.3 — Reconcile the documented idempotency with the actual 400.**
  The add endpoint documentation claims re-linking an existing tag is a no-op, but the API returns
  400 for an existing name. Choose one contract: true idempotency returning 201/the unchanged tag
  set, or document the 400 as intentional. Add a test pinning the decision.
- [ ] **14.8 — Decide the fate of the redundant `/alert/{id}/tag/add` endpoint.** The route is
  undocumented, unused by the UI (which posts to the UI view), and duplicates POST-on-`/tag`.
  Prefer removing it unless a consumer needs it; if kept, document it and add it to the API/test
  contract. If removed, update `tests/conformance/test_tenant_scoping/` route enumeration.

### P3 — polish and housekeeping

- [ ] **14.12 — Purge the historical editor swap file.** `*.swp` is committed in `.gitignore`
  (`8fb33229`) and no swap files are tracked, but a `.swp` blob (`a54d3f2c…`) remains in git history.
  Purging rewrites 72+ commits on public `main`; requires explicit maintainer/user approval and
  coordination before following `SECURITY.md`.

## §16 — Source detail

- [ ] **16.6 — Decide the empty-payload edge.** An alert whose `raw_payload` is the default `{}`
  renders `{}` in `<pre>` rather than the “No raw data yet.” empty state (the plan never specified
  this case). Low priority; either show `{}` intentionally or treat a falsy payload as empty.
  Verifier observation (a).

## §26. Enrichment playbook script — RDAP domain lookup (added 2026-11-24)

Status: **BACKLOG — open questions below; defaults proposed, not yet confirmed.**
Scope: one deploy-only script plus tests/docs; no schema, API, or UI change.

### 26.1 Summary

Add `automation/scripts/rdap_domain_lookup.py` following the ADR-011 script contract
(`NAME` / `DESCRIPTION` / `TRIGGER_HINT`, `run(**values) -> str`). When a playbook with
`trigger_event="observable.created"` and `config.action_path="rdap_domain_lookup"` fires for an
observable whose `observable_type` is `domain`, the script performs an HTTPS RDAP lookup and returns
a bounded plain-text summary — registrar, creation date, computed domain age, expiry date, and
registration status — via the existing `AutomationRun.output_log` → case timeline feedback loop.

### 26.2 Goals

- Reuse the existing script loader/executor and feedback loop; no new endpoint, model, or migration.
- Skip non-domain observables with a short explanatory line instead of failing the run.
- Use HTTPS only, with bounded timeout/response size and no caller-supplied URLs.
- Keep CI offline: mock the bootstrap and RDAP responses in tests.
- No secrets in the script; any future configuration must come from environment variables.

### 26.3 Non-goals

- No write to `Observable.enrichment_data`; structured JSON storage is open question Q2.
- No seeded/auto-enabled playbook unless Q1 chooses one; no UI changes.
- No RDAP lookup for `ip`, `url`, `fqdn`, or `mail` observables unless Q4 expands the scope.
- No new third-party dependency; prefer the standard library for HTTP and JSON.

### 26.4 Tasks and acceptance criteria

- **T1 — Script.** Add `automation/scripts/rdap_domain_lookup.py` with module metadata and
  `run(**values) -> str`. Normalise the `observable` value to a lowercase hostname, gate on
  `observable_type == "domain"`, fetch RDAP over HTTPS, and return a compact summary.
  - **AC1.1:** `python manage.py list_playbook_scripts` discovers `rdap_domain_lookup`.
  - **AC1.2:** A non-domain observable returns a short skip line and makes no HTTP request.
  - **AC1.3:** A valid mocked RDAP response produces a summary with registrar, created date,
    computed age in days, expiry date, and status, bounded well under `MAX_OUTPUT_BYTES`.
  - **AC1.4:** Missing or malformed RDAP data produces a compact failure line, no traceback.
- **T2 — Network safety.** Resolve the RDAP server from an HTTPS IANA DNS bootstrap document,
  allowlist the resolved host, refuse redirects to non-allowlisted hosts, cap timeout and response
  body, and validate the domain value so it cannot become an internal/SSRF target.
  - **AC2.1:** No plain HTTP, arbitrary URL, or redirect outside the allowlist is followed.
  - **AC2.2:** No secret or credential is embedded in code, tests, or docs.
- **T3 — Tests.** Add offline conformance coverage for discovery, the type gate, normalisation,
  success summary, malformed response, network failure, and SSRF/allowlist guards.
  - **AC3.1:** All RDAP tests pass with mocked HTTP and no live network.
- **T4 — Docs.** Update the `docs/spec/automation.md` runbook example to mention the new script
  and record the resolved answers from §26.5 here.
  - **AC4.1:** Docs describe how to configure the playbook and the no-secrets rule.

### 26.5 Open questions (defaults proposed, unconfirmed)

1. **Q1 — Delivery:** script only, or also add a seeded inactive playbook? Default: **script only**.
2. **Q2 — Output:** plain-text `output_log` summary, or structured `enrichment_data` JSON?
   Default: **plain text only**; structured storage needs a separate write path.
3. **Q3 — RDAP discovery:** IANA DNS bootstrap + allowlisted RDAP host, or a public resolver such
   as `rdap.org`? Default: **IANA bootstrap + allowlist**.
4. **Q4 — Type scope:** `domain` only, or also `fqdn` / `url`? Default: **`domain` only**.
5. **Q5 — Failure policy:** return a short failure line and keep the run `Success`, or raise
   `ActionError` so the run is `Failed`? Default: **raise `ActionError`** for lookup/parse failure;
   simple skip line for non-domain observables.

### 26.6 Next action

Confirm or correct Q1–Q5, then implement T1→T4 in order. Record any deviation from the answers in
this section before merge.
