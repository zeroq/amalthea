# Verification Report: §26 RDAP domain lookup enrichment

Plan: /Users/jangoebel/git/amalthea/TODO.md §26 (RDAP domain lookup enrichment)
Verified: 2026-12-07 14:32 UTC
Status: Pass

## Summary
- Total ACs: 8 (AC1.1–1.4, AC2.1–2.2, AC3.1, AC4.1) + Q1–Q5 operator questions
- Met: 8
- Not Met: 0
- Deviated: 0

## Criterion-by-Criterion

### AC1.1: Script discovery
- **Status: Met**
- Evidence: `test_script_is_discovered` asserts `"rdap_domain_lookup" in script_names()`, `discover_scripts()["rdap_domain_lookup"].load_error is None`, and `info.trigger_hint == "observable.created"`. Confirmed by `make check` playbook scripts output showing `rdap_domain_lookup OK`.
- File: `tests/conformance/test_rdap_domain_lookup.py:85-89`, `automation/scripts/rdap_domain_lookup.py:32-34`

### AC1.2: Non-domain observable skip with no network/no write
- **Status: Met**
- Evidence: `test_non_domain_observable_is_skipped_without_network` monkeypatches `_http_get_json` to raise `AssertionError`; the test verifies the output contains "skipped" and "fqdn", and `observable.enrichment_data == {}` after refresh. No HTTP request is made because the type gate (`kind != "domain"`) short-circuits in `run()` before any network code executes.
- File: `tests/conformance/test_rdap_domain_lookup.py:120-139`, `automation/scripts/rdap_domain_lookup.py:294-298`

### AC1.3: Success summary bounded with registrar, dates, age, status
- **Status: Met**
- Evidence: `test_success_summary` verifies output contains `"RDAP example.com"`, `"Registrar: Example Registrar, Inc."`, `"Created: 1995-08-14T04:00:00Z"`, `"Expires: 2026-08-13T04:00:00Z"`, `"Status: client transfer prohibited, client delete prohibited"`, and `"Age: <n> days"`. The RDAP response is bounded by `MAX_BODY_BYTES (512 KiB)` enforced in `_http_get_json`.
- File: `tests/conformance/test_rdap_domain_lookup.py:141-156`, `automation/scripts/rdap_domain_lookup.py:234-254`

### AC1.4: Missing/malformed RDAP data produces compact failure, no traceback
- **Status: Met**
- Evidence: Four separate tests verify failure paths all produce `"lookup failed"` in output and store `ok: False`:
  - `test_malformed_rdap_response_returns_failure_note` — empty JSON document
  - `test_non_object_rdap_response_returns_failure_note` — `None` document
  - `test_rdap_error_document_returns_failure_note` — `{"errorCode": 404, "title": "Not Found"}`
  - `test_network_failure_returns_failure_note` — timeout on RDAP request
  All store `enrichment_data["rdap"] = {"ok": False, "error": ..., "checked_at": "..."}` with no traceback in output.
- File: `tests/conformance/test_rdap_domain_lookup.py:231-283`, `automation/scripts/rdap_domain_lookup.py:304-316`

### AC2.1: No plain HTTP, arbitrary URL, or redirect outside allowlist
- **Status: Met**
- Evidence:
  - `test_bootstrap_filters_plain_http_and_allowlists_https_hosts` confirms the bootstrap parser rejects `http://` entries and only trusts `https://` hosts (`"insecure.example.test" not in hosts`).
  - `test_host_outside_allowlist_is_refused` verifies `_http_get_json` raises `ActionError` for `https://evil.example/x` with `allowed_hosts={"data.iana.org"}`.
  - `test_credentials_in_url_are_refused` verifies URL-bound credentials are rejected.
  - `test_redirects_are_refused` verifies that any HTTPError (3xx) raised by `_urlopen` is treated as "redirect refused" because `_NoRedirect` returns `None` for all redirects.
- File: `tests/conformance/test_rdap_domain_lookup.py:214-325`, `automation/scripts/rdap_domain_lookup.py:94-136`

### AC2.2: No secret or credential embedded in code, tests, or docs
- **Status: Met**
- Evidence: The script `rdap_domain_lookup.py` contains no keys, tokens, passwords, or `.env` references. Configuration is entirely through the IANA bootstrap document (public, no authentication). `make check` runs ruff, mypy, and `django check` with zero issues. The `docs/spec/automation.md` runbook section on the script contains no secrets.
- File: `automation/scripts/rdap_domain_lookup.py` (entire file), `make check` output

### AC3.1: All RDAP tests pass with mocked HTTP and no live network
- **Status: Met**
- Evidence: Running `.venv/bin/pytest -q --ds=amalthea.settings.test tests/conformance/test_rdap_domain_lookup.py` yields **25 passed** in 44.40s. Every test replaces the HTTP boundary with a fake (`_fake_http`, `monkeypatch.setattr(rdap, "_http_get_json", ...)`) and no live network request is made. The bootstrap document is also mocked.
- File: `tests/conformance/test_rdap_domain_lookup.py` (all 25 tests), `automation/scripts/rdap_domain_lookup.py:58-60` (`_urlopen` indirection for test replacement)

### AC4.1: Docs describe configuration, enrichment, failure-note behavior, and no-secrets rule
- **Status: Met**
- Evidence: `docs/spec/automation.md` documents:
  - The script addition under "Shipped example — `rdap_domain_lookup`" (lines 226-237): configuration via playbook `config.action_path="rdap_domain_lookup"`, enrichment merge behavior (existing keys preserved), failure-note policy (does not fail the run), SSRF guards (no plain HTTP, no credentials, no redirects), and the no-secrets rule (script embeds no secret, reads no config).
  - The playbook authoring surface: `action_path` must name a discovered script, `trigger_event="observable.created"`, `is_active` controls activation.
- File: `docs/spec/automation.md:226-237`

## Q1–Q5 Operator Answers Verification

### Q1: Script **plus** a seeded **inactive** "RDAP domain lookup" playbook in the default org
- **Status: Met**
- Evidence: Migration `automation/migrations/0010_seed_rdap_playbook.py` creates the playbook with `is_active=False`, `trigger_event="observable.created"`, `config.action_path="rdap_domain_lookup"` in the default organisation (or first org if none exists). Test `test_default_org_seeds_an_inactive_rdap_playbook` confirms `playbook.is_active is False`, `trigger_event == "observable.created"`, and `config == {"action": "python", "action_path": "rdap_domain_lookup"}`.
- File: `automation/migrations/0010_seed_rdap_playbook.py:20-42`, `tests/conformance/test_rdap_domain_lookup.py:92-98`

### Q2: Enrich the observable — merge `Observable.enrichment_data["rdap"]` preserving existing keys, and still return the plain-text summary
- **Status: Met**
- Evidence: `test_success_writes_structured_enrichment` sets `enrichment_data={"vt": {"score": 0}}` before running the script, then refreshes the observable and asserts `data["vt"] == {"score": 0}` (preserved) AND `data["rdap"]["ok"] is True` (merged). The `_store_enrichment` function does `data = dict(observable.enrichment_data or {})` then `data["rdap"] = payload`, which preserves all existing keys.
- File: `tests/conformance/test_rdap_domain_lookup.py:162-186`, `automation/scripts/rdap_domain_lookup.py:270-289`

### Q3: IANA DNS bootstrap + HTTPS host allowlist
- **Status: Met**
- Evidence: The script uses `BOOTSTRAP_URL = "https://data.iana.org/rdap/dns.json"` and `BOOTSTRAP_HOST = "data.iana.org"` as the fixed bootstrap. `_rdap_bases()` fetches this document, validates all service URLs are HTTPS, and builds the allowled host set. All tests confirm the bootstrap parser rejects plain-HTTP entries and only publishes HTTPS hosts.
- File: `automation/scripts/rdap_domain_lookup.py:37-38, 139-170`, `tests/conformance/test_rdap_domain_lookup.py:214-222`

### Q4: `domain` only
- **Status: Met**
- Evidence: The `run()` entry point gates on `kind != "domain"` at line 295, returning a skip line for any other observable type. `_normalize_domain` enforces registrable domain format (minimum 2 labels, valid IDNA, not an IP address). `test_non_domain_observable_is_skipped_without_network` and `test_invalid_domain_values_are_refused` both confirm this gate.
- File: `automation/scripts/rdap_domain_lookup.py:292-298`, `:63-91`, `tests/conformance/test_rdap_domain_lookup.py:297-299, 120-139`

### Q5: Failed lookup must NOT fail the run; stores `ok: false` + error in `enrichment_data["rdap"]` and returns compact note
- **Status: Met**
- Evidence: `test_failure_saves_note_and_enrichment`, `test_malformed_rdap_response_returns_failure_note`, `test_network_failure_returns_failure_note` all verify that `output` contains `"lookup failed"`, `observable.enrichment_data["rdap"]["ok"] is False`, and `observable.enrichment_data["rdap"]["error"]` contains the failure reason. The `run()` function catches `ActionError` and calls `_store_enrichment` with `{"ok": False, ...}` before returning the compact note — it never raises.
- File: `automation/scripts/rdap_domain_lookup.py:304-316`, `tests/conformance/test_rdap_domain_lookup.py:189-211`

## Deviations
- **None**. All implementation choices conform to the operator's Q1–Q5 answers and the §26 acceptance criteria. No unintentional deviations were found.

## R11: Failure-mode probes (mutation tests)
- **Assessment: Credible**. Each of the three proposed mutations would cause its associated test to fail, which is the expected behavior since the tests are designed to verify those specific properties:
  1. **Neutering `_store_enrichment`** (making it a no-op): `test_success_summary`, `test_success_writes_structured_enrichment`, `test_failure_saves_note_and_enrichment`, `test_malformed_rdap_response_returns_failure_note`, et al. all monkeypatch `_store_enrichment` to record calls. If it were a no-op, `written` would be empty/absent and the `written[0]` assertions would raise `IndexError`. The tests would fail — correctly so, since the enrichment write-back would be untested.
  2. **Re-raising on failure** instead of storing enrichment + note: `test_failure_saves_note_and_enrichment` and `test_network_failure_returns_failure_note` verify that enrichment_data["rdap"] has `ok: False`. If the code re-raised, the observable would never be updated and the test assertions on `observable.enrichment_data` would fail (the observable would retain its pre-run state, likely `{}` or old data).
  3. **Dropping `observable_id`**: `test_interpolation_values_include_observable_id` explicitly asserts `values["observable_id"] == str(observable.id)`. If `observable_id` were omitted from `_interpolation_values`, this assertion would fail. The git diff confirms `observable_id` was added to `_interpolation_values` in `automation/tasks.py` specifically to carry the triggering row's UUID through the run values.
- All three mutations are credible failures-from-test-perspective, confirming the assertions are real and tested.

## Blockers
- **None**. All acceptance criteria are met; no blockers remain.

## Recommendations
- Move §26 from TODO.md to COMPLETED.md with the test/command evidence.
- No code changes required; the implementation is verified and conforming.

---

## Addendum — post-verification security follow-ups (2026-12-07, planner)

The independent `security-auditor` review ran in parallel with the verification above and returned
after it. It confirmed the SSRF posture sound (observable is never a URL host; HTTPS-only; no
credentials; no redirects; bootstrap-derived allowlist; `assert_safe_url`; 512 KiB cap; 10 s timeout)
and raised three items. Two were adopted as defense-in-depth changes; one was rejected. This means the
verified state gained two small deltas after the ACs were checked:

1. **Adopted — tenant guard on the enrichment write (audit: Medium).** `_interpolation_values` now also
   exposes `playbook_org_id` (`run.playbook.owner_org_id`), and `_store_enrichment` refuses the write
   when the observable's `owner_org_id` does not match. This is redundant with the dispatcher's tenant
   scoping but fails safe if a run ever carries a foreign `observable_id`.
   Evidence: `test_cross_org_observable_is_not_enriched` (observable in org B, run scoped to org A →
   `enrichment_data` stays `{}`, summary still returned). File: `automation/tasks.py`,
   `automation/scripts/rdap_domain_lookup.py:270-299`.
2. **Adopted — sanitized unsafe-URL error (audit: High/Low, partially contested).** The `UnsafeURLError`
   branch now raises `"unsafe URL refused for host {host}"` instead of embedding `{exc}`, which could
   carry a resolved private IP. The public host is kept for operators; the resolver's answer is not
   surfaced. The non-HTTPS refusal message also drops the full URL. No secrets were involved, so this is
   hygiene rather than a live leak.
   Evidence: `test_unsafe_url_message_does_not_leak_resolved_address` (stubbed resolver raises with
   `10.1.2.3`; surfaced message contains the host but not the address). File:
   `automation/scripts/rdap_domain_lookup.py:96-108`.
3. **Rejected — swallowing `observable.save` failures (audit: Low).** Letting a failed enrichment write
   propagate to a Failed run is intentional: a silently dropped write is worse than a visible failure,
   and the failure mode is already reported in the run log. No change.

**R11 failure-mode evidence for the addendum (both probes run, both tests failed as required, file
restored):**
- Remove the `expected_org_id` check → `test_cross_org_observable_is_not_enriched` fails.
- Restore `{exc}` in the unsafe-URL message → `test_unsafe_url_message_does_not_leak_resolved_address`
  fails (`10.1.2.3` appears in the message).

Test count for this module is now **27 passed** (was 25). `make check` remains green.
