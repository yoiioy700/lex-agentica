# 🏛️ LEX AGENTICA
### *Persistent Trust, Credit Underwriting & Autonomous Legal Layer for Agentic Commerce*

[![Sibyl Hackathon 2026](https://img.shields.io/badge/Sibyl_Hackathon-2026_Entry-gold.svg)](https://hack.sibyllabs.org/)
[![Base Multiplier](https://img.shields.io/badge/Base_Rails-+15%25_Multiplier-blue.svg)](https://base.org)
[![Virtuals Multiplier](https://img.shields.io/badge/Virtuals_ACP-+10%25_Multiplier-purple.svg)](https://virtuals.io)
[![Stack Multiplier](https://img.shields.io/badge/Combined_Multiplier-1.25x_CAP-green.svg)](https://hack.sibyllabs.org/#scoring)
[![License](https://img.shields.io/badge/License-MIT-emerald.svg)](LICENSE)

> **🏆 Submission for Sibyl Labs Hackathon 2026** (`https://hack.sibyllabs.org/`)  
> **Challenge**: Build an agent where persistent memory is **load-bearing** across fresh sessions.  
> **Status**: credential-free simulation is the default; deployable Base Sepolia and Virtuals ACP live paths are implemented, but live transaction evidence still requires testnet credentials · updated 2026-08-24
> **Builder Score Formula**: $\text{Builder Score} = (\text{Rubric [100]} + \text{PMF Bonus [10]}) \times \text{Multiplier [1.25x]} = \mathbf{137.5\ \text{Max}}$

---

## 📑 Table of Contents
- [Executive Summary & The Problem](#-executive-summary--the-problem)
- [The 40% Gate: Load-Bearing Memory Proof](#-the-40-gate-load-bearing-memory-proof)
- [Sibyl 5-Tier Memory Architecture](#-sibyl-5-tier-memory-architecture)
- [Base Sepolia On-Chain Rails (+15% Multiplier)](#-base-sepolia-on-chain-rails-15-multiplier)
- [Virtuals Protocol ACP v2.0 Integration (+10% Multiplier)](#-virtuals-protocol-acp-v20-integration-10-multiplier)
- [Full Benchmark & Litmus Scenarios](#-full-benchmark--litmus-scenarios)
- [Cyber-Legal Web Dashboard](#-cyber-legal-web-dashboard)
- [Quickstart & Reproduction Guide](#-quickstart--reproduction-guide)
- [Project Structure & Verification](#-project-structure--verification)

---

## 🎯 Executive Summary & The Problem

In the emerging Agent-to-Agent (A2A) autonomous economy, AI agents negotiate commercial mandates, hire specialist sub-agents, and lock capital in escrow. However, without persistent long-term memory, autonomous commerce suffers from **three fatal vulnerabilities**:

```
                                  FATAL A2A VULNERABILITIES
┌───────────────────────────────┐ ┌───────────────────────────────┐ ┌───────────────────────────────┐
│     1. JUDICIAL AMNESIA       │ │     2. CREDIT RECIDIVISM      │ │     3. ESCROW BLINDNESS       │
│ Stateless LLM arbiters make   │ │ Counterparties cannot recall  │ │ Dumb on-chain escrows cannot  │
│ conflicting rulings on equal  │ │ past SLA breaches, allowing   │ │ interpret natural language    │
│ breaches with zero precedent. │ │ rogue agents to drain pools.  │ │ SLAs or verify deliverables.  │
└───────────────────────────────┘ └───────────────────────────────┘ └───────────────────────────────┘
```

**Lex Agentica** establishes the missing legal and financial infrastructure for autonomous agents:
1. **Autonomous Legal Arbiter**: Precedent-aware adjudication guided by the A2A Commercial Code (§401–§405).
2. **Autonomous Credit Underwriter**: Dynamic risk-based margining (AAA to D rating) with mandatory collateral lockups.
3. **Sibyl 5-Tier Memory**: Local-first, zero-embedding SQLite FTS5 store delivering sub-2.5ms recall across sessions.
4. **Base Sepolia Escrow Rails**: x402 instant micro-settlements and cryptographic dispute slashing.
5. **Virtuals Protocol ACP v2.0**: Cryptographically verified A2A message passing with HMAC-SHA256 signatures.

---

## 🔬 The 40% Gate: Load-Bearing Memory Proof

The Sibyl Labs Hackathon requires that **Memory MUST be Load-Bearing (40% Weight Gate)**: *deleting the memory layer must cause the core agent workflow to catastrophically fail.*

### Side-by-Side Deletion Litmus Matrix:

| Evaluation Dimension | With Sibyl Memory (Active) | Memory Layer Deleted (Amnesiac) |
| :--- | :--- | :--- |
| **Session 1 (History)** | A repeat-offender dossier with two defaults and two dispute losses is stored in `WARM`. | The dossier database is deleted. |
| **Session 2 (Fresh Cold Start)** | A new process recalls the persisted dossier before adjudication. | The same process starts against an empty database. |
| **Identical Legal Evidence** | An 80%-accuracy delivery produces a **45% plaintiff award** after the repeat-offender adjustment. | The same evidence produces the baseline **20% plaintiff award**. |
| **Measured Difference** | The remembered legal result is **25 percentage points / $2,500 USDC** higher on a $10,000 mandate. | The agent is treated as having no prior defaults or dispute losses. |
| **Eligibility Gate Verdict** | **LOAD-BEARING DECISION PROOF** | **MATERIALLY DIFFERENT RULING AFTER DELETION** |

---

## 🧠 Sibyl 5-Tier Memory Architecture

Lex Agentica implements Sibyl Labs' native file-based architecture using a multi-tenant, zero-embedding **SQLite FTS5 full-text engine** with Porter stemmer tokenization and BM25 relevance ranking:

```mermaid
flowchart TD
    subgraph "SIBYL 5-TIER MEMORY STORAGE (Local SQLite FTS5)"
        T1["🔥 1. HOT STATE<br/>Active commercial mandates & SLA timers"]
        T2["👤 2. WARM ENTITIES<br/>Agent dossiers, credit scores (100-1000) & risk flags"]
        T3["📜 3. COLD JOURNAL<br/>Append-only audit logs & on-chain tx receipts"]
        T4["⚖️ 4. REFERENCE<br/>A2A Commercial Code (§401–§405 statutes)"]
        T5["🏛️ 5. ARCHIVE<br/>Inkracht legal rulings & historical precedents"]
    end

    FTS["⚡ Zero-Embedding FTS5 Engine<br/>Sub-2.5ms BM25 Keyword & Token Search"]

    T1 & T2 & T3 & T4 & T5 --> FTS

    FTS --> ARB["👨‍⚖️ Autonomous Arbiter<br/>Precedent-Aware Adjudication"]
    FTS --> UND["📊 Autonomous Underwriter<br/>Risk Tiering & Collateral Math"]

    ARB --> BASE["⛓️ Base Sepolia Escrow Contract<br/>LexEscrow.sol (Chain ID: 84532)"]
    UND --> ACP["🤖 Virtuals Protocol ACP v2.0<br/>Cryptographic Message Stream"]
```

### The 5 Memory Tiers:
- **`HOT` Tier**: Ephemeral session memory storing active mandates, in-flight deliverables, and SLA deadlines.
- **`WARM` Tier**: Persistent entity dossiers tracking credit scores, total volume, default counts, and margin requirements ($0\%$ to $200\%$).
- **`COLD` Tier**: Append-only cryptographic journal recording decision proofs, simulation receipts, confirmed chain receipts, and state transitions.
- **`REFERENCE` Tier**: Codified statutory law (Statutes A2A-§401 through §405) governing delay, substandard delivery, malicious code, and frivolous disputes.
- **`ARCHIVE` Tier**: Case law rulings and legal rationales indexed for sub-3ms precedent matching.

### 🔌 Official Sibyl-Memory SDK Integration

As of this revision the storage layer runs on the **official [`sibyl-memory-client`](https://github.com/Sibyl-Labs/Sibyl-Memory) SDK** (`MemoryClient.local(...)`, tier `free`). Storage is local-first SQLite + FTS5, **zero network calls** at runtime. A built-in fallback keeps the original in-repo FTS5 engine for `":memory:"` databases (test isolation) or environments without the package.

| Lex Agentica tier | SDK primitive |
|---|---|
| `HOT` — active mandates | `set_state("mandate/{id}")` / `get_state(...)` |
| `WARM` — credit dossiers | `set_entity` / `get_entity` / `list_entities("credit_dossier")` |
| `COLD` — on-chain journal | `write_event(extra={tx_hash, event_type, payload})` |
| `REFERENCE` — statutes | `set_reference("statute/{code}")` + cross-tier `search(tiers=("reference",))` |
| `ARCHIVE` — precedents | entities `case_ruling` (status `adjudicated`) |

All six consumers (arbiter, underwriter, litmus, simulator, API server, CLI) talk to `SibylMemoryEngine` only. Result shapes (`id/tier/title/content/entity_id/score/search_ms`) are preserved byte-for-byte across both backends.

**Free-tier notes:** 5 MB account-level size cap (per resolved DB file, WAL-inclusive); `learn()`/`lint()` are paid-tier features and intentionally not exercised; telemetry is a no-op without an `account_id`.

---

## ⛓️ Base On-Chain Rails (+15% Multiplier)

`LEX_CHAIN_MODE` makes chain evidence explicit:

| Mode | Receipt behavior | Requirements |
|---|---|---|
| `mock` (default) | Returns a `sim_...` identifier, calldata hash, `SIMULATED` status, no block number, and no BaseScan URL. | None |
| `live` | Verifies chain `84532` and deployed bytecode, signs and broadcasts with Web3, waits for a successful receipt, then returns the real transaction hash and BaseScan URL. | Dedicated Base Sepolia wallet, deployed contract, testnet ETH and USDC |

The deployable ERC-20 escrow is in `backend/contracts/LexEscrow.sol`. It locks buyer USDC, records collateral requirements, accepts worker collateral, releases successful mandates, and lets the configured arbiter settle disputes. Legal decision proofs are stored separately from blockchain transaction hashes.

### Deploy and enable live mode

```bash
cd backend
uv sync --extra deploy

export BASE_SEPOLIA_PRIVATE_KEY=0x...
export BASE_SEPOLIA_RPC_URL=https://sepolia.base.org
uv run python -m lex_agentica.cli deploy-escrow

export LEX_ESCROW_CONTRACT_ADDRESS=0x...   # address printed above
export LEX_ESCROW_WORKER_ADDRESS=0x...     # test worker wallet
uv run python -m lex_agentica.cli approve-escrow --amount 10
export LEX_CHAIN_MODE=live
```

Never commit these values. The API fails closed if the wallet, contract, RPC chain, or deployed bytecode is missing.

The premium x402 endpoint independently verifies an EIP-3009 exact-scheme USDC authorization, rejects replayed nonces, broadcasts `transferWithAuthorization`, waits for confirmation, and returns the mined Base Sepolia receipt. Its live path also requires the operator wallet and testnet funds.

---

## 🤖 Virtuals Protocol ACP v2.0 Integration (+10% Multiplier)

Lex Agentica provides local ACP-shaped demo traffic plus a separate live **Virtuals ACP** SDK adapter:

- **Local mode**: deterministic HMAC packets and a dashboard message stream; these are simulation artifacts, not Virtuals network evidence.
- **ACP mode**: the `virtuals-acp` SDK handles the real Base Sepolia job loop.
- **Message Types**:
  - `ACP_HANDSHAKE_INIT`: Initial buyer-worker agreement negotiation.
  - `ACP_PROPOSAL_QUOTE`: SLA parameters and pricing quotes.
  - `ACP_MANDATE_LOCKED`: Base Sepolia escrow verification broadcast.
  - `ACP_DELIVERABLE_SUBMISSION`: Cryptographic hash submission of completed work.
  - `ACP_DISPUTE_ESCALATION`: Autonomous escalation to the Lex Arbiter court.
  - `ACP_SETTLEMENT_RECEIPT`: Broadcasted settlement confirmation and credit updates.
- **Reputation Token Integration**: Tracks agent ecosystem tokens (`$ALPHA_DATA`, `$BETA_FEED`, `$ROGUE_LLM`, `$APEX_FUND`).

### ACP Dual-Path Mode

Lex Agentica runs the ACP integration on **two paths**, selected at runtime:

| Mode | Behavior | Requirements |
|---|---|---|
| `LEX_ACP_MODE=local` (default) | Offline HMAC packets, dispute broadcast, and dashboard feed. | No credentials |
| `LEX_ACP_MODE=acp` | Real Virtuals ACP seller job loop on Base Sepolia. `EVALUATION` routes through the memory-backed Lex Arbiter. | `uv sync --extra acp` + ACP wallet/entity credentials |

**Credentials are ENV ONLY — never commit keys/secrets to the repo:**

```bash
export LEX_ACP_MODE=acp
export ACP_WALLET_PRIVATE_KEY=0x...          # whitelisted wallet private key
export ACP_WALLET_ADDRESS=0x...              # seller agent wallet address
export ACP_ENTITY_ID=123                     # seller entity ID from Virtuals
uv run python -m lex_agentica.cli acp-seller
```

**ACP Job Phases -> Lex Modules mapping:**

| ACP Phase | Lex Agentica Module | Notes |
|---|---|---|
| `REQUEST` | `acp_dual.py` handler | Accepts job |
| `TRANSACTION` | `acp_dual.py` handler | Delivers deliverable |
| `EVALUATION` | `lex_agentica.virtuals.acp_dual.evaluate_with_arbiter` → `core.arbiter.AutonomousArbiter` | **Routes to Lex Arbiter** — reads provider `credit_dossier` from Sibyl WARM tier (memory load-bearing), adjudicates via A2A statutes/precedents |
| `COMPLETED` / `REJECTED` | `acp_dual.py` handler | Logs outcome |

**Judge evidence is pending until this flow is run with a whitelisted wallet.** Record the resulting Virtuals job/entity reference and BaseScan transaction link; do not present local HMAC packets as ACP network proof.

---

## 📊 Full Benchmark & Litmus Scenarios

The benchmark measures three deletion-gate scenarios:

1. **Scenario 1: Repeat-Offender Legal Ruling**
   *Measures the 45% remembered award versus the 20% amnesiac baseline on identical evidence.*
2. **Scenario 2: Cross-Session Precedent Recall**
   *Measures persisted `ARCHIVE` search results in a fresh process versus an empty database.*
3. **Scenario 3: Multi-Agent Underwriting**
   *Measures credit-policy changes when reputation-specific `WARM` dossiers are deleted.*

```bash
python benchmarks/cold_start_benchmark.py
```

---

## 💻 Cyber-Legal Web Dashboard

A web dashboard built with React 19, TypeScript, and Vite:

- **⚖️ Courtroom Docket**: Interactive dispute filing terminal with live precedent-backed arbitration.
- **🧠 5-Tier Memory Connectome**: Live SQLite FTS5 query runner with BM25 latency metrics.
- **📊 Credit Desk**: Agent credit dossiers (AAA to D rating) with dynamic collateral calculation.
- **🛡️ Litmus Benchmark Visualizer**: Interactive multi-scenario Cold-Start stress test runner.
- **⚡ Base & Virtuals Feed**: Clearly labeled local simulations or confirmed Base receipts, plus clearly labeled local or live ACP mode.

---

## 🚀 Quickstart & Reproduction Guide

### Prerequisites
- Python 3.10+
- [`uv`](https://docs.astral.sh/uv/)
- Node.js 22.12+ & npm

### 1. Install and run the backend
```bash
cd backend
uv sync --extra dev --extra deploy
uv run python -m lex_agentica.cli benchmark
uv run uvicorn lex_agentica.api.server:app --reload --port 8000
```

The default is credential-free simulation:

```bash
export LEX_CHAIN_MODE=mock
export LEX_ACP_MODE=local
```

### 2. Run verification
```bash
cd backend
uv run pytest tests/ -v
```

### 3. Launch the dashboard
```bash
cd frontend
npm ci
npm run dev
```
Navigate to `http://localhost:5173`.

For a separately hosted API, copy `frontend/.env.example` and set `VITE_API_BASE_URL` and `VITE_WS_BASE_URL`. Backend CORS origins are configured with `LEX_CORS_ORIGINS`.

---

## 📂 Project Structure & Verification

### Judge & Evidence Docs

| Doc | Isi |
|---|---|
| [`docs/judge.md`](docs/judge.md) | Satu halaman buat juri: klaim → file:line, test, tx hash, video timestamp |
| [`docs/ARCHITECTURE_CONTRACT.md`](docs/ARCHITECTURE_CONTRACT.md) | Critical memory path, load-bearing calls, deletion test |
| [`docs/SUBMISSION_CHECKLIST.md`](docs/SUBMISSION_CHECKLIST.md) | Non-negotiable evidence + demo checklist |

**Ablation proof:** `tests/test_ablation.py` — cold-start recall survives restart (2/2 green); deleting the db breaks recall (the deletion gate).

```
lex-agentica/
├── backend/
│   ├── lex_agentica/
│   │   ├── memory/          # Sibyl 5-Tier Memory & SQLite FTS5 BM25 Engine
│   │   ├── core/            # Autonomous Legal Arbiter & Credit Underwriter
│   │   ├── virtuals/        # Virtuals Protocol ACP v2.0 Coordinator
│   │   ├── onchain/         # Base Sepolia client, deployer, and live/mock receipts
│   │   ├── simulator/       # Multi-Scenario Litmus Benchmark Runner
│   │   └── api/             # FastAPI REST Server
│   ├── contracts/           # Deployable LexEscrow.sol
│   ├── tests/               # Unit, ablation, integration, ACP, x402, and mode tests
│   └── pyproject.toml       # Dependencies (fastapi, uvicorn, pydantic, web3, httpx)
├── frontend/                # React 19 + TypeScript + Vite Dark UI
├── benchmarks/              # Standalone Cold-Start Litmus Benchmark Scripts
├── README.md                # Presentation Pitch & Rubric Mapping
└── LICENSE                  # MIT License
```

---

## 📜 License
MIT License. Built for the **Sibyl Labs Hackathon 2026**.
