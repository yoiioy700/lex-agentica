# Judge Brief — Lex Agentica

**Repo:** github.com/yoiioy700/lex-agentica

**Challenge:** Sibyl Labs Hackathon 2026 — persistent memory must be load-bearing across fresh sessions.

**One-liner:** Lex Agentica uses persistent agent dossiers and precedents to change underwriting and legal outcomes across sessions, then can execute the resulting escrow settlement on Base Sepolia.

## 90-second proof

1. Persist a repeat-offender dossier in Sibyl WARM memory.
2. Start a fresh engine with no conversation or Python object carried over.
3. Adjudicate an 80%-accuracy delivery: remembered defaults aggravate the refund from 20% to 45%.
4. Delete the database and repeat: the fresh arbiter loses the dossier and returns the baseline 20% refund.
5. Show the dashboard identifying every Base and ACP artifact as either local simulation or live evidence.

The automated deletion proof is `backend/tests/test_ablation.py::test_deleting_memory_changes_the_legal_ruling`.

## Evidence map

| Claim | Proof |
|---|---|
| Arbiter recalls the worker dossier before ruling | `backend/lex_agentica/core/arbiter.py` → `get_agent_dossier` |
| Persisted repeat-offender history changes the award | `AutonomousArbiter._apply_reputation_adjustment` + `tests/test_ablation.py` |
| Rulings compound into future reputation | `_update_dossiers_post_ruling` → `save_agent_dossier` |
| Cold-start persistence and deletion gate | `tests/test_ablation.py` |
| Underwriting changes collateral using WARM memory | `core/underwriter.py` + `tests/test_arbiter_and_underwriter.py` |
| Mock chain artifacts cannot be mistaken for transactions | `onchain/escrow_client.py` + `tests/test_onchain_modes.py` |
| Deployable ERC-20 escrow and live receipt confirmation | `contracts/LexEscrow.sol`, `onchain/deploy.py`, `BaseEscrowClient._broadcast` |
| x402 exact authorization, replay guard, and live confirmation path | `api/x402.py` + `tests/test_x402.py` |
| ACP EVALUATION routes through the memory-backed arbiter | `virtuals/acp_dual.py` + `tests/test_acp_dual.py` |

## Reproduce without credentials

```bash
cd backend
uv sync --extra dev --extra deploy
uv run pytest -q
uv run python -m lex_agentica.cli benchmark
uv run python -m lex_agentica.cli underwrite agent_rogue_miner --amount 5000
```

```bash
cd frontend
npm ci
npm run lint
npm run build
```

## Live evidence slots

Do not claim these until the links are real and publicly inspectable:

- Deployed LexEscrow address: `PENDING`
- Confirmed Base Sepolia mandate/settlement transaction: `PENDING`
- Confirmed x402 USDC transaction: `PENDING`
- Virtuals ACP job/entity reference and transaction: `PENDING`
- Demo video: `PENDING`

## Current status

- Credential-free memory, arbitration, underwriting, local ACP, and chain simulation: implemented.
- Live Base client, contract deployment, USDC approval, and x402 confirmation paths: implemented but not yet executed in this repository revision.
- Virtuals ACP seller adapter: implemented but not yet executed with a whitelisted wallet.
