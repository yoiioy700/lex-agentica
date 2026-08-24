"""Base Sepolia escrow client with explicit simulation and live modes."""

from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
import hashlib
import os
import time
from typing import List, Optional

from pydantic import BaseModel, Field
from web3 import Web3
from web3.contract.contract import Contract, ContractFunction

from lex_agentica.core.models import Mandate

BASE_SEPOLIA_CHAIN_ID = 84532
BASE_SEPOLIA_RPC_DEFAULT = "https://sepolia.base.org"
CHAIN_MODE_ENV = "LEX_CHAIN_MODE"
CONTRACT_ADDRESS_ENV = "LEX_ESCROW_CONTRACT_ADDRESS"
WORKER_ADDRESS_ENV = "LEX_ESCROW_WORKER_ADDRESS"

LEX_ESCROW_ABI = [
    {
        "type": "function",
        "name": "createMandate",
        "inputs": [
            {"name": "_mandateId", "type": "bytes32"},
            {"name": "_worker", "type": "address"},
            {"name": "_amountUSDC", "type": "uint256"},
            {"name": "_collateralUSDC", "type": "uint256"},
            {"name": "_deadline", "type": "uint256"},
        ],
        "outputs": [],
        "stateMutability": "nonpayable",
    },
    {
        "type": "function",
        "name": "fundCollateral",
        "inputs": [{"name": "_mandateId", "type": "bytes32"}],
        "outputs": [],
        "stateMutability": "nonpayable",
    },
    {
        "type": "function",
        "name": "submitDeliverable",
        "inputs": [
            {"name": "_mandateId", "type": "bytes32"},
            {"name": "_deliverableHash", "type": "bytes32"},
        ],
        "outputs": [],
        "stateMutability": "nonpayable",
    },
    {
        "type": "function",
        "name": "releasePayment",
        "inputs": [{"name": "_mandateId", "type": "bytes32"}],
        "outputs": [],
        "stateMutability": "nonpayable",
    },
    {
        "type": "function",
        "name": "adjudicate",
        "inputs": [
            {"name": "_mandateId", "type": "bytes32"},
            {"name": "_caseId", "type": "bytes32"},
            {"name": "_slashPercentage", "type": "uint256"},
            {"name": "_plaintiffAward", "type": "uint256"},
            {"name": "_defendantAward", "type": "uint256"},
            {"name": "_rulingHash", "type": "string"},
        ],
        "outputs": [],
        "stateMutability": "nonpayable",
    },
]


class ChainMode(str, Enum):
    MOCK = "mock"
    LIVE = "live"


class TransactionStatus(str, Enum):
    SIMULATED = "SIMULATED"
    CONFIRMED = "CONFIRMED"


class BaseOnchainTxReceipt(BaseModel):
    tx_hash: str
    block_number: Optional[int] = None
    chain_id: int = BASE_SEPOLIA_CHAIN_ID
    network_name: str
    contract_address: Optional[str] = None
    event_name: str
    gas_used: Optional[int] = None
    explorer_url: Optional[str] = None
    calldata_hash: Optional[str] = None
    mode: ChainMode
    status: TransactionStatus
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class BaseEscrowClient:
    """Broadcasts real transactions only in ``live`` mode."""

    def __init__(
        self,
        contract_address: Optional[str] = None,
        rpc_url: Optional[str] = None,
        private_key: Optional[str] = None,
        mode: Optional[str] = None,
    ):
        requested_mode = (mode or os.getenv(CHAIN_MODE_ENV, ChainMode.MOCK.value)).strip().lower()
        try:
            self.mode = ChainMode(requested_mode)
        except ValueError as exc:
            raise ValueError(f"{CHAIN_MODE_ENV} must be 'mock' or 'live'") from exc

        self.rpc_url = rpc_url or os.getenv("BASE_SEPOLIA_RPC_URL", BASE_SEPOLIA_RPC_DEFAULT)
        self.private_key = private_key or os.getenv("BASE_SEPOLIA_PRIVATE_KEY")
        configured_address = contract_address or os.getenv(CONTRACT_ADDRESS_ENV)
        self.contract_address = (
            Web3.to_checksum_address(configured_address) if configured_address else None
        )
        self.tx_history: List[BaseOnchainTxReceipt] = []
        self._w3: Optional[Web3] = None
        self._contract: Optional[Contract] = None
        self._code_verified = False

        if self.mode == ChainMode.LIVE:
            self._initialize_live_client()

    @property
    def code_verified(self) -> bool:
        return self._code_verified

    @property
    def ready(self) -> bool:
        return self.mode == ChainMode.MOCK or (
            self._w3 is not None
            and self._contract is not None
            and self.private_key is not None
            and self._code_verified
        )

    def _initialize_live_client(self) -> None:
        if not self.private_key:
            raise RuntimeError(f"{CHAIN_MODE_ENV}=live requires BASE_SEPOLIA_PRIVATE_KEY")
        if not self.contract_address:
            raise RuntimeError(f"{CHAIN_MODE_ENV}=live requires {CONTRACT_ADDRESS_ENV}")

        w3 = Web3(Web3.HTTPProvider(self.rpc_url))
        if not w3.is_connected():
            raise ConnectionError(f"Could not connect to Base Sepolia RPC at {self.rpc_url}")
        if w3.eth.chain_id != BASE_SEPOLIA_CHAIN_ID:
            raise RuntimeError(
                f"Expected Base Sepolia chain {BASE_SEPOLIA_CHAIN_ID}, got {w3.eth.chain_id}"
            )
        if w3.eth.get_code(self.contract_address) in (b"", b"\x00"):
            raise RuntimeError(
                f"No contract bytecode at {self.contract_address} on Base Sepolia"
            )

        self._w3 = w3
        self._contract = w3.eth.contract(
            address=self.contract_address,
            abi=LEX_ESCROW_ABI,
        )
        self._code_verified = True

    @staticmethod
    def _bytes32(value: str) -> bytes:
        return hashlib.sha256(value.encode("utf-8")).digest()

    @staticmethod
    def _usdc_units(amount: float) -> int:
        return int(Decimal(str(amount)) * Decimal(1_000_000))

    @staticmethod
    def _deadline_timestamp(value: str) -> int:
        return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp())

    def _simulate(
        self,
        function_name: str,
        event_name: str,
        payload: str,
    ) -> BaseOnchainTxReceipt:
        calldata_hash = "0x" + hashlib.sha256(
            f"{function_name}:{payload}".encode("utf-8")
        ).hexdigest()
        simulation_id = "sim_" + hashlib.sha256(
            f"{calldata_hash}:{time.time_ns()}".encode("utf-8")
        ).hexdigest()
        receipt = BaseOnchainTxReceipt(
            tx_hash=simulation_id,
            network_name="Base Sepolia (simulation)",
            contract_address=self.contract_address,
            event_name=event_name,
            calldata_hash=calldata_hash,
            mode=ChainMode.MOCK,
            status=TransactionStatus.SIMULATED,
        )
        self.tx_history.append(receipt)
        return receipt

    def _broadcast(
        self,
        function_call: ContractFunction,
        event_name: str,
    ) -> BaseOnchainTxReceipt:
        if not self._w3 or not self.private_key or not self.contract_address:
            raise RuntimeError("Live Base client is not initialized")

        account = self._w3.eth.account.from_key(self.private_key)
        tx = function_call.build_transaction(
            {
                "from": account.address,
                "nonce": self._w3.eth.get_transaction_count(account.address),
                "chainId": BASE_SEPOLIA_CHAIN_ID,
                "maxFeePerGas": self._w3.eth.gas_price * 2,
                "maxPriorityFeePerGas": self._w3.to_wei(0.001, "gwei"),
            }
        )
        signed = account.sign_transaction(tx)
        tx_hash = self._w3.eth.send_raw_transaction(signed.raw_transaction)
        mined = self._w3.eth.wait_for_transaction_receipt(tx_hash, timeout=180)
        if mined.status != 1:
            raise RuntimeError(f"Base transaction reverted: {tx_hash.hex()}")

        receipt = BaseOnchainTxReceipt(
            tx_hash=tx_hash.hex(),
            block_number=mined.blockNumber,
            network_name="Base Sepolia",
            contract_address=self.contract_address,
            event_name=event_name,
            gas_used=mined.gasUsed,
            explorer_url=f"https://sepolia.basescan.org/tx/{tx_hash.hex()}",
            mode=ChainMode.LIVE,
            status=TransactionStatus.CONFIRMED,
        )
        self.tx_history.append(receipt)
        return receipt

    def create_onchain_mandate(
        self,
        mandate: Mandate,
        worker_address: Optional[str] = None,
    ) -> BaseOnchainTxReceipt:
        if self.mode == ChainMode.MOCK:
            receipt = self._simulate(
                "createMandate",
                "MandateCreated",
                mandate.model_dump_json(),
            )
            mandate.escrow_tx_hash = None
            return receipt

        if not self._contract:
            raise RuntimeError("Live Base contract is not initialized")
        resolved_worker = worker_address or os.getenv(WORKER_ADDRESS_ENV)
        if not resolved_worker:
            raise RuntimeError(f"Live mandate creation requires {WORKER_ADDRESS_ENV}")
        call = self._contract.functions.createMandate(
            self._bytes32(mandate.mandate_id),
            Web3.to_checksum_address(resolved_worker),
            self._usdc_units(mandate.amount_usdc),
            self._usdc_units(mandate.required_collateral_usdc),
            self._deadline_timestamp(mandate.deadline_ts),
        )
        receipt = self._broadcast(call, "MandateCreated")
        mandate.escrow_tx_hash = receipt.tx_hash
        return receipt

    def execute_x402_instant_payout(
        self,
        mandate_id: str,
        amount_usdc: float,
    ) -> BaseOnchainTxReceipt:
        if self.mode == ChainMode.MOCK:
            return self._simulate(
                "releasePayment",
                "MandateSettled",
                f"{mandate_id}:{amount_usdc}",
            )
        if not self._contract:
            raise RuntimeError("Live Base contract is not initialized")
        return self._broadcast(
            self._contract.functions.releasePayment(self._bytes32(mandate_id)),
            "MandateSettled",
        )

    def execute_adjudication_slashing(
        self,
        mandate_id: str,
        case_id: str,
        slash_percentage: float,
        plaintiff_award: float,
        defendant_award: float,
        ruling_hash: Optional[str] = None,
    ) -> BaseOnchainTxReceipt:
        resolved_ruling_hash = ruling_hash or (
            "0x"
            + hashlib.sha256(
                f"{case_id}:{slash_percentage}:{plaintiff_award}:{defendant_award}".encode(
                    "utf-8"
                )
            ).hexdigest()
        )
        if self.mode == ChainMode.MOCK:
            return self._simulate(
                "adjudicate",
                "DisputeResolved",
                (
                    f"{mandate_id}:{case_id}:{slash_percentage}:"
                    f"{plaintiff_award}:{defendant_award}:{resolved_ruling_hash}"
                ),
            )
        if not self._contract:
            raise RuntimeError("Live Base contract is not initialized")
        call = self._contract.functions.adjudicate(
            self._bytes32(mandate_id),
            self._bytes32(case_id),
            int(slash_percentage),
            self._usdc_units(plaintiff_award),
            self._usdc_units(defendant_award),
            resolved_ruling_hash,
        )
        return self._broadcast(call, "DisputeResolved")

    def get_recent_transactions(self, limit: int = 25) -> List[BaseOnchainTxReceipt]:
        return list(reversed(self.tx_history[-limit:]))
