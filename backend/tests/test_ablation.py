"""Ablation proof: deleting Sibyl Memory breaks the core function.

Self-contained (temp dir) — never touches the dev database. Mirrors the
dejavu/continuum "deletion gate" evidence: cold-start recall works while the
db exists, and fails the moment it is removed.
"""

import os
import tempfile

from lex_agentica.core.arbiter import AutonomousArbiter
from lex_agentica.core.models import (
    CreditDossier,
    CreditRating,
    DisputeClaim,
    Mandate,
    SLA,
)
from lex_agentica.memory.engine import SibylMemoryEngine


def test_cold_start_recall_survives_restart():
    """Dossier written in one process is readable by a fresh engine (fresh session)."""
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "sibyl_memory.db")
        engine_a = SibylMemoryEngine(db_path=db)
        engine_a.save_agent_dossier(
            CreditDossier(agent_id="agent_ablation", name="Ablation Tester", credit_score=810)
        )
        # fresh engine = fresh session, zero in-memory carryover
        engine_b = SibylMemoryEngine(db_path=db)
        dossier = engine_b.get_agent_dossier("agent_ablation")
        assert dossier is not None
        assert dossier.credit_score == 810


def test_deleting_db_breaks_recall():
    """Removing the database file makes the core function (dossier recall) fail."""
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "sibyl_memory.db")
        engine = SibylMemoryEngine(db_path=db)
        engine.save_agent_dossier(
            CreditDossier(agent_id="agent_ablation", name="Ablation Tester", credit_score=810)
        )
        assert engine.get_agent_dossier("agent_ablation") is not None

        os.remove(db)  # the deletion gate

        engine_c = SibylMemoryEngine(db_path=db)  # recreated empty
        assert engine_c.get_agent_dossier("agent_ablation") is None


def test_deleting_memory_changes_the_legal_ruling():
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "sibyl_memory.db")
        worker_id = "agent_ablation_risky"
        engine_a = SibylMemoryEngine(db_path=db)
        engine_a.save_agent_dossier(
            CreditDossier(
                agent_id=worker_id,
                name="Repeat Offender",
                credit_score=430,
                rating=CreditRating.CCC,
                default_count=2,
                dispute_loss_count=2,
            )
        )

        def adjudicate(engine: SibylMemoryEngine):
            mandate = Mandate(
                mandate_id="MANDATE-ABLATION-RULING",
                buyer_agent_id="buyer",
                worker_agent_id=worker_id,
                title="Accuracy-sensitive oracle",
                amount_usdc=1000.0,
                sla=SLA(category="ORACLE", required_accuracy_pct=95.0),
                deadline_ts="2026-12-31T00:00:00Z",
            )
            claim = DisputeClaim(
                claim_id="CLAIM-ABLATION-RULING",
                mandate_id=mandate.mandate_id,
                plaintiff_agent_id="buyer",
                defendant_agent_id=worker_id,
                reason="Substandard oracle accuracy",
                alleged_breach_code="A2A-§402",
                evidence_payload={"actual_accuracy_pct": 80.0},
            )
            return AutonomousArbiter(engine).adjudicate_dispute(mandate, claim)

        remembered_ruling = adjudicate(SibylMemoryEngine(db_path=db))
        assert remembered_ruling.slash_percentage == 45.0

        os.remove(db)
        amnesiac_ruling = adjudicate(SibylMemoryEngine(db_path=db))
        assert amnesiac_ruling.slash_percentage == 20.0
