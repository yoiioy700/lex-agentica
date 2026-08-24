# Submission Checklist

## Non-negotiable evidence

- [ ] **Fresh session recall:** start a new Python process → `SibylMemoryEngine()` → `get_agent_dossier("agent_alpha_data")` returns dossier written in a previous session → **PASS**
- [ ] **Recalled state changes a decision:** same dossier → fed to `AutonomousArbiter.adjudicate_dispute()` → ruling differs from default-dossier ruling → **PASS** (`test_evaluation_routes_through_arbiter_and_reads_dossier`)
- [ ] **Deletion breaks core function:** `rm backend/data/sibyl_memory.db` → `pytest tests/` shows FAILURES → **PASS** (at minimum 4 tests fail)
- [ ] **No secrets committed:** `git grep -nE 'ghp_|-----BEGIN|AKIA'` returns zero → **PASS**
- [ ] **Suite hijau tanpa kredensial:** `pytest -q` → 20 passed + 1 skipped (ACP path skipif) → **PASS**
- [ ] **Real onchain action:** Base Sepolia tx hash visible on https://basescan.org (x402 settlement) → **PASS**
- [ ] **ACP mode e2e (with wallet):** `LEX_ACP_MODE=acp` → seller agent loop → job lifecycle through REQUEST → TRANSACTION → EVALUATION (Lex Arbiter) → **PASS**

## Demo materials (outside repo per team rule)

- [ ] Demo video 2-5 menit (narrated walkthrough, 1080p, voice-over)
- [ ] Video shows: litmus benchmark → fresh-session recall → arbiter reading dossier → x402 settlement tx on Basescan → ACP job flow
- [ ] Video uploaded to YouTube unlisted or IPFS

## Judge links

See [`docs/judge.md`](judge.md) for one-page shortcut to every claim with file:line, test, tx hash, and video timestamp.