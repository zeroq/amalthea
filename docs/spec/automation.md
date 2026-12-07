# Amalthea — Automation & Domain Events (implemented)

Module D (AGENTS.md): a case change produces a **domain event**, which dispatches **playbooks**, each
run appends its result back to the case ledger. Source: `core/events.py`, `automation/registry.py`,
`automation/dispatcher.py`, `automation/executor.py`, `automation/tasks.py`.

## Trigger surface

`TRIGGER_EVENTS` (`automation/dispatcher.py`) — the four event names a `Playbook.trigger_event` is
expected to hold:

| event | domain event (`core/events.py`) | emitted by |
|---|---|---|
| `observable.created` | `ObservableCreated(observable_id, case_id)` | `registry.observable_saved` (post_save, `created` only, once per already-linked case) and `registry.dispatch_observable_linked` (explicit call from the link writer, since the `CaseObservable` row post-dates `save()`) |
| `alert.ingested` | `AlertIngested(alert_id, source_id)` | `registry.alert_saved` (post_save, `created` only) |
| `case.status_changed` | `CaseStatusChanged(case_id, old_status, new_status)` | `registry.case_saved` — fires only on a real **stage** transition: `pre_save` snapshots the old `status__stage`, `post_save` fires when it differs and the row was not created |
| `task.completed` | `TaskCompleted(task_id, case_id)` | `registry.task_saved` — fires only on a real transition **into** `Completed`: `pre_save` snapshots the old status, `post_save` emits when `status` transitions *into* `"Completed"` (not on create, not on re-save of an already-completed task) |

`Playbook.trigger_event` is a plain `CharField(100)` — it has **no `choices` and no CHECK
constraint** (`automation/models.py`); the four names above are the convention, not a DB-enforced
set. Unknown event names are inert by construction (`_event_name` maps only the four known event
classes).

## Authoring surface (T2/Phase P2)

`Playbook` is a first-class, **org-owned** model (`automation/models.py`). The authoring API is an
**Amalthea extension** (deviation **P12-2** — TheHive 5 / `thehive4py` 2.1.0 expose no playbook
route).

| Path | Methods | View |
|---|---|---|
| `playbook`, `playbook/` | GET, POST | `playbook_collection` |
| `playbook/_meta` | GET | `playbook_meta` |
| `playbook/<idOrName>` | GET, PATCH, DELETE | `playbook_detail` |
| `playbook/<idOrName>/run` | POST | `playbook_run` |

Every playbook row carries a required `owner_org`; names are unique per org. Create stamps
`request.user.org`, and `owner_org` is immutable. Collection/detail resolve through
`org_q("owner_org", user)`, so cross-org is the uniform 404. `superAdmin` sees all orgs and
cross-org detail GETs are audited; a name lookup matching multiple orgs is 404 (use the UUID). A
viewer is denied collection/detail API reads (403) because `config` is inlined; the UI playbook
list stays readable but renders no config map or authoring links.

**Deletion** (`automation.services.delete_playbook`): DELETE removes the playbook **and its run
history** in one transaction. It is refused while any run is `Pending`/`Running`; terminal
(`Success`/`Failed`) runs are deleted with the playbook. `AutomationRun.playbook` remains
`PROTECT` (REVIEW M14) as the schema backstop — the service deletes the runs first, so the
invariant "no run outlives its playbook" still holds. Case timeline entries are not FK-linked to
runs and survive.

**Write-time validation** (`automation.playbooks.validate_config`, mirrors `executor.execute`):
- `action` ∈ `{"http","python"}`.
- `http`: `url` required; `method` ∈ standard verbs; `headers` string→string; `timeoutSeconds` >0 ≤ 30s.
- `python`: `action_path` must name a discovered script (see `automation.scripts_loader.script_names()`).
- Unknown action ⇒ 400. Validation happens at write time so a bad playbook never becomes a `Failed` run.

`GET /playbook/_meta` returns the live vocabulary (AC6.12-P2-c):
```json
{
  "triggerEvents": ["observable.created","alert.ingested","case.status_changed","task.completed"],
  "actions": [
    {"action":"http","methods":[...],"required":["url"],"maxTimeoutSeconds":30},
    {"action":"python","registeredPaths":["amalthea.automation.executor.enrichment_probe",...]}
  ],
  "actionNames":["http","python"]
}
```

`POST /playbook/<idOrName>/run` body `{"case"?:idOrNumber,"observable"?:id}` with at least one required.
Returns 202 + run JSON (`triggeredBy: "manual"`); the run uses a non-deduping key `manual:<uuid4>`,
runs the same worker, and its result lands in `output_log` **and** the case timeline (AC6.12-P2-a).
The run/authoring routes are **role-gated** (`identity.permissions.IsAnalystOrAbove`: the `viewer`
role denied — REST 403, UI 404) and **org-scoped** (ADR-004): the playbook is resolved with
`org_q("owner_org", user)`, the case with `identity.scoping.resolve_case(user, …, write=True)`, and
an observable with `identity.scoping.resolve_observable`. A cross-tenant playbook/case/observable
is the uniform **404** and no run row is created. `run_now()` additionally raises
`PlaybookOrgMismatch` if `playbook.owner_org_id != case.owner_org_id`, so even a superAdmin's
break-glass read cannot cross the runtime org boundary.

## Dispatch (`automation/dispatcher.py::dispatch`)

`@transaction.atomic`; on one event:

1. `event_name = _event_name(event)` — maps the event class to one of the four names, else raises.
2. `subject = _idempotent_subject(event)` — `ObservableCreated` yields `"{observable_id}:{case_id}"`
   (required: an observable shared across cases must fire once per *case*); every other event yields
   its subject id (`_subject_id` checks `observable_id`, `alert_id`, `case_id`, `task_id` in order).
3. Resolve the **subject's organisation** from the event: `AlertIngested` → `Alert.owner_org`;
   `CaseStatusChanged` → `Case.owner_org`; `ObservableCreated` → the linked `Case.owner_org` (one
   event per case); `TaskCompleted` → `Task.case.owner_org`. If the org cannot be resolved, log a
   warning and return `[]` — no playbooks, no runs (fail closed).
4. `playbooks = Playbook.objects.filter(owner_org_id=org_id, trigger_event=event_name,
   is_active=True)` via `automation.registry.playbooks_for(...)`.
5. per playbook, `AutomationRun.objects.get_or_create(idempotency_key=key, defaults={…})`:
   - `idempotency_key(playbook_name, event_name, subject)` =
     `f"{event_name}:{playbook_name}:{sha256(f'{playbook}\x1f{event_name}\x1f{subject}').hexdigest()[:32]}"`
     — the key is derived from the event and subject only, never a timestamp, so a replayed
     trigger/retried task/duplicated signal collapses onto one row (AC6.5).
   - defaults stamp `case_id`, `playbook`, the immutable `playbook_name` snapshot (survives a
     rename — REVIEW M14), `trigger_event`, `status="Pending"`, `triggered_by_observable_id`.
   - `was_created` false ⇒ the run already exists; skipped, not raced.
6. after the loop, `transaction.on_commit(partial(execute_run.delay, str(run.id)))` per created run
   (AC6.6: nothing is queued if the producing transaction rolls back; `run.id` is bound, not
   captured, so N playbooks queue N distinct calls).

## Worker (`automation/tasks.py::execute_run`)

`@shared_task(bind=True, max_retries=3, default_retry_delay=5)` — **re-entrant**: a redelivered
message re-reads the run and returns `skipped: "already terminal"` if `status ∈ {Success, Failed}`,
which is what makes Celery's at-least-once delivery safe without a lock.

- `AutomationRun.DoesNotExist` ⇒ `self.retry` (the run may still be mid-commit) — only *missing*
  rows retry.
- Otherwise: `status="Running"`, `started_at = started_at or now()`, `celery_task_id`,
  `save(update_fields=[…])`.
- `execute(run.playbook.config, _interpolation_values(run))` in a try:
  - `UnsafeURLError` ⇒ `Failed` with `"blocked by the SSRF guard: …"` (policy outcome — **not**
    retried).
  - `ActionError` ⇒ `Failed` with its message.
  - any other `Exception` ⇒ `Failed` with `"{type}: {msg}"`.
- `record_result(run, result, subject_label=…)` inside a nested `transaction.atomic()`.

### Interpolation names (`_interpolation_values`)

Deliberately narrow — an action's templates may reference only:

`run_id`, `playbook`, `playbook_org_id` (the owning org); and (when triggered by an observable)
`observable` (`normalized_data`), `observable_id` (the row UUID), `observable_type`
(`data_type.name`); and (when the run has a case) `case` (`case.number`), `case_id`.

**`raw_payload` is never exposed** — it is adversary-controlled telemetry and a playbook template is
an interpolation sink; handing it over would make every outbound request carry attacker-chosen
content. `_subject_label` names the observable for the ledger (else the case).

## Executor (`automation/executor.py::execute`)

`config["action"]` must be one of exactly two:

- `"http"` → `run_http_action(config, values)`: one outbound request to `config["url"]` with the
  interpolation values (`raw_payload` never exposed). Secret-bearing URL/body/header values may be
  declared via `__secretFields` and stored as `${env:UPPER_SNAKE_VAR}` references; references
  resolve just-in-time from the environment, missing/invalid references fail closed as `ActionError`,
  and resolved secret values are redacted from `output_log`/errors. SSRF validation runs after URL
  resolution; redirects are followed manually and capped (`MAX_REDIRECTS = 3`), body truncated to
  `MAX_OUTPUT_BYTES = 64 KiB` with a `[truncated at …]` marker.
- `"python"` → `run_python_action(config, values)`: `config["action_path"]` is resolved by
  `automation.scripts_loader.load_script` to a discovered script in `PLAYBOOK_SCRIPTS_DIR`
  (default: `automation/scripts/`) and invoked as `run(**values)`; an unknown name raises
  `ActionError` listing the discovered names. **Nothing from `config` is imported or evaluated** — a
  playbook row names a script; the loader imports a file from a known folder using an explicit path
  from the folder scan. See `docs/decisions/ADR-011-playbook-scripts-folder.md`.

Any other action name ⇒ `ActionError` (`"unknown action … expected 'http' or 'python'"`).

### SSRF safety

`ALLOWED_SCHEMES = {"http", "https"}`; `assert_safe_url(url)` re-checks after every interpolation and
**on every redirect hop** (`MAX_REDIRECTS`), `DEFAULT_TIMEOUT_SECONDS = 10.0`. The docstring is
explicit about why the boundary exists: an `fqdn` observable holding `169.254.169.254` must not make
the worker read the cloud metadata service. A shipped no-network script
`automation/scripts/enrichment_probe.py` (discovered as `enrichment_probe`) is available for offline
tests and serves as the documented example.

## Feedback loop (`record_result`)

`AutomationRun` is stamped terminal (`Success`/`Failed`, `output_log`, `error`, `finished_at`) and,
when the run still **has** a case (`SET_NULL` may have cleared it — REVIEW M14; a case-less run
raises `ValueError`), appends a ledger event via
`cases.ledger.append_timeline_event(..., kind="automation-run")`:

- `title`: `f"Automation {status.lower()}: {label}"` (`label` = subject label or `playbook_name`)
- `description`: `(output_log or error)[:4000]`
- `metadata`: `{"runId", "playbook", "triggerEvent", "status"}`

`append_timeline_event` is the single ledger writer and its on-commit publisher is what surfaces the
result live (see [`realtime.md`](./realtime.md)).

## Evidence

`tests/conformance/test_mvp_loop_automation.py` (ingest→escalate→extract→automate→ledger),
`test_automation_executor.py` (SSRF/schemes, script lookup, truncation, interpolation
names), `test_playbook_scripts_loader.py` (discovery, identity, skip-on-error, path-escape guard),
`test_rdap_domain_lookup.py` (offline RDAP success/failure, domain validation, allowlist/no-redirect
guards),
`test_indexes.py` (`ar_pending_idx` is a **Plan** index),
`tests/conformance/test_tenant_scoping.py` (`playbook_run` cross-tenant 404), `test_playbook_authoring.py`
(role gating). Deviation register:
[`deviations.md`](./deviations.md) — P12-1 (task.completed registered-but-unemitted) and P10-4
(alert-observable links do not dispatch). Tenant isolation:
[`../decisions/ADR-004-tenant-isolation.md`](../decisions/ADR-004-tenant-isolation.md).

## Playbook scripts folder (runbook)

A `python` playbook action points at a **script** — an individual `.py` file in `PLAYBOOK_SCRIPTS_DIR`
(default `automation/scripts/`, override with `AMALTHEA_PLAYBOOK_SCRIPTS_DIR`). Discovery and
loading live in `automation/scripts_loader.py`; the design and its trust boundary are in
[`ADR-011`](../decisions/ADR-011-playbook-scripts-folder.md).

**Adding a script** (operator, on the deployment host):

1. Drop a `.py` file in the folder (e.g. `automation/scripts/check_ad.py`). Do **not** prefix the
   stem with `_` — such files are treated as helpers and skipped.
2. Give it module-level metadata and a `run(**values) -> str` entry point:

   ```python
   NAME = "check_ad"  # optional; defaults to the filename stem
   DESCRIPTION = "Query Active Directory for a user."
   TRIGGER_HINT = "observable.created"  # advisory only


   def run(**values: object) -> str:
       user = values.get("observable")
       return f"check_ad: would look up {user!r}"
   ```

3. `action_path` in a playbook config is the script **name** (e.g. `"check_ad"`), never a dotted
   module path.
4. Run `python manage.py list_playbook_scripts` to confirm discovery (and to catch load errors and
   playbooks pointing at missing scripts). `make check` runs this automatically.

**Invariants** — the folder is **deploy-only**: the application never writes to `PLAYBOOK_SCRIPTS_DIR`
and exposes no upload or in-app editor. Loading uses an explicit path from the folder scan; no
`Playbook` row is ever imported or evaluated, and a script that fails to import is skipped and
reported rather than crashing discovery.

**Shipped example — `rdap_domain_lookup`** (added 2026-12-07, §26): for a `domain` observable,
`run(**values)` fetches the IANA RDAP DNS bootstrap and then the published RDAP endpoint, returning a
bounded plain-text summary (registrar, registration/expiry dates, computed domain age, status) and
merging a structured block under `Observable.enrichment_data["rdap"]` (existing enrichment keys are
preserved). The write is refused if the observable's org does not match `playbook_org_id`, as
defense-in-depth on top of the dispatcher's tenant scoping. A migration seeds an **inactive** `"RDAP domain lookup"` playbook in the default
organisation (`trigger_event="observable.created"`, `config.action_path="rdap_domain_lookup"`); the
operator activates it per deployment. The only hosts contacted are the fixed IANA bootstrap host and
the HTTPS RDAP hosts that document publishes — the observable value is **never** used as a URL host;
HTTP, credentials, redirects, and oversized bodies are refused. Non-domain observables return a short
skip line and write nothing. A failed lookup does **not** fail the run: it stores
`enrichment_data["rdap"] = {"ok": false, "error": …}` and returns a compact note, which the feedback
loop appends to the case timeline. The script embeds no secret and reads no configuration.
