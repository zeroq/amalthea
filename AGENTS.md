# Project Specification: Amalthea

**Core Objective:** An open-source, developer-friendly Security Case Management and Orchestration platform. Amalthea bridges the gap between pure documentation/case logging tools (like TheHive) and heavy automation workflows (like Tines) by treating **Alerts, Cases, Observables, and Automated Playbook Triggers as deeply interconnected, first-class objects**.

---

## 1. System Architecture Overview
Amalthea is built around a decoupled **headless API-first design** with a lightweight, real-time UI layer.
*   **Backend:** Django 5.x + DRF + Django Channels (ASGI, Daphne) for API and real-time features, with Celery/Redis for asynchronous automation and webhooks.
*   **Database:** PostgreSQL (Core state, relations, audit logs) + Redis (Task queue for asynchronous playbooks/automations, Channels channel layer, and WebSockets).
*   **Frontend:** Django templates (server-rendered) with HTMX for interactivity, Tailwind CSS, and Django Channels WebSockets for realtime updates; keyboard-driven UI (Linear/Obsidian-inspired), dark theme.

---

## 2. Core Functional Modules

### Module A: Universal Ingestion (The "Gossamer" Feed)
Instead of forcing structured schemas on external tools, Amalthea uses a schema-agnostic receiver.
*   **The Endpoint:** Exposed HTTP POST `/api/v1/alerts/webhook/`. The path names no source: the
    ingestion token presented in the request (e.g. `X-Webhook-Secret`) identifies both the feed (and
    therefore its mapping rules) and the organisation the resulting alert belongs to. See
    `docs/decisions/ADR-008-webhook-routing.md`.
*   **The Logic:** Accepts raw JSON payloads from any security tool (SIEM, EDR, CloudTrail, phishing boxes). 
*   **Mapping Engine:** A simple, built-in JSON-path mapping layer that pulls core values out of raw telemetry (e.g., mapping `src_ip`, `target_user`, or `file_hash`) into a standardized internal `Alert` schema without losing the raw original context.

### Module B: Incident Lifecycle & Case Tracking
Tracks the journey from an unverified alert to a closed case file.
*   **Alert-to-Case Escalation:** Alerts can be manually triaged or automatically bundled into a `Case` based on specific correlating attributes (e.g., identical destination IP within a 10-minute window).
*   **Collaborative Live Ledger:** Real-time multi-analyst note-taking powered by Markdown. Every comment, task assignment, and state transition must emit an event via WebSockets to keep the UI synced across the team.

### Module C: Smart Observables (The Forensic Layer)
Every artifact extracted from a case (IP addresses, domains, file hashes, usernames) is an `Observable`.
*   Unlike basic ticketing tools, an Observable is a standalone database entity.
*   If `192.168.1.50` appears across 4 different cases over 6 months, Amalthea automatically links those cases together inside the UI to instantly highlight an advanced persistent pattern.

### Module D: The Orchestration Gateway (The Bridging Logic)
This is where Amalthea differentiates itself from standard case logs. Instead of relying on a completely separate SOAR tool, the case management engine actively drives the automation.
*   **Event-Driven Triggers:** State changes inside a case (e.g., "Alert Ingested", "Observable of type FILE_HASH added", "Case Status changed to Critical") immediately emit an internal system hook.
*   **Action Execution:** These triggers fire asynchronous backend workers (via Celery/Redis) to execute predefined Python scripts or outbound API requests (e.g., querying VirusTotal, checking Active Directory for a user, or blocking an IP in a firewall).
*   **Feedback Loop:** The results of these automated actions are automatically pushed directly back into the case ledger as structured timeline entries or appended notes.

---

## 3. Core Database Schema (Entity-Relationship Blueprint)

To build the foundational database layer, implement these five core relational models:

[ Alert ] 1 -------- 0..1 [ Case ] 1 -------- 0..* [ Task ]
1
|
+---------------- 0..* [ Observable ]
|
+---------------- 0..* [ AutomationRun ]

*   **Alert:** `id (UUID)`, `title`, `severity`, `source`, `raw_payload (JSONB)`, `status (New/Triaged/Dismissed)`, `case_id (FK, Nullable)`.
*   **Case:** `id (UUID)`, `title`, `description (Markdown)`, `severity`, `status (Open/Investigating/Containment/Closed)`, `owner_id (FK)`, `created_at`.
*   **Observable:** `id (UUID)`, `case_id (FK)`, `type (IP/Domain/Hash/User)`, `value (String)`, `enrichment_data (JSONB)`, `created_at`.
*   **Task:** `id (UUID)`, `case_id (FK)`, `title`, `status (Todo/InProgress/Done)`, `assigned_to (FK)`.
*   **AutomationRun:** `id (UUID)`, `case_id (FK)`, `playbook_name`, `status (Pending/Running/Success/Failed)`, `output_log (Text)`, `triggered_by_observable_id (FK, Nullable)`.

---

## 4. Minimum Viable Product (MVP) Success Criteria
A coding agent should prioritize getting this single end-to-end loop running before polishing the UI:
1.  **Ingest:** Send a mock raw JSON webhook (e.g., a simulated phishing alert) to `/api/v1/alerts/webhook/`.
2.  **Escalate:** Trigger an API call that promotes that alert into an active `Case`.
3.  **Extract:** Parse out an email address observable from that case file.
4.  **Automate:** Automatically trigger an outbound API request when that observable is created, then cleanly append the result back into the case timeline documentation.

---

## 5. Secret Hygiene (non-negotiable)
The repository is **public**: anything committed to git history is world-readable and effectively permanent.
*   **Never commit secrets** — no API keys, tokens, passwords, private keys, or `.env` files in code, tests, fixtures, CI config, docs, or commit messages.
*   Real configuration lives in **environment variables**; local development uses a gitignored `.env` (`.env.example` holds placeholders only). Generate strong values with `python -c 'import secrets; print(secrets.token_urlsafe(64))'`.
*   A **secret scan is enforced** on every commit (`scripts/secret-scan.sh --staged` via the pre-commit hook), every push (`--tracked`), and in CI (`--history`, full history). Install hooks with `make hooks`; do not use `--no-verify` to bypass them.
*   If a secret ever reaches history, **rotate it immediately**, then purge history — deleting the file does not delete the blob. See [`SECURITY.md`](./SECURITY.md).
*   Production settings **fail closed**: `amalthea/settings/prod.py` refuses to start without a strong `DJANGO_SECRET_KEY` and a non-empty `DJANGO_ALLOWED_HOSTS`.

---

## 6. Design & Style
*   **Theme:** dark only. Slate/gray base with semantic severity colours (Low → Critical); WCAG-AA contrast; severity is never signalled by colour alone — always pair the colour with a text label.
*   **Interaction:** keyboard-driven, Linear/Obsidian-inspired, TheHive-aligned. Every primary action is reachable without a mouse and shortcuts are discoverable (e.g. a `?` cheat-sheet).
*   **Icons:** use **Font Awesome Free** icons where they aid comprehension (entity types, statuses, actions). Decorative icons are hidden from assistive tech (`aria-hidden="true"`); an icon-only control carries an accessible name; on primary actions an icon supplements a visible label, never replaces it.
*   **Layout & markup:** server-rendered Django templates + HTMX for partial interactivity, Tailwind CSS for styling, Channels WebSockets for live updates (see §1). Prefer semantic HTML and progressive enhancement — the UI degrades to plain forms/POSTs when HTMX is unavailable.
*   **Modals over native dialogs:** Confirmation dialogs (delete, destructive actions) must use custom modal dialogs (`<dialog>` element with backdrop), **not** browser native `confirm()`/`alert()`/`prompt()`. Modals are styled per the dark theme, support keyboard navigation (Esc to close, Tab trap), and can be triggered by HTMX or plain POST. The `?` cheat-sheet is itself a modal — reuse that pattern.

---

## 7. Delivery workflow (non-negotiable)

See [`docs/spec/delivery-standards.md`](./docs/spec/delivery-standards.md) for the full procedure and report templates.

*   **R11 — failure modes:** A passing acceptance criterion is only evidence once its failure mode has been demonstrated. Every verification report must state the failure mode and the probe/mutation that proves the evidence can fail.
*   **Domain-expert gate:** Every phase requires a domain-expert gate: plan, implementation, verification, and handoff. Record the reviewer, decision, and residual risk; Phase 3 is not the only gate.
*   **Subagent report contract:** A subagent is not complete until it returns the report it promised in its final message. A task id or a bare “done” is not a report; resume the same task and request the report before closing.
*   **Failure claims and test gates:** A “pre-existing” / “unrelated” failure claim requires reproduction on the base commit; otherwise it is “unverified”. The full suite is the final gate; targeted subsets are diagnostics only.
*   **Tailwind source/artifact split:** `ui/static/ui/app.src.css` is the only Tailwind input; `ui/static/ui/app.css` is generated by `make css`, and `make css-check` is a hard drift gate. Do not hand-edit the artifact.

<!-- gitnexus:start -->
## GitNexus — Code Intelligence

This project is indexed by GitNexus as **amalthea** (16933 symbols, 46740 relationships, 970 execution flows).

> Index stale? Run `node .gitnexus/run.cjs analyze --index-only`. No `.gitnexus/run.cjs`? Bootstrap with `npx`, `bunx`, or `pnpm dlx`; e.g. `bunx gitnexus@latest analyze` (#1939).
> On query/context/impact/cypher object results, read staleness.status and branch/lastCommit. Re-analyze only for behind or diverged — current is clone HEAD, not main.

### Always Do

- **MUST run impact before code/config/test edits.** Use `impact({target: "symbolName", direction: "upstream"})` or `node .gitnexus/run.cjs impact "symbolName" --direction upstream --repo .`; report callers/processes/risk. Never substitute grep for graph analysis. Docs-only exempt.
- **MUST analyze changes before commit.** Run `detect_changes({scope: "all"})` or `node .gitnexus/run.cjs detect-changes --scope all --repo .`. `partial: true` or `truncated: true` is not a clean check — a zero means unseen, not unaffected; re-run it. For regression review, fetch target branch "main" from its remote; compute its merge base with the reviewed HEAD and pass that SHA to `detect_changes({scope: "compare", base_ref: "<merge-base SHA>"})` or `node .gitnexus/run.cjs detect-changes --scope compare --base-ref "<merge-base SHA>" --repo .`.
- MUST warn on HIGH/CRITICAL `risk` pre-edit; never use `riskSharedAxes` to waive a HIGH/CRITICAL `risk` warning. Compare File/symbol: MCP File omits axes; Graph-RAG expands File.
- **MUST treat `risk: UNKNOWN` as unresolved, not as low.** An empty caller set is not evidence the symbol is unused — it can also mean the callers are not resolvable by the index (plain-object property access, dynamic dispatch, cross-language calls). `impact` pairs `UNKNOWN` with a `riskNote` saying so. Confirm with a text search before treating the symbol as safe to change or delete; do not proceed on the strength of a zero.
- **MUST use `query({search_query: "concept"})` for concepts/flows, `context({name: "symbolName"})` for a named symbol, or `impact` for blast radius, on read-only callers, dependencies, imports, or execution flow.** Graph first; text search only for empty/`UNKNOWN`/literals.
- For security review, `explain({target: "fileOrSymbol"})` lists taint findings (source→sink flows; needs `analyze --pdg`).

### Never Do

- NEVER edit code/config/tests without MCP/CLI impact.
- NEVER ignore HIGH or CRITICAL risk warnings from impact analysis, and never read `UNKNOWN` as an all-clear — it means the walk could not answer, which is the one verdict that requires confirming by other means.
- NEVER rename symbols with find-and-replace — use `rename` with `dry_run: true`, review semantic spans and coverage, then apply with `dry_run: false` and its `plan_token`.
- NEVER commit before MCP/CLI graph change analysis.

### Resources

| Resource | Use for |
| --- | --- |
| `gitnexus://repo/amalthea/context` | Codebase overview, check index freshness |
| `gitnexus://repo/amalthea/clusters` | All functional areas |
| `gitnexus://repo/amalthea/processes` | All execution flows |
| `gitnexus://repo/amalthea/process/{name}` | Step-by-step execution trace |

### CLI

| Task | Read this skill file |
| --- | --- |
| Understand architecture / "How does X work?" | `.claude/skills/gitnexus-exploring/SKILL.md` |
| Blast radius / "What breaks if I change X?" | `.claude/skills/gitnexus-impact-analysis/SKILL.md` |
| Trace bugs / "Why is X failing?" | `.claude/skills/gitnexus-debugging/SKILL.md` |
| Rename / extract / split / refactor | `.claude/skills/gitnexus-refactoring/SKILL.md` |
| Tools, resources, schema reference | `.claude/skills/gitnexus-guide/SKILL.md` |
| Index, status, clean, wiki CLI commands | `.claude/skills/gitnexus-cli/SKILL.md` |

<!-- gitnexus:end -->
