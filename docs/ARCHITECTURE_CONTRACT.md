# Architecture Contract

## Critical memory path

```mermaid
flowchart LR
    A[Fresh API or ACP session] --> B[AutonomousArbiter]
    B --> C[get_agent_dossier]
    C --> D[Sibyl WARM memory]
    D --> E[defaults + dispute losses]
    E --> F[repeat-offender adjustment]
    F --> G[CaseRuling + decision proof]
    G --> H[save_agent_dossier]
    G --> I[Base live settlement or explicit simulation]
```

## Load-bearing behavior

| Memory operation | Consumer | Observable consequence |
|---|---|---|
| `get_agent_dossier` | Arbiter | Prior defaults aggravate a partial breach by up to 25 percentage points. |
| `save_agent_dossier` | Arbiter | The next fresh session sees the updated default/dispute history. |
| `get_agent_dossier` | Underwriter | Credit rating changes rejection, collateral ratio, and risk premium. |
| `search_precedents` / `search_statutes` | Arbiter | Legal rationale and citations survive process restarts. |
| `put_hot_mandate` / `get_hot_mandate` | API | Active mandate state survives beyond the request that created it. |

## Automated deletion gate

`backend/tests/test_ablation.py` uses a temporary database and never touches the developer database:

1. Engine A persists a repeat-offender dossier.
2. A fresh Engine B recalls it and returns a 45% slash for the partial breach.
3. The test deletes the database.
4. A fresh Engine C has no dossier and returns the baseline 20% slash.

```bash
cd backend
uv run pytest tests/test_ablation.py -q
```

The core proof is not “the database process crashes.” The proof is that the application still runs after memory deletion but makes a materially different, less informed legal decision.

## Settlement evidence contract

- `CaseRuling.decision_proof_hash` is a deterministic legal-decision proof.
- `CaseRuling.onchain_tx_hash` is populated only after a live transaction is mined.
- Mock receipts use a `sim_` identifier and never expose a BaseScan URL.
- Live mode validates Base Sepolia chain ID, verifies contract bytecode, waits for receipt status `1`, and exposes the real hash, block, gas, and explorer URL.
