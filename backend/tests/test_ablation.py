"""Ablation proof: deleting Sibyl Memory breaks the core function.

Self-contained (temp dir) — never touches the dev database. Mirrors the
dejavu/continuum "deletion gate" evidence: cold-start recall works while the
db exists, and fails the moment it is removed.
"""

import os
import tempfile

from lex_agentica.core.models import CreditDossier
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
