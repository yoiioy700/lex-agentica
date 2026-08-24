"""Compile and deploy LexEscrow to Base Sepolia."""

import os
from decimal import Decimal
from pathlib import Path
from typing import Optional

from web3 import Web3

from lex_agentica.api.x402 import USDC_BASE_SEPOLIA
from lex_agentica.onchain.escrow_client import (
    BASE_SEPOLIA_CHAIN_ID,
    BASE_SEPOLIA_RPC_DEFAULT,
)

SOLC_VERSION = "0.8.24"
CONTRACT_PATH = Path(__file__).resolve().parents[2] / "contracts" / "LexEscrow.sol"
ERC20_APPROVE_ABI = [
    {
        "type": "function",
        "name": "approve",
        "stateMutability": "nonpayable",
        "inputs": [
            {"name": "spender", "type": "address"},
            {"name": "amount", "type": "uint256"},
        ],
        "outputs": [{"name": "", "type": "bool"}],
    }
]


def compile_contract() -> tuple[list, str]:
    try:
        import solcx
    except ImportError as exc:
        raise RuntimeError(
            "Deployment requires py-solc-x; install the project deploy extra"
        ) from exc

    installed = [str(version) for version in solcx.get_installed_solc_versions()]
    if SOLC_VERSION not in installed:
        solcx.install_solc(SOLC_VERSION)
    compiled = solcx.compile_source(
        CONTRACT_PATH.read_text(encoding="utf-8"),
        output_values=["abi", "bin"],
        solc_version=SOLC_VERSION,
    )
    contract_interface = next(
        interface
        for contract_name, interface in compiled.items()
        if contract_name.endswith(":LexEscrow")
    )
    bytecode = contract_interface["bin"]
    if not bytecode:
        raise RuntimeError("LexEscrow compilation produced empty bytecode")
    return contract_interface["abi"], bytecode


def deploy_contract(
    private_key: Optional[str] = None,
    rpc_url: Optional[str] = None,
    arbiter_address: Optional[str] = None,
    token_address: Optional[str] = None,
) -> str:
    rpc = rpc_url or os.getenv("BASE_SEPOLIA_RPC_URL", BASE_SEPOLIA_RPC_DEFAULT)
    pk = private_key or os.getenv("BASE_SEPOLIA_PRIVATE_KEY")
    if not pk:
        raise RuntimeError("Set BASE_SEPOLIA_PRIVATE_KEY before deploying")

    w3 = Web3(Web3.HTTPProvider(rpc))
    if not w3.is_connected():
        raise ConnectionError(f"Could not connect to Base Sepolia RPC at {rpc}")
    if w3.eth.chain_id != BASE_SEPOLIA_CHAIN_ID:
        raise RuntimeError(
            f"Expected chain {BASE_SEPOLIA_CHAIN_ID}, got {w3.eth.chain_id}"
        )

    account = w3.eth.account.from_key(pk)
    arbiter = Web3.to_checksum_address(arbiter_address or account.address)
    token = Web3.to_checksum_address(token_address or USDC_BASE_SEPOLIA)
    if w3.eth.get_code(token) in (b"", b"\x00"):
        raise RuntimeError(f"No settlement token bytecode at {token}")

    abi, bytecode = compile_contract()
    contract = w3.eth.contract(
        abi=abi,
        bytecode=bytecode,
    )
    deployment = contract.constructor(token, arbiter).build_transaction(
        {
            "from": account.address,
            "nonce": w3.eth.get_transaction_count(account.address),
            "chainId": BASE_SEPOLIA_CHAIN_ID,
            "maxFeePerGas": w3.eth.gas_price * 2,
            "maxPriorityFeePerGas": w3.to_wei(0.001, "gwei"),
        }
    )
    signed = account.sign_transaction(deployment)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=180)
    if receipt.status != 1 or not receipt.contractAddress:
        raise RuntimeError(f"Contract deployment failed: {tx_hash.hex()}")
    if w3.eth.get_code(receipt.contractAddress) in (b"", b"\x00"):
        raise RuntimeError("Deployment receipt has no contract bytecode")
    return Web3.to_checksum_address(receipt.contractAddress)


def approve_settlement_token(
    amount_usdc: str,
    private_key: Optional[str] = None,
    rpc_url: Optional[str] = None,
    contract_address: Optional[str] = None,
    token_address: Optional[str] = None,
) -> str:
    rpc = rpc_url or os.getenv("BASE_SEPOLIA_RPC_URL", BASE_SEPOLIA_RPC_DEFAULT)
    pk = private_key or os.getenv("BASE_SEPOLIA_PRIVATE_KEY")
    escrow = contract_address or os.getenv("LEX_ESCROW_CONTRACT_ADDRESS")
    if not pk:
        raise RuntimeError("Set BASE_SEPOLIA_PRIVATE_KEY before approving USDC")
    if not escrow:
        raise RuntimeError("Set LEX_ESCROW_CONTRACT_ADDRESS before approving USDC")

    w3 = Web3(Web3.HTTPProvider(rpc))
    if not w3.is_connected():
        raise ConnectionError(f"Could not connect to Base Sepolia RPC at {rpc}")
    if w3.eth.chain_id != BASE_SEPOLIA_CHAIN_ID:
        raise RuntimeError(
            f"Expected chain {BASE_SEPOLIA_CHAIN_ID}, got {w3.eth.chain_id}"
        )

    account = w3.eth.account.from_key(pk)
    token = w3.eth.contract(
        address=Web3.to_checksum_address(token_address or USDC_BASE_SEPOLIA),
        abi=ERC20_APPROVE_ABI,
    )
    amount_units = int(Decimal(amount_usdc) * Decimal(1_000_000))
    if amount_units <= 0:
        raise ValueError("Approval amount must be at least 0.000001 USDC")
    if w3.eth.get_code(token.address) in (b"", b"\x00"):
        raise RuntimeError(f"No settlement token bytecode at {token.address}")
    approval = token.functions.approve(
        Web3.to_checksum_address(escrow),
        amount_units,
    ).build_transaction(
        {
            "from": account.address,
            "nonce": w3.eth.get_transaction_count(account.address),
            "chainId": BASE_SEPOLIA_CHAIN_ID,
            "maxFeePerGas": w3.eth.gas_price * 2,
            "maxPriorityFeePerGas": w3.to_wei(0.001, "gwei"),
        }
    )
    signed = account.sign_transaction(approval)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=180)
    if receipt.status != 1:
        raise RuntimeError(f"USDC approval failed: {tx_hash.hex()}")
    return tx_hash.hex()


if __name__ == "__main__":
    address = deploy_contract()
    print(address)
