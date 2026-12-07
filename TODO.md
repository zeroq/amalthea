# TODO — Amalthea

Open work only. Shipped work and closed-item history live in [`COMPLETED.md`](./COMPLETED.md).
Last updated: 2026-12-07 — §26 (RDAP enrichment) shipped and verified; §8.5 is the only open item. §14 closed.
Latest user-run full suite: **4654 passed, 8 skipped, 15 warnings, 2 subtests passed in 710.62s (0:11:50)**
The priority table below is the source of truth for open work.

---

## 🎯 NEXT HIGHEST-IMPACT ITEMS (Priority Order)

Ordered by impact on the analyst: daily IR loop first, then deployment security, then engineering
hygiene.

| Priority | Item | Description | Impact |
|----------|------|-------------|--------|
| **1** | **§8.5 — Mutation coverage scope** | Mutation tool, contracts and acceptance bar are undefined. | **None** — engineering hygiene. |

---


## §8 — Standards

- [ ] **8.5 — Extend mutation coverage to the remaining contract assertions.** `Low` — Postponed
  2026-11-23: scope is not clearly defined (which mutation tool, which contracts, what acceptance
  bar). Revisit only with a concrete contract-assertion gap or mutation-testing target.
