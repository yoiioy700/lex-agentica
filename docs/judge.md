# Judge Brief — Lex Agentica

**Repo:** github.com/yoiioy700/lex-agentica · **Branch:** main
**Challenge:** Sibyl Labs Hackathon 2026 — persistent memory must be *load-bearing* across fresh sessions.
**Score math:** `(Rubric 100 + PMF 10) × Multiplier 1.25 = 137.5 max`
**One-liner:** Lex Agentica = agent commerce + autonomous arbitration + credit underwriting, where every ruling is driven by what Sibyl Memory remembers about each agent — across fresh sessions.

---

## The money shot (90-second version)

1. **Session A** — an agent defaults on a mandate. Lex Arbiter rules against it, then writes the outcome to the agent's **credit dossier** in Sibyl Memory (`WARM` tier, SQLite+FTS5).
2. **Deletion gate** — wipe the database. The whole reputation layer vanishes.
3. **Session B** — a *fresh process* cold-starts with zero chat history. It reads the dossier from Sibyl first, and **rules differently** because of what it remembers. Memory is not a cache — it's the verdict.

---

## Evidence map (every claim → exact proof)

| # | Claim | Proof |
|---|---|---|
| 1 | Arbiter reads provider dossier before ruling | `lex_agentica/core/arbiter.py:52-53` (`get_agent_dossier`) |
| 2 | Ruling writes back to dossier (compounding) | `lex_agentica/core/arbiter.py:93` + `:169-208` (`_update_dossiers_post_ruling` → `save_agent_dossier`) |
| 3 | Dossier persisted in Sibyl Memory (SQLite + FTS5) | `lex_agentica/memory/engine.py:324` (save) · `:351` (get) · `:363` (FTS5 search) |
| 4 | Cold-start recall works | `pytest tests/test_memory.py::test_cold_start_recall` (or `tests/test_arbiter_and_underwriter.py::test_dossier_affects_ruling`) |
| 5 | Deletion breaks core function | `rm backend/data/sibyl_memory.db && pytest tests/` → dossier tests FAIL. Auto-verified by `tests/test_ablation.py` |
| 6 | x402 exact-scheme settlement (USDC $0.01, Base Sepolia) | `tests/test_x402.py` — 3/3 green: 402-without-header, paid-request-settles, nonce-replay-rejected |
| 7 | ACP dual-path: EVALUATION → Lex Arbiter + dossier | `lex_agentica/virtuals/acp_dual.py:build_on_new_task` → `evaluate_with_arbiter` → `tests/test_acp_dual.py` (3 passed, 1 skipped w/o wallet) |
| 8 | Litmus benchmark — memory ON vs OFF divergence | `python -m lex_agentica.cli benchmark` — 40% gate: memory deleted = recall fails = capital loss scenario |
| 9 | Real onchain tx (Base Sepolia) | **`https://basescan.org/tx/0x…`** — hash diisi setelah siklus ACP e2e dengan wallet (DoD) |
| 10 | Full suite | `pytest -q` → **20 passed, 1 skipped** (skip = ACP path tanpa kredensial, by design) |

---

## Quick reproduction

```bash
cd backend
python -m pytest -q                # 20 passed, 1 skipped
python -m lex_agentica.cli benchmark   # litmus: memory ON vs OFF
python -m lex_agentica.cli underwrite agent_alpha_data --amount 5000
uvicorn lex_agentica.api.server:app    # API + dashboard
```

## Env (ACP mode — never commit these)

```bash
export LEX_ACP_MODE=acp
export ACP_WALLET_PRIVATE_KEY=0x…
export ACP_WALLET_ADDRESS=0x…
export ACP_ENTITY_ID=…
```

## Status

- ✅ x402 settlement · ✅ ACP dual-path · ✅ docs (contract/checklist/judge) · ⏳ ACP e2e siklus nyata (menunggu wallet) · ⏳ demo video 2-5 menit (terpisah dari repo, aturan tim)