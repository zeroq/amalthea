# PLAN — Alert-tag API cleanup + fuzzy-similarity deferrals (§14.3/14.8, §12.12)

**Date:** 2026-12-06
**Status:** Implemented, awaiting full-suite verification (final full `pytest` is maintainer-owned).
**Decisions owner:** maintainer (recorded in conversation, transcribed here).

## 1. Summary

Two backlog clusters were closed in one branch:

1. **§14.3 / §14.8 — alert tag API contract.** The redundant, undocumented
   `POST /api/v1/alert/{id}/tag/add` endpoint is removed. The single add contract is the
   already-documented idempotent `POST /api/v1/alert/{id}/tag` (`alert_tag_link`): re-linking an
   existing tag is a 200 no-op returning the alert's current tag set.
2. **§12.12 — fuzzy-similarity deferrals.**
   - **perf:** the alert-detail Similar tab is lazy-only and synchronous. Similarity
     (`alerts_similar_to_alert`, SSDEEP + title Jaccard) runs only when `?tab=similar` is
     requested; the default detail load defers to the lazy fragment endpoint and shows a `…`
     badge until it loads. Applies to the **alert** tab only (case tab unchanged).
   - **sort-config:** per-source, per-JSON-path scalar-list order preservation, configured under
     `mapping_config["canonicalization"]["preserve_scalar_list_paths"]`. Absent/empty config keeps
     current behavior (scalar lists sorted). Only alerts created from an `IngestionSource` use it.
     Changing rules requires a source-scoped `backfill_alert_ssdeep --source <slug|uuid>`.

## 2. Goals

- One add-tag contract, pinned by a test; drop the duplicate endpoint and its route enumeration.
- Do not pay SSDEEP/Jaccard cost on every alert view; keep a no-JS deep-link path working.
- Let a feed declare order-significant scalar arrays without a global behavior change.
- Keep ingest, rehash/backfill, and validation reading the **same** source-level section.

## 3. Non-goals

- No async/cached computation for similarity (decision: lazy-only sync; p95 measurement on
  Postgres remains a follow-up note, not a code change).
- No change to the case-detail Similar tab.
- No API surface for editing preserve rules (they live in the existing advanced mapping JSON).
- No `*.swp` history purge (§14.12 stays approval-gated; not touched here).

## 4. Decisions (recorded)

| ID | Decision |
|----|----------|
| 14.3/14.8 | **Remove** `/alert/{id}/tag/add`; `alert_tag_link` is the idempotent add contract (200, re-link no-op). |
| 12.12-perf | Lazy-only **synchronous** Similar-tab computation; **alert tab only**. |
| 12.12-sort-config (1) | **Per-JSON-path** rules (not a boolean toggle). |
| 12.12-sort-config (2) | Default = current behavior (sort scalar lists). |
| 12.12-sort-config (3) | Require **per-source** backfill after a rule change. |
| 12.12-sort-config (4) | Only alerts from an **`IngestionSource`**; API/import alerts use the default. |

## 5. Data / config contract

```jsonc
// IngestionSource.mapping_config (top level only; rejected inside submappings)
{
  "version": 2,
  "fields": { /* … */ },
  "canonicalization": {
    "preserve_scalar_list_paths": ["$.src_ips", "$['walk'][*].hop"]
  }
}
```

- Supported JSONPath subset: `$`, `.name`, `$['name']`, `[*]`, `.*`. Anything else is rejected at
  save time (so it cannot silently match nothing forever).
- Cap: 100 paths.
- Read by `alerts.hashing.preserve_scalar_list_paths_from_config` and applied in
  `canonicalize_payload` / `compute_payload_ssdeep`.

## 6. Acceptance criteria

- **AC-14.3/14.8-A**: `alert-tag-add` is absent from `alerts/urls.py`, `alerts/views/__init__.py`,
  `alerts/views/tags.py`; the route-enumeration test lists no `alert-tag-add`.
- **AC-14.3/14.8-B**: `POST /alert/{id}/tag` re-linking an existing tag returns 200 and the current
  tag set (idempotent); missing `tags` returns 400 `tags is required`.
- **AC-14.3/14.8-C**: adding tags via the link endpoint is audited.
- **AC-12.12-perf-A**: a default alert-detail load does **not** call `alerts_similar_to_alert`;
  Similar badge shows `…`.
- **AC-12.12-perf-B**: `?tab=similar` computes server-side once and fills the badge (no-JS path).
- **AC-12.12-sort-A**: default hashes are order-insensitive for scalar lists; a preserve path makes
  the same list order-sensitive.
- **AC-12.12-sort-B**: `validate_config` accepts valid paths, rejects non-`$`, unsupported syntax,
  non-list, empty strings, and any `canonicalization` inside a submapping.
- **AC-12.12-sort-C**: ingest stamps `payload_ssdeep` using the source's preserve rules; a source-less
  ingest uses the default.
- **AC-12.12-sort-D**: `backfill_alert_ssdeep --source <slug|uuid>` recomputes only that feed with
  its rules; a mixed (no `--source`) run honors each feed's own rules.

## 7. Failure modes (R11)

| AC | Probe / mutation that proves the evidence can fail |
|----|----|
| 14.3/14.8-A | Re-add the route → route-enumeration test fails. |
| 14.3/14.8-B | Revert `alert_tag_link` to 400-on-existing → idempotence test fails. |
| 14.3/14.8-C | Drop the audit call → audit test fails. |
| 12.12-perf-A | Restore eager `alerts_similar_to_alert` in `alert_detail` → `helper.assert_not_called()` + `…` badge test fail. |
| 12.12-perf-B | Skip compute when `active_tab=="similar"` → `assert_called_once()` fails. |
| 12.12-sort-A | Pass `preserve_scalar_list_paths=()` on the preserved run → hashes equal (test fails). |
| 12.12-sort-B | Remove `_validate_canonicalization` → invalid-path assertions fail. |
| 12.12-sort-C | Read preserve from `effective_config` while backfill reads source → mismatch (covered by D). |
| 12.12-sort-D | Drop `ingestion_source=source` filter → non-target feed recomputed (test fails). |

## 8. Deviations

- **Canonicalization is top-level only.** Submappings are rejected from carrying
  `canonicalization`; ingest and backfill both read `ingestion_source.mapping_config` so they
  cannot diverge on a per-payload submapping resolution.
- **p95 threshold on Postgres not asserted in code.** The lazy-only structure is implemented; the
  numeric SLO is a measurement task, not a fabricated constant. Left as an explicit follow-up note
  in `TODO.md` rather than invented.

## 9. Verification

- `tests/conformance/test_alert_tag_add_regressions.py` (21), `test_tenant_scoping/test_routes.py`
  (15), `test_alert_similar_tab.py` (incl. new deferral tests), `test_ui_similar_tab_lazy.py`,
  `test_alert_canonicalization_preserve.py` (14), plus the fuzzy/mapping suites (408).
- `make check` green (ruff, format, mypy 201 files, django check, migrations, css drift, playbooks).
