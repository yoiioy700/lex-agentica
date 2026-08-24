import pytest

from lex_agentica.core.models import Mandate, SLA
from lex_agentica.onchain.escrow_client import BaseEscrowClient


def _mandate() -> Mandate:
    return Mandate(
        mandate_id="MANDATE-MOCK-001",
        buyer_agent_id="buyer",
        worker_agent_id="worker",
        title="Mock-mode verification",
        amount_usdc=10.0,
        required_collateral_usdc=2.0,
        sla=SLA(category="TEST"),
        deadline_ts="2026-12-31T00:00:00Z",
    )


def test_mock_mode_never_returns_explorer_transaction_hash():
    client = BaseEscrowClient(mode="mock")

    receipt = client.create_onchain_mandate(_mandate())

    assert receipt.tx_hash.startswith("sim_")
    assert receipt.status.value == "SIMULATED"
    assert receipt.explorer_url is None
    assert receipt.block_number is None
    assert receipt.calldata_hash is not None


def test_live_mode_fails_closed_without_credentials():
    with pytest.raises(RuntimeError, match="BASE_SEPOLIA_PRIVATE_KEY"):
        BaseEscrowClient(mode="live", contract_address="0x" + "11" * 20)


def test_invalid_chain_mode_is_rejected():
    with pytest.raises(ValueError, match="LEX_CHAIN_MODE"):
        BaseEscrowClient(mode="pretend-live")
