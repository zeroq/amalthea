"""Registry of critical contracts and the guards that prove their tests can fail (TODO §8.5).

Each entry names the **contract test** (the observable behaviour we care about) and the
**mutation guard** that demonstrates the test is not vacuous. ``test_mutation_standard.py``
resolves both node ids and requires the guard to satisfy the R11 standard, so adding a contract
without a real guard fails the fast gate.

Node ids are plain pytest ids: ``path::function`` or ``path::Class::method``. Guards must be named
``test_mutation_*`` so they are greppable and discoverable by the suite-wide analyser.
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["CONTRACTS", "Contract"]


@dataclass(frozen=True)
class Contract:
    """One critical invariant, its contract test, and its failure-mode guard."""

    id: str
    summary: str
    test: str
    guard: str


CONTRACTS: tuple[Contract, ...] = (
    Contract(
        id="webhook-idempotency",
        summary="A replayed webhook payload is accepted but not re-stored (one alert row).",
        test=(
            "tests/conformance/test_webhook_hardening.py"
            "::test_a_replay_is_accepted_but_not_re_stored"
        ),
        guard=("tests/conformance/test_webhook_hardening.py::test_mutation_webhook_idempotency"),
    ),
    Contract(
        id="escalation-atomicity",
        summary="Escalating an alert records the case and its timeline entry together.",
        test="tests/conformance/test_mvp_loop.py::test_mvp_loop_ingest_escalate_extract",
        guard="tests/conformance/test_mvp_loop.py::test_mutation_escalation_atomicity",
    ),
    Contract(
        id="observable-dedupe",
        summary=(
            "A case-sensitivity flip re-hashes existing rows, so the same artifact is never "
            "admitted twice."
        ),
        test=(
            "tests/conformance/test_observable_rehash.py"
            "::test_h3_1_flipping_the_case_rule_never_admits_a_duplicate"
        ),
        guard=("tests/conformance/test_observable_rehash.py::test_mutation_observable_dedupe"),
    ),
    Contract(
        id="tenant-scoping",
        summary="A cross-org case is denied by the visibility predicate, never leaked.",
        test=(
            "tests/conformance/test_tenant_scoping/test_core.py"
            "::TestCaseVisibleQ::test_cross_tenant_denied"
        ),
        guard="tests/conformance/test_tenant_scoping/test_core.py::test_mutation_tenant_scoping",
    ),
    Contract(
        id="automation-ssrf-guard",
        summary="A host that resolves into private/link-local space is refused.",
        test=(
            "tests/conformance/test_automation_executor.py"
            "::test_a_host_that_resolves_into_private_space_is_refused"
        ),
        guard=(
            "tests/conformance/test_automation_executor.py::test_mutation_automation_ssrf_guard"
        ),
    ),
    Contract(
        id="audit-rollback",
        summary="A failed audit insert rolls back the mutation it was recording.",
        test="tests/conformance/test_ui_p2_wiring.py::test_alert_status_audit_failure_rolls_back",
        guard="tests/conformance/test_ui_p2_wiring.py::test_mutation_audit_rollback",
    ),
    Contract(
        id="ledger-event",
        summary="Adding tags to a linked alert emits exactly one linked-case timeline event.",
        test=(
            "tests/conformance/test_alert_tag_add_regressions.py"
            "::test_ui_tag_add_is_audited_and_emits_one_linked_case_event"
        ),
        guard=("tests/conformance/test_alert_tag_add_regressions.py::test_mutation_ledger_event"),
    ),
    Contract(
        id="mapping-correlation",
        summary="A configured JSON-path populates the alert's correlation key.",
        test=(
            "tests/conformance/test_correlation_key_derivation.py"
            "::test_correlation_key_derived_from_mapping_config_flat"
        ),
        guard=(
            "tests/conformance/test_correlation_key_derivation.py"
            "::test_mutation_mapping_correlation"
        ),
    ),
)
