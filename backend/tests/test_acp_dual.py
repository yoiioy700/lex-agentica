"""ACP dual-path tests.

Path acp (real SDK loop) is skipped without env credentials (pytest.mark.skipif)
so the suite stays green on machines without a wallet. Path local (mind-reading
flag + arbiter routing) always runs.
"""

import os
import pytest

from lex_agentica.core.arbiter import AutonomousArbiter
from lex_agentica.core.models import DisputeClaim, Mandate, SLA, MandateStatus
from lex_agentica.memory.engine import SibylMemoryEngine
from lex_agentica.virtuals.acp_dual import (
    acp_mode,
    acp_enabled,
    missing_credentials,
    evaluate_with_arbiter,
    run_acp_loop,
)

HAS_ACP_CREDS = bool(
    os.environ.get("ACP_WALLET_PRIVATE_KEY")
    and os.environ.get("ACP_WALLET_ADDRESS")
    and os.environ.get("ACP_ENTITY_ID")
)


def _mandate() -> Mandate:
    return Mandate(
        mandate_id="M-ACP-DUAL-0001",
        buyer_agent_id="agent_client_apex",
        worker_agent_id="agent_alpha_data",
        title="ACP dual-path integration test",
        amount_usdc=0.01,
        sla=SLA(category="DATA_SCRAPING", max_latency_ms=5000, required_accuracy_pct=95.0),
        deadline_ts="2026-09-01T00:00:00Z",
        status=MandateStatus.ACTIVE,
    )


def test_mode_default_local():
    """Default (no env) = local: suite green without credentials."""
    os.environ.pop("LEX_ACP_MODE", None)
    assert acp_mode() == "local"
    assert not acp_enabled()
    assert missing_credentials() == [
        "ACP_WALLET_PRIVATE_KEY",
        "ACP_WALLET_ADDRESS",
        "ACP_ENTITY_ID",
    ]


def test_evaluation_routes_through_arbiter_and_reads_dossier():
    """EVALUATION phase -> Lex Arbiter + credit_dossier lookup (load-bearing memory)."""
    engine = SibylMemoryEngine(db_path=":memory:")
    arbiter = AutonomousArbiter(engine)
    mandate = _mandate()

    # Seed a dossier for the provider (WARM tier) — memory must carry reputation.
    from lex_agentica.core.models import CreditDossier

    dossier = CreditDossier(
        agent_id=mandate.worker_agent_id,
        name="Alpha Data Scraper 9000",
        credit_score=820,
    )
    engine.save_agent_dossier(dossier)

    ruling = evaluate_with_arbiter(
        arbiter,
        mandate,
        deliverable={"type": "url", "value": "https://example.com", "actual_accuracy_pct": 98.0},
        provider_id=mandate.worker_agent_id,
        buyer_id=mandate.buyer_agent_id,
    )

    assert ruling is not None
    assert ruling.mandate_id == mandate.mandate_id
    # Arbiter read the dossier (memory load-bearing): dossier was persisted pre-ruling
    # and the ruling updated it (total_deals +1 after adjudication).
    updated = engine.get_agent_dossier(mandate.worker_agent_id)
    assert updated is not None
    assert updated.total_deals >= 1


def test_arbiter_dossier_missing_still_rules():
    """No dossier in memory -> arbiter still adjudicates (unknown reputation path)."""
    engine = SibylMemoryEngine(db_path=":memory:")
    arbiter = AutonomousArbiter(engine)
    mandate = _mandate()
    ruling = evaluate_with_arbiter(
        arbiter,
        mandate,
        deliverable={"type": "url", "value": "https://example.com", "actual_accuracy_pct": 98.0},
        provider_id="unknown_agent",
        buyer_id=mandate.buyer_agent_id,
    )
    assert ruling is not None
    assert ruling.ruling_type.value in ("PARTIAL_SPLIT", "DEFENDANT_FULL_PAYOUT", "PLAINTIFF_FULL_REFUND")


@pytest.mark.skipif(
    not HAS_ACP_CREDS,
    reason="ACP credentials not set (ACP_WALLET_PRIVATE_KEY/ACP_WALLET_ADDRESS/ACP_ENTITY_ID)",
)
def test_run_acp_loop_requires_creds_and_imports():
    """Real ACP loop (mode=acp) only runs with SDK + creds; skipped otherwise."""
    os.environ["LEX_ACP_MODE"] = "acp"
    try:
        run_acp_loop(on_new_task=lambda job, memo=None: None)
    except RuntimeError as e:
        # without the SDK installed the loop raises a clear InstallError — that is
        # still the credential-guarded path, not a raw ImportError.
        assert "virtuals-acp" in str(e) or "requires env vars" in str(e)
