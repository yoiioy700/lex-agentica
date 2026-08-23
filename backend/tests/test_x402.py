"""x402 exact-scheme gate: 402 flow + EIP-712 verify + nonce replay (offline)."""
import base64
import json
import time

import pytest
from eth_account import Account
from eth_utils import keccak
from eth_abi import encode as abi_encode
from fastapi.testclient import TestClient

from lex_agentica.api import x402
from lex_agentica.api.server import app

PAYEE = "0x000000000000000000000000000000000000dEaD"
client = TestClient(app)

# Valid CreateMandateRequest body — premium endpoint is POST-only.
BODY = {
    "buyer_agent_id": "buyer-A",
    "worker_agent_id": "worker-B",
    "title": "premium-brief",
    "amount_usdc": 100,
    "category": "research",
    "max_latency_ms": 5000,
    "required_accuracy_pct": 99.0,
}


def _make_header(key: bytes, nonce_hex: str, value: int = 10000) -> str:
    acct = Account.from_key(key)
    now = int(time.time())
    auth = {
        "from": acct.address,
        "to": PAYEE,
        "value": value,
        "validAfter": now - 10,
        "validBefore": now + 300,
        "nonce": nonce_hex,
    }
    domain = keccak(abi_encode(
        ["bytes32", "bytes32", "bytes32", "uint256", "address"],
        [x402._EIP712_DOMAIN_TYPEHASH, keccak(b"USDC"), keccak(b"2"), 84532,
         x402.USDC_BASE_SEPOLIA],
    ))
    struct = keccak(abi_encode(
        ["bytes32", "address", "address", "uint256", "uint256", "uint256", "bytes32"],
        [x402._TRANSFER_AUTH_TYPEHASH, acct.address, PAYEE, value,
         now - 10, now + 300, bytes.fromhex(nonce_hex)],
    ))
    digest = keccak(b"\x19\x01" + domain + struct)
    try:
        signed = acct.unsafe_sign_hash(digest)
    except AttributeError:
        signed = acct.signHash(digest)
    payment = {
        "x402Version": 1,
        "scheme": "exact",
        "payload": {"authorization": auth, "signature": signed.signature.hex()},
    }
    return base64.urlsafe_b64encode(json.dumps(payment).encode()).decode().rstrip("=")


def test_paywall_402_without_header(monkeypatch):
    monkeypatch.setenv("X402_PAYEE", PAYEE)
    resp = client.post("/api/v1/mandates/premium", json=BODY)
    assert resp.status_code == 402
    body = resp.json()["detail"]
    assert body["accepts"][0]["maxAmountRequired"] == "10000"
    assert body["accepts"][0]["payTo"] == PAYEE


def test_paid_request_verifies_and_settles(monkeypatch):
    monkeypatch.setenv("X402_PAYEE", PAYEE)

    def fake_settle(cfg, auth):
        return {"tx_hash": "0xfake", "payer": auth["from"], "amount_units": auth["value"]}

    monkeypatch.setattr(x402, "_settle_onchain", fake_settle)
    key = b"\x22" * 32
    payer = Account.from_key(key).address
    header = _make_header(key, "cd" * 32)
    resp = client.post("/api/v1/mandates/premium", headers={"X-PAYMENT": header}, json=BODY)
    assert resp.status_code == 200, resp.text
    assert resp.json()["settlement"]["payer"].lower() == payer.lower()


def test_nonce_replay_rejected(monkeypatch):
    monkeypatch.setenv("X402_PAYEE", PAYEE)
    monkeypatch.setattr(
        x402, "_settle_onchain", lambda cfg, auth: {"tx_hash": "0xfake"}
    )
    key = b"\x33" * 32
    header = _make_header(key, "ee" * 32)
    first = client.post("/api/v1/mandates/premium", headers={"X-PAYMENT": header}, json=BODY)
    assert first.status_code == 200
    replay = client.post("/api/v1/mandates/premium", headers={"X-PAYMENT": header}, json=BODY)
    assert replay.status_code == 402
    assert "Nonce" in replay.json()["detail"]["error"]
