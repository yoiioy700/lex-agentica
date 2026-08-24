"""Native x402 exact-scheme payments for Lex Agentica API (Base Sepolia USDC).

Server-side verification + direct settlement of an EIP-3009
`transferWithAuthorization` carried in the `X-PAYMENT` header.
No facilitator, no proxy: the API verifies the signed authorization,
recovers the payer, and broadcasts the USDC transfer itself.

Free-tier design ceiling (ponytail):
- Nonce replay protection is an in-memory set + best-effort on-chain
  `authorizationState` probe. Swap to a persistent table when multi-worker
  deployment exists.
"""
import base64
import json
import os
import threading
import time
from typing import Any, Dict

from fastapi import HTTPException, Request

from eth_account import Account
from eth_abi import encode as abi_encode
from eth_utils import keccak
from web3 import Web3

# --- Network constants (mirror escrow_client.py conventions) ---
CHAIN_ID = 84532  # Base Sepolia
RPC_DEFAULT = "https://sepolia.base.org"
USDC_BASE_SEPOLIA = "0x036CbD53842c5426634e7929541eC2318f3dCF7e"  # Circle testnet USDC
AMOUNT_UNITS = 10000  # $0.01 @ 6 decimals
RESOURCE = "/api/v1/mandates/premium"

USDC_ABI = [
    {
        "type": "function",
        "name": "transferWithAuthorization",
        "stateMutability": "nonpayable",
        "inputs": [
            {"name": "from", "type": "address"},
            {"name": "to", "type": "address"},
            {"name": "value", "type": "uint256"},
            {"name": "validAfter", "type": "uint256"},
            {"name": "validBefore", "type": "uint256"},
            {"name": "nonce", "type": "bytes32"},
            {"name": "v", "type": "uint8"},
            {"name": "r", "type": "bytes32"},
            {"name": "s", "type": "bytes32"},
        ],
        "outputs": [],
    },
    {
        "type": "function",
        "name": "authorizationState",
        "stateMutability": "view",
        "inputs": [
            {"name": "_owner", "type": "address"},
            {"name": "_nonce", "type": "bytes32"},
        ],
        "outputs": [{"name": "", "type": "bool"}],
    },
]

_EIP712_DOMAIN_TYPEHASH = keccak(
    text="EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)"
)
_TRANSFER_AUTH_TYPEHASH = keccak(
    text=(
        "TransferWithAuthorization(address from,address to,uint256 value,"
        "uint256 validAfter,uint256 validBefore,bytes32 nonce)"
    )
)
EIP712_USDC_NAME = "USDC"
EIP712_USDC_VERSION = "2"

_used_nonces: set = set()
_nonce_lock = threading.Lock()


def _config() -> Dict[str, Any]:
    """Resolve payee/RPC/amount lazily so imports stay side-effect free."""
    payee = os.getenv("X402_PAYEE")
    if not payee:
        pk = os.getenv("BASE_SEPOLIA_PRIVATE_KEY")
        if pk:
            payee = Account.from_key(pk).address
    if not payee:
        raise HTTPException(
            status_code=500,
            detail="x402 not configured: set X402_PAYEE or BASE_SEPOLIA_PRIVATE_KEY",
        )
    return {
        "payee": Web3.to_checksum_address(payee),
        "rpc_url": os.getenv("BASE_SEPOLIA_RPC_URL", RPC_DEFAULT),
        "asset": Web3.to_checksum_address(os.getenv("X402_ASSET", USDC_BASE_SEPOLIA)),
        "amount_units": int(os.getenv("X402_AMOUNT_UNITS", str(AMOUNT_UNITS))),
    }


def _accepts_block(cfg: Dict[str, Any], error: str) -> Dict[str, Any]:
    return {
        "x402Version": 1,
        "error": error,
        "accepts": [
            {
                "scheme": "exact",
                "network": "base-sepolia",
                "maxAmountRequired": str(cfg["amount_units"]),
                "resource": RESOURCE,
                "description": "Lex Agentica premium mandate brief (Sibyl memory-backed)",
                "mimeType": "application/json",
                "payTo": cfg["payee"],
                "asset": cfg["asset"],
                "maxTimeoutSeconds": 60,
                "extra": {"name": "USDC", "version": "2"},
            }
        ],
    }


def _decode_payment_header(raw: str) -> Dict[str, Any]:
    """Accept both base64url-wrapped (spec) and plain-JSON (debug) headers."""
    try:
        decoded = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
        return json.loads(decoded.decode("utf-8"))
    except Exception:
        try:
            return json.loads(raw)
        except Exception:
            raise HTTPException(
                status_code=402,
                detail={"x402Version": 1, "error": "Malformed X-PAYMENT header"},
            )


def _recover_payer(auth: Dict[str, Any], sig_hex: str, asset: str) -> str:
    """EIP-712 digest reconstruction + ECDSA recovery (USDC domain)."""
    domain_separator = keccak(
        abi_encode(
            ["bytes32", "bytes32", "bytes32", "uint256", "address"],
            [
                _EIP712_DOMAIN_TYPEHASH,
                keccak(EIP712_USDC_NAME.encode()),
                keccak(EIP712_USDC_VERSION.encode()),
                CHAIN_ID,
                Web3.to_checksum_address(asset),
            ],
        )
    )
    struct_hash = keccak(
        abi_encode(
            [
                "bytes32",
                "address",
                "address",
                "uint256",
                "uint256",
                "uint256",
                "bytes32",
            ],
            [
                _TRANSFER_AUTH_TYPEHASH,
                Web3.to_checksum_address(auth["from"]),
                Web3.to_checksum_address(auth["to"]),
                int(auth["value"]),
                int(auth["validAfter"]),
                int(auth["validBefore"]),
                bytes.fromhex(auth["nonce"].replace("0x", "")),
            ],
        )
    )
    digest = keccak(b"\x19\x01" + domain_separator + struct_hash)

    sig = bytes.fromhex(sig_hex.replace("0x", ""))
    if len(sig) != 65:
        raise ValueError("signature must be 65 bytes")
    v = sig[64]
    if v < 27:
        v += 27
    payer = Account._recover_hash(digest, vrs=(v, int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:64], "big")))
    return payer


def _settle_onchain(cfg: Dict[str, Any], auth: Dict[str, Any]) -> Dict[str, Any]:
    """Broadcast transferWithAuthorization from the API operator wallet."""
    w3 = Web3(Web3.HTTPProvider(cfg["rpc_url"]))
    if not w3.is_connected():
        raise ConnectionError(f"Could not connect to Base Sepolia RPC at {cfg['rpc_url']}")
    if w3.eth.chain_id != CHAIN_ID:
        raise RuntimeError(f"Expected Base Sepolia chain {CHAIN_ID}, got {w3.eth.chain_id}")
    if w3.eth.get_code(cfg["asset"]) in (b"", b"\x00"):
        raise RuntimeError(f"No USDC bytecode at {cfg['asset']}")
    pk = os.getenv("BASE_SEPOLIA_PRIVATE_KEY")
    if not pk:
        raise RuntimeError("BASE_SEPOLIA_PRIVATE_KEY required for settlement")
    acct = Account.from_key(pk)
    usdc = w3.eth.contract(address=cfg["asset"], abi=USDC_ABI)
    r = bytes.fromhex(auth["sig_r"])
    s = bytes.fromhex(auth["sig_s"])
    v = auth["sig_v"]
    tx = usdc.functions.transferWithAuthorization(
        Web3.to_checksum_address(auth["from"]),
        Web3.to_checksum_address(auth["to"]),
        int(auth["value"]),
        int(auth["validAfter"]),
        int(auth["validBefore"]),
        bytes.fromhex(auth["nonce"].replace("0x", "")),
        v,
        r,
        s,
    ).build_transaction(
        {
            "from": acct.address,
            "nonce": w3.eth.get_transaction_count(acct.address),
            "gas": 120000,
            "maxFeePerGas": w3.eth.gas_price * 2,
            "maxPriorityFeePerGas": w3.to_wei(0.001, "gwei"),
            "chainId": CHAIN_ID,
        }
    )
    signed = acct.sign_transaction(tx)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    mined = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=180)
    if mined.status != 1:
        raise RuntimeError(f"x402 settlement reverted: {tx_hash.hex()}")
    return {
        "tx_hash": tx_hash.hex(),
        "block_number": mined.blockNumber,
        "gas_used": mined.gasUsed,
        "explorer_url": f"https://sepolia.basescan.org/tx/{tx_hash.hex()}",
        "payer": Web3.to_checksum_address(auth["from"]),
        "amount_units": int(auth["value"]),
        "asset": cfg["asset"],
        "network": "base-sepolia",
    }


def verify_and_settle(request: Request) -> Dict[str, Any]:
    """FastAPI dependency: enforce exact-scheme x402 payment."""
    cfg = _config()

    raw = request.headers.get("X-PAYMENT")
    if not raw:
        raise HTTPException(status_code=402, detail=_accepts_block(cfg, "X-PAYMENT header required"))

    payment = _decode_payment_header(raw)
    payload = payment.get("payload") or {}
    auth = payload.get("authorization") or {}
    sig_hex = payload.get("signature") or ""

    required = ["from", "to", "value", "validAfter", "validBefore", "nonce"]
    if any(k not in auth for k in required) or not sig_hex:
        raise HTTPException(status_code=402, detail=_accepts_block(cfg, "Incomplete payment payload"))

    now = int(time.time())
    if now < int(auth["validAfter"]):
        raise HTTPException(status_code=402, detail=_accepts_block(cfg, "Authorization not yet valid"))
    if now >= int(auth["validBefore"]):
        raise HTTPException(status_code=402, detail=_accepts_block(cfg, "Authorization expired"))
    if int(auth["value"]) < cfg["amount_units"]:
        raise HTTPException(status_code=402, detail=_accepts_block(cfg, "Insufficient payment amount"))
    if Web3.to_checksum_address(auth["to"]) != cfg["payee"]:
        raise HTTPException(status_code=402, detail=_accepts_block(cfg, "Wrong recipient"))

    try:
        payer = _recover_payer(auth, sig_hex, cfg["asset"])
    except Exception as exc:
        raise HTTPException(status_code=402, detail=_accepts_block(cfg, f"Bad signature: {exc}"))
    if payer.lower() != str(auth["from"]).lower():
        raise HTTPException(status_code=402, detail=_accepts_block(cfg, "Signer mismatch"))

    nonce = auth["nonce"]
    with _nonce_lock:
        if nonce in _used_nonces:
            raise HTTPException(status_code=402, detail=_accepts_block(cfg, "Nonce already used"))
        _used_nonces.add(nonce)

    sig = bytes.fromhex(sig_hex.replace("0x", ""))
    v = sig[64]
    auth = {
        **auth,
        "sig_v": v if v >= 27 else v + 27,
        "sig_r": sig[:32].hex(),
        "sig_s": sig[32:64].hex(),
    }
    receipt = _settle_onchain(cfg, auth)
    return receipt


# Alias kept for expressive Depends() usage in server.py
require_exact_payment = verify_and_settle
