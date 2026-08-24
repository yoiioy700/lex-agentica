# Architecture Contract

## Critical memory path

```mermaid
flowchart LR
    A[FastAPI route handler] --> B[AutonomousArbiter.adjudicate_dispute]
    B --> C[engine.get_agent_dossier]
    C --> D[Sibyl Memory SQLite + FTS5]
    D --> E[dossier returned]
    E --> F[adjudicate based on dossier]
    F --> G[engine.save_agent_dossier]
```

## Load-bearing calls

| Call | File | Line | What breaks without memory |
|---|---|---|---|
| `get_agent_dossier(agent_id)` | `lex_agentica/memory/engine.py` | 351 | Arbiter returns default 750-score ruling — no reputation history across sessions |
| `save_agent_dossier(dossier)` | `lex_agentica/memory/engine.py` | 324 | Post-ruling dossier update lost on restart; next cold session can't see default counts |
| `get_state(key)` → `Mandate.model_validate(payload)` | `lex_agentica/memory/engine.py` | 307-308 | Hot mandates don't survive restart — e2e settlement broken |
| `search_all_tiers(query)` | `lex_agentica/memory/engine.py` | 379 | Litmus benchmark gate (40%) fails — precedent recall returns zero |
| FTS5 `search` | `lex_agentica/memory/engine.py` | 363 | All cold-start recall latencies jump to ∞; memory-deletion litmus scenario fails |

## Deletion test

```
rm data/sibyl_memory.db
pytest tests/ -q  # must show FAILURES in specific tests
```

Tests that MUST fail after deletion:
- `tests/test_arbiter_and_underwriter.py::test_dossier_affects_ruling`
- `tests/test_memory.py` (all, memory engine cannot init)
- `tests/test_api_and_integration.py::test_create_mandate_and_onchain_settlement_e2e`
- `tests/test_acp_dual.py::test_evaluation_routes_through_arbiter_and_reads_dossier`
- `tests/test_x402.py::test_paid_request_verifies_and_settles`

## Cold-start evidence

A fresh Python process (no conversation history, no in-memory cache) that:
1. Initializes `SibylMemoryEngine()` — database file already exists from prior run
2. Calls `get_agent_dossier("agent_alpha_data")` — returns dossier with correct `total_deals` from prior arbitration
3. Feeds that dossier into `AutonomousArbiter.adjudicate_dispute()` — ruling differs from default-dossier ruling