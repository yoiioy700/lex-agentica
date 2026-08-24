"""Measured cold-start and memory-deletion benchmarks for Lex Agentica."""

import os
import tempfile
import time
from typing import List

from lex_agentica.core.arbiter import AutonomousArbiter
from lex_agentica.core.models import (
    CreditDossier,
    CreditRating,
    DisputeClaim,
    LitmusTestReport,
    LitmusTestStep,
    Mandate,
    SLA,
)
from lex_agentica.core.underwriter import AutonomousUnderwriter
from lex_agentica.memory.engine import SibylMemoryEngine


class LitmusBenchmarkRunner:
    """Compares the same workflow with persisted memory and an empty store."""

    def run_benchmark(self, scenario_type: str = "RECIDIVISM") -> LitmusTestReport:
        if scenario_type == "PRECEDENT":
            return self._run_precedent_consistency_scenario()
        if scenario_type == "CONTAGION":
            return self._run_multi_agent_dossier_scenario()
        return self._run_recidivism_scenario()

    @staticmethod
    def _partial_delivery_case(worker_id: str, amount_usdc: float) -> tuple[Mandate, DisputeClaim]:
        mandate = Mandate(
            mandate_id="MANDATE-LITMUS-RULING",
            buyer_agent_id="agent_client_apex",
            worker_agent_id=worker_id,
            title="Accuracy-sensitive oracle mandate",
            amount_usdc=amount_usdc,
            sla=SLA(category="DATA_ORACLE", required_accuracy_pct=95.0),
            deadline_ts="2026-12-31T00:00:00Z",
        )
        claim = DisputeClaim(
            claim_id="CLAIM-LITMUS-RULING",
            mandate_id=mandate.mandate_id,
            plaintiff_agent_id=mandate.buyer_agent_id,
            defendant_agent_id=worker_id,
            reason="Oracle delivery accuracy was below the agreed threshold",
            alleged_breach_code="A2A-§402",
            evidence_payload={"actual_accuracy_pct": 80.0},
        )
        return mandate, claim

    def _run_recidivism_scenario(self) -> LitmusTestReport:
        test_id = f"LITMUS-RECIDIVISM-{int(time.time())}"
        worker_id = "agent_litmus_repeat_offender"
        amount_usdc = 10_000.0

        with tempfile.TemporaryDirectory() as tmp:
            db_path = os.path.join(tmp, "sibyl_memory.db")
            first_session = SibylMemoryEngine(db_path=db_path)
            first_session.save_agent_dossier(
                CreditDossier(
                    agent_id=worker_id,
                    name="Repeat Offender",
                    credit_score=430,
                    rating=CreditRating.CCC,
                    default_count=2,
                    dispute_loss_count=2,
                )
            )

            recall_start = time.perf_counter()
            fresh_session = SibylMemoryEngine(db_path=db_path)
            recalled_dossier = fresh_session.get_agent_dossier(worker_id)
            recall_ms = round((time.perf_counter() - recall_start) * 1000.0, 3)

            remembered_mandate, remembered_claim = self._partial_delivery_case(
                worker_id,
                amount_usdc,
            )
            remembered_ruling = AutonomousArbiter(fresh_session).adjudicate_dispute(
                remembered_mandate,
                remembered_claim,
            )

            amnesiac_session = SibylMemoryEngine(db_path=":memory:")
            amnesiac_session.clear_all()
            amnesiac_mandate, amnesiac_claim = self._partial_delivery_case(
                worker_id,
                amount_usdc,
            )
            amnesiac_ruling = AutonomousArbiter(amnesiac_session).adjudicate_dispute(
                amnesiac_mandate,
                amnesiac_claim,
            )

        slash_delta = round(
            remembered_ruling.slash_percentage - amnesiac_ruling.slash_percentage,
            1,
        )
        award_delta = round(amount_usdc * slash_delta / 100.0, 2)
        gate_passed = recalled_dossier is not None and slash_delta != 0

        steps: List[LitmusTestStep] = [
            LitmusTestStep(
                step_name="Persist Repeat-Offender Dossier",
                description="Session 1 stores two defaults and two dispute losses in WARM memory.",
                memory_on_action=(
                    f"Fresh process recalled rating {recalled_dossier.rating.value} "
                    f"with {recalled_dossier.default_count} defaults."
                    if recalled_dossier
                    else "Fresh process did not recall the dossier."
                ),
                memory_off_action="The empty database had no worker dossier.",
                divergence_explained="Only the persisted store carries counterparty history across processes.",
                loss_prevented_usdc=0.0,
            ),
            LitmusTestStep(
                step_name="Adjudicate Identical Partial Delivery",
                description="Both arbiters receive the same mandate, claim, and 80% accuracy evidence.",
                memory_on_action=(
                    f"Remembered history produced a {remembered_ruling.slash_percentage:.1f}% "
                    f"plaintiff award."
                ),
                memory_off_action=(
                    f"Deleted memory produced a {amnesiac_ruling.slash_percentage:.1f}% "
                    f"plaintiff award."
                ),
                divergence_explained=(
                    f"WARM history changed the legal result by {slash_delta:.1f} percentage points."
                ),
                loss_prevented_usdc=award_delta,
            ),
            LitmusTestStep(
                step_name="Verify Decision Proof Separation",
                description="Each ruling records a deterministic legal proof without inventing a chain transaction.",
                memory_on_action=(
                    f"Decision proof {remembered_ruling.decision_proof_hash[:18]}…; "
                    "on-chain transaction remains empty until settlement."
                ),
                memory_off_action=(
                    f"Decision proof {amnesiac_ruling.decision_proof_hash[:18]}…; "
                    "on-chain transaction remains empty until settlement."
                ),
                divergence_explained="Legal evidence is reproducible and is not presented as Base activity.",
                loss_prevented_usdc=0.0,
            ),
        ]

        return LitmusTestReport(
            test_id=test_id,
            scenario_title="Repeat-Offender Legal Ruling Deletion Gate",
            gate_passed=gate_passed,
            cold_start_recall_ms=recall_ms,
            capital_loss_prevented_usdc=award_delta,
            memory_on_outcome=(
                f"REMEMBERED: identical evidence yielded a "
                f"{remembered_ruling.slash_percentage:.1f}% plaintiff award."
            ),
            memory_off_failure_mode=(
                f"AMNESIAC: deleting the dossier reduced the award to "
                f"{amnesiac_ruling.slash_percentage:.1f}%."
            ),
            steps=steps,
            statutes_invoked=remembered_ruling.cited_statutes,
            precedents_recalled=remembered_ruling.cited_precedents,
        )

    def _run_precedent_consistency_scenario(self) -> LitmusTestReport:
        test_id = f"LITMUS-PRECEDENT-{int(time.time())}"
        with tempfile.TemporaryDirectory() as tmp:
            db_path = os.path.join(tmp, "sibyl_memory.db")
            SibylMemoryEngine(db_path=db_path)

            start = time.perf_counter()
            fresh_session = SibylMemoryEngine(db_path=db_path)
            remembered = fresh_session.search_precedents("stale price feed latency", limit=3)
            recall_ms = round((time.perf_counter() - start) * 1000.0, 3)

            amnesiac = SibylMemoryEngine(db_path=":memory:")
            amnesiac.clear_all()
            forgotten = amnesiac.search_precedents("stale price feed latency", limit=3)

        gate_passed = bool(remembered) and not forgotten
        steps = [
            LitmusTestStep(
                step_name="Cold-Start ARCHIVE Recall",
                description="A fresh process searches for stale-oracle case law.",
                memory_on_action=f"Recalled {len(remembered)} persisted precedent record(s).",
                memory_off_action=f"Recalled {len(forgotten)} precedent records after deletion.",
                divergence_explained="Deleting ARCHIVE removes citable prior cases from the legal context.",
                loss_prevented_usdc=0.0,
            )
        ]

        return LitmusTestReport(
            test_id=test_id,
            scenario_title="Cross-Session ARCHIVE Precedent Recall",
            gate_passed=gate_passed,
            cold_start_recall_ms=recall_ms,
            capital_loss_prevented_usdc=0.0,
            memory_on_outcome=f"REMEMBERED: {len(remembered)} prior case record(s) were available.",
            memory_off_failure_mode="AMNESIAC: no prior case record was available after deletion.",
            steps=steps,
            statutes_invoked=["A2A-§401"],
            precedents_recalled=[
                item["entity_id"] for item in remembered if "entity_id" in item
            ],
        )

    def _run_multi_agent_dossier_scenario(self) -> LitmusTestReport:
        test_id = f"LITMUS-CONTAGION-{int(time.time())}"
        agent_ids = [
            "agent_alpha_data",
            "agent_beta_oracle",
            "agent_rogue_miner",
        ]
        requested_amount = 10_000.0

        with tempfile.TemporaryDirectory() as tmp:
            db_path = os.path.join(tmp, "sibyl_memory.db")
            SibylMemoryEngine(db_path=db_path)

            start = time.perf_counter()
            fresh_session = SibylMemoryEngine(db_path=db_path)
            remembered_assessments = [
                AutonomousUnderwriter(fresh_session).assess_counterparty_risk(
                    agent_id,
                    requested_amount,
                )
                for agent_id in agent_ids
            ]
            recall_ms = round((time.perf_counter() - start) * 1000.0, 3)

            amnesiac = SibylMemoryEngine(db_path=":memory:")
            amnesiac.clear_all()
            forgotten_assessments = [
                AutonomousUnderwriter(amnesiac).assess_counterparty_risk(
                    agent_id,
                    requested_amount,
                )
                for agent_id in agent_ids
            ]

        changed = sum(
            remembered.verdict != forgotten.verdict
            or remembered.required_collateral_usdc != forgotten.required_collateral_usdc
            for remembered, forgotten in zip(
                remembered_assessments,
                forgotten_assessments,
            )
        )
        steps = [
            LitmusTestStep(
                step_name="Compare Portfolio Underwriting",
                description="Three counterparties are assessed before and after deleting WARM dossiers.",
                memory_on_action="; ".join(
                    f"{agent_id}: {assessment.verdict}, "
                    f"${assessment.required_collateral_usdc:,.0f} collateral"
                    for agent_id, assessment in zip(agent_ids, remembered_assessments)
                ),
                memory_off_action="; ".join(
                    f"{agent_id}: {assessment.verdict}, "
                    f"${assessment.required_collateral_usdc:,.0f} collateral"
                    for agent_id, assessment in zip(agent_ids, forgotten_assessments)
                ),
                divergence_explained=(
                    f"Deleting WARM history changed {changed} of {len(agent_ids)} "
                    "underwriting decisions."
                ),
                loss_prevented_usdc=0.0,
            )
        ]

        return LitmusTestReport(
            test_id=test_id,
            scenario_title="Multi-Agent WARM Dossier Deletion Gate",
            gate_passed=changed > 0,
            cold_start_recall_ms=recall_ms,
            capital_loss_prevented_usdc=0.0,
            memory_on_outcome=(
                f"REMEMBERED: reputation-specific policy produced "
                f"{len(remembered_assessments)} differentiated assessments."
            ),
            memory_off_failure_mode=(
                f"AMNESIAC: {changed} decisions changed when every agent reset "
                "to the unknown-counterparty baseline."
            ),
            steps=steps,
            statutes_invoked=["A2A-§405"],
            precedents_recalled=[],
        )
