# TODO — Amalthea

Open work only. Shipped work and closed-item history live in [`COMPLETED.md`](./COMPLETED.md).
Last updated: 2026-12-07 — §26 implemented, verified (Pass, 8/8 ACs) and security-hardened; awaiting commit/push. §14 closed.
Latest user-run full suite: **4654 passed, 8 skipped, 15 warnings, 2 subtests passed in 710.62s (0:11:50)**
The priority table below is the source of truth for open work.

---

## 🎯 NEXT HIGHEST-IMPACT ITEMS (Priority Order)

Ordered by impact on the analyst: daily IR loop first, then deployment security, then engineering
hygiene.

| Priority | Item | Description | Impact |
|----------|------|-------------|--------|
| **1** | **§8.5 — Mutation coverage scope** | Mutation tool, contracts and acceptance bar are undefined. | **None** — engineering hygiene. |
| **2** | **§26 — RDAP enrichment script** | Implemented and verified (Pass, 8/8 ACs); security follow-ups adopted; awaiting commit/push. | **Low.** |

---


## §8 — Standards

- [ ] **8.5 — Extend mutation coverage to the remaining contract assertions.** `Low` — Postponed
  2026-11-23: scope is not clearly defined (which mutation tool, which contracts, what acceptance
  bar). Revisit only with a concrete contract-assertion gap or mutation-testing target.



## §26. Enrichment playbook script — RDAP domain lookup (added 2026-11-24)

Status: **IMPLEMENTED + VERIFIED 2026-12-07 (Pass, 8/8 ACs; 27 tests). Security audit follow-ups adopted (tenant guard, sanitized error). Awaiting commit/push.**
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

### 26.5 Resolved decisions (operator answers, 2026-12-07)

1. **Q1 — Delivery:** script **plus** a seeded **inactive** `"RDAP domain lookup"` playbook in the
   default organisation (`trigger_event="observable.created"`). Operators activate it per deployment.
2. **Q2 — Output:** **enrich the observable** — merge a structured block under
   `Observable.enrichment_data["rdap"]` (preserving existing keys) and still return the plain-text
   summary for `output_log`/timeline.
3. **Q3 — RDAP discovery:** IANA DNS bootstrap + HTTPS host allowlist. Confirmed.
4. **Q4 — Type scope:** `domain` only. Confirmed.
5. **Q5 — Failure policy:** do **not** fail the run. Save a note that the lookup failed — store
   `enrichment_data["rdap"] = {"ok": false, "error": …, "checked_at": …}` and return a compact
   failure line that the feedback loop appends to the case timeline.

### 26.6 Verification and next action

- Independent verification: **Pass** — 8/8 ACs met, 0 deviations. Report:
  `docs/verification/VERIFY-2026-12-07-rdap-domain-lookup.md`.
- Security audit follow-ups (post-verification addendum in the same report): adopted a tenant guard on
  the enrichment write (`playbook_org_id`) and sanitized the unsafe-URL error; rejected swallowing
  `observable.save` failures. R11 probes confirmed both new tests fail when their guard is removed.
- Module tests: **27 passed** (`tests/conformance/test_rdap_domain_lookup.py`); `make check` green.

Next action: commit and push (operator approval required), then move §26 to `COMPLETED.md` with the
test/command evidence. The full suite is user-owned; the next run should report 4656 tests.
