"""Sibyl 5-Tier Persistent Memory Engine for Lex Agentica.

Storage backends:
- SDK path (default): official sibyl-memory-client MemoryClient when installed
  and db_path is a real file path. Local-first, SQLite + FTS5, zero network.
- Fallback path: legacy in-repo FTSStore (used for ":memory:" test isolation
  or when the SDK package is absent).

Public surface is unchanged: all six consumers (arbiter, underwriter,
litmus, simulator, api/server, cli) keep calling the same methods and
receive the same result shapes ({id,tier,title,content,entity_id,tags,
metadata,created_at,score,search_ms}).
"""
from datetime import datetime, timezone
import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from lex_agentica.core.models import (
    CreditDossier,
    CreditRating,
    MemoryRecord,
    MemoryTier,
    CaseRuling,
    Mandate,
)
from lex_agentica.memory.fts_store import FTSStore
from lex_agentica.memory.statutes import DEFAULT_STATUTES, DEFAULT_INITIAL_PRECEDENTS

# --- Official SDK detection (Sibyl-Labs/Sibyl-Memory, sibyl-memory-client) ---
try:
    from sibyl_memory_client import MemoryClient
    from sibyl_memory_client.exceptions import NotFoundError as _SDKNotFound
    _SDK_AVAILABLE = True
except Exception:  # pragma: no cover - SDK absent -> fallback store
    MemoryClient = None  # type: ignore
    _SDKNotFound = Exception  # type: ignore
    _SDK_AVAILABLE = False


# Legacy tier label -> SDK cross-tier search tag.
# SDK tags: entity | state | reference | journal (ValueError otherwise).
_TIER_TO_SDK: Dict[str, tuple] = {
    "HOT": ("state",),
    "WARM": ("entity",),
    "COLD": ("journal",),
    "REFERENCE": ("reference",),
    "ARCHIVE": ("entity",),
}
_SDK_TIER_TO_LABEL = {"entity": "WARM", "state": "HOT", "reference": "REFERENCE", "journal": "COLD"}


def _sdk_hit_to_legacy(hit: Dict[str, Any], elapsed_ms: float) -> Dict[str, Any]:
    """Normalize an SDK search hit into the legacy FTSStore result shape.

    SDK hit: {tier, key, category, body, rank, snippet, ts}.
    Legacy:  {id, tier, title, content, entity_id, tags, metadata,
              created_at, score, search_ms}.
    """
    raw_tier = hit.get("tier", "")
    legacy_tier = _SDK_TIER_TO_LABEL.get(raw_tier, raw_tier.upper())
    key = hit.get("key", "")
    body = hit.get("body")
    if isinstance(body, str):
        try:
            body_parsed = json.loads(body)
        except Exception:
            body_parsed = body
    else:
        body_parsed = body

    title = ""
    content = ""
    entity_id = ""
    tags: List[str] = []
    metadata: Dict[str, Any] = {}
    if isinstance(body_parsed, dict):
        title = body_parsed.get("title") or body_parsed.get("name") or key
        content = (
            body_parsed.get("content")
            or body_parsed.get("summary")
            or json.dumps(body_parsed, ensure_ascii=False)[:800]
        )
        # entity_id heuristics mirroring legacy record fields
        entity_id = (
            body_parsed.get("code")
            or body_parsed.get("case_id")
            or body_parsed.get("agent_id")
            or key.split("/")[-1]
            if key
            else ""
        ) or key
        tags = body_parsed.get("tags") or []
        metadata = dict(body_parsed)
    else:
        content = str(body_parsed)[:800]
        title = key
        entity_id = key

    try:
        score = float(hit.get("rank", 0))  # bm25, negative = stronger (legacy parity)
    except Exception:
        score = 0.0

    return {
        "id": key,
        "tier": legacy_tier,
        "title": str(title)[:200],
        "content": str(content)[:2000],
        "entity_id": str(entity_id),
        "tags": tags if isinstance(tags, list) else [],
        "metadata": metadata if isinstance(metadata, dict) else {"value": metadata},
        "created_at": hit.get("ts", ""),
        "score": score,
        "search_ms": elapsed_ms,
        "snippet": hit.get("snippet", ""),
    }


def _seed_dossiers() -> List[CreditDossier]:
    """Baseline counterparty dossiers (identical on both storage paths)."""
    return [
        CreditDossier(agent_id="agent_alpha_data", name="Alpha Data Scraper 9000",
                      credit_score=850, rating=CreditRating.AAA, total_deals=48,
                      successful_deals=48, default_count=0, dispute_loss_count=0,
                      total_volume_usdc=24000.0, required_collateral_ratio=0.0,
                      max_credit_limit_usdc=25000.0, risk_flags=[]),
        CreditDossier(agent_id="agent_beta_oracle", name="Beta Price Streamer",
                      credit_score=720, rating=CreditRating.A, total_deals=32,
                      successful_deals=30, default_count=0, dispute_loss_count=1,
                      total_volume_usdc=15200.0, required_collateral_ratio=0.2,
                      max_credit_limit_usdc=10000.0, risk_flags=["LATENCY_SPIKE_WARNING"]),
        CreditDossier(agent_id="agent_rogue_miner", name="Rogue Sub-LLM Miner",
                      credit_score=420, rating=CreditRating.CCC, total_deals=14,
                      successful_deals=8, default_count=3, dispute_loss_count=3,
                      total_volume_usdc=4500.0, required_collateral_ratio=1.5,
                      max_credit_limit_usdc=500.0,
                      risk_flags=["REPEATED_SLA_BREACH", "STALE_DATA_RECIDIVIST", "UNCOLLATERALIZED_PROHIBITED"]),
    ]


class SibylMemoryEngine:
    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            default_dir = Path(__file__).resolve().parent.parent.parent
            db_path = str(default_dir / "sibyl_memory.db")

        self.db_path = db_path
        self._use_sdk = False
        self._client = None
        self.store: Optional[FTSStore] = None

        # ":memory:" forces the fallback path: the SDK maps paths to files and
        # would materialize a literal ":memory:" file, breaking test isolation.
        use_sdk = _SDK_AVAILABLE and db_path != ":memory:"
        if use_sdk:
            try:
                self._client = MemoryClient.local(str(db_path), tier="free")
                self._use_sdk = True
            except Exception:
                self._use_sdk = False
                self._client = None

        if not self._use_sdk:
            self.store = FTSStore(db_path=self.db_path)

        self._seed_reference_and_initial_data()

    # ------------------------------------------------------------------
    # Storage primitive helpers (SDK path)
    # ------------------------------------------------------------------
    def _sdk_wipe(self) -> None:
        # ponytail: rebuild-by-file instead of raw DELETEs — raw SQL bypasses
        # SDK maintenance triggers (FTS5/search_shadow) and can poison derived
        # state; swap to a supported SDK reset API when one ships.
        assert self._client is not None
        try:
            self._client._storage.close()
        except Exception:
            pass
        Path(self.db_path).unlink(missing_ok=True)
        self._client = MemoryClient.local(self.db_path, tier="free")

    # ------------------------------------------------------------------
    # Seeding
    # ------------------------------------------------------------------
    def _seed_reference_and_initial_data(self) -> None:
        if self._use_sdk:
            c = self._client
            assert c is not None
            # REFERENCE: statutes (idempotent probe on first statute key)
            try:
                has_ref = c.get_reference("statute/A2A-\u00a7401") is not None
            except _SDKNotFound:
                has_ref = False
            except Exception:
                has_ref = True  # probe failed; do not double-seed blindly
            if not has_ref:
                for statute in DEFAULT_STATUTES:
                    c.set_reference(
                        f"statute/{statute['code']}",
                        {
                            "title": f"Statute {statute['code']}: {statute['title']}",
                            "content": statute["content"],
                            "code": statute["code"],
                            "category": statute["category"],
                            "tags": statute["tags"],
                        },
                        metadata={"category": statute["category"], "code": statute["code"]},
                    )
            # ARCHIVE: adjudicated precedents live as searchable entities
            try:
                has_cases = c.get_entity("case_ruling", "CASE-2026-088") is not None
            except _SDKNotFound:
                has_cases = False
            except Exception:
                has_cases = True
            if not has_cases:
                for prec in DEFAULT_INITIAL_PRECEDENTS:
                    c.set_entity(
                        "case_ruling",
                        prec["case_id"],
                        {
                            "title": f"Precedent {prec['case_id']}: {prec['title']}",
                            "summary": prec["summary"],
                            "breach_code": prec["breach_code"],
                            "case_id": prec["case_id"],
                            "tags": prec["tags"],
                        },
                        status="adjudicated",
                    )
            # WARM: baseline dossiers
            try:
                has_dossier = c.get_entity("credit_dossier", "agent_alpha_data") is not None
            except _SDKNotFound:
                has_dossier = False
            except Exception:
                has_dossier = True
            if not has_dossier:
                for agent in _seed_dossiers():
                    self.save_agent_dossier(agent)
            return

        # ---- Fallback path (original logic, preserved verbatim) ----
        assert self.store is not None
        counts = self.store.count_by_tier()

        if counts.get(MemoryTier.REFERENCE.value, 0) == 0:
            for statute in DEFAULT_STATUTES:
                self.store.insert_record(
                    record_id=f"STATUTE-{statute['code']}",
                    tier=MemoryTier.REFERENCE.value,
                    title=f"Statute {statute['code']}: {statute['title']}",
                    content=statute["content"],
                    entity_id=statute["code"],
                    tags=statute["tags"],
                    metadata={"category": statute["category"], "code": statute["code"]},
                )

        if counts.get(MemoryTier.ARCHIVE.value, 0) == 0:
            for prec in DEFAULT_INITIAL_PRECEDENTS:
                self.store.insert_record(
                    record_id=f"PRECEDENT-{prec['case_id']}",
                    tier=MemoryTier.ARCHIVE.value,
                    title=f"Precedent {prec['case_id']}: {prec['title']}",
                    content=f"Summary: {prec['summary']}. Breach Code: {prec['breach_code']}",
                    entity_id=prec["case_id"],
                    tags=prec["tags"],
                    metadata={"case_id": prec["case_id"], "breach_code": prec["breach_code"]},
                )

        if counts.get(MemoryTier.WARM.value, 0) == 0:
            for agent in _seed_dossiers():
                self.save_agent_dossier(agent)

    # ==================================================================
    # 1. HOT TIER (Active Mandates & Cases)
    # ==================================================================
    def put_hot_mandate(self, mandate: Mandate) -> None:
        if self._use_sdk:
            assert self._client is not None
            self._client.set_state(f"mandate/{mandate.mandate_id}", mandate.model_dump())
            return
        assert self.store is not None
        self.store.insert_record(
            record_id=f"MANDATE-{mandate.mandate_id}",
            tier=MemoryTier.HOT.value,
            title=f"Active Mandate: {mandate.title}",
            content=(
                f"Mandate {mandate.mandate_id} between {mandate.buyer_agent_id} and "
                f"{mandate.worker_agent_id}. Amount: {mandate.amount_usdc} USDC. "
                f"Status: {mandate.status.value}. SLA: {mandate.sla.category}"
            ),
            entity_id=mandate.mandate_id,
            tags=["mandate", mandate.status.value, mandate.buyer_agent_id, mandate.worker_agent_id],
            metadata=mandate.model_dump(),
        )

    def get_hot_mandate(self, mandate_id: str) -> Optional[Mandate]:
        if self._use_sdk:
            assert self._client is not None
            data = self._client.get_state(f"mandate/{mandate_id}")
            if data is None:
                return None
            try:
                # SDK get_state() returns an envelope {"body": ..., "updated_at": ...}
                payload = data.get("body", data) if isinstance(data, dict) else data
                return Mandate.model_validate(payload)
            except Exception:
                return None
        assert self.store is not None
        records = self.store.search(query=f"MANDATE-{mandate_id}", tier=MemoryTier.HOT.value, limit=1)
        if records and "metadata" in records[0]:
            try:
                return Mandate.model_validate(records[0]["metadata"])
            except Exception:
                return None
        return None

    # ==================================================================
    # 2. WARM TIER (Agent Credit Dossiers & Entity Graph)
    # ==================================================================
    def save_agent_dossier(self, dossier: CreditDossier) -> None:
        if self._use_sdk:
            assert self._client is not None
            self._client.set_entity(
                "credit_dossier",
                dossier.agent_id,
                dossier.model_dump(),
                status=dossier.rating.value,
            )
            return
        assert self.store is not None
        content_summary = (
            f"Agent: {dossier.name} ({dossier.agent_id}). Score: {dossier.credit_score} Rating: {dossier.rating.value}. "
            f"Deals: {dossier.successful_deals}/{dossier.total_deals}. Defaults: {dossier.default_count}. "
            f"Dispute Losses: {dossier.dispute_loss_count}. Collateral Ratio: {dossier.required_collateral_ratio * 100}%. "
            f"Flags: {', '.join(dossier.risk_flags) if dossier.risk_flags else 'None'}."
        )
        self.store.insert_record(
            record_id=f"DOSSIER-{dossier.agent_id}",
            tier=MemoryTier.WARM.value,
            title=f"Credit Dossier: {dossier.name} ({dossier.rating.value})",
            content=content_summary,
            entity_id=dossier.agent_id,
            tags=["dossier", dossier.agent_id, dossier.rating.value] + dossier.risk_flags,
            metadata=dossier.model_dump(),
        )

    def get_agent_dossier(self, agent_id: str) -> Optional[CreditDossier]:
        if self._use_sdk:
            assert self._client is not None
            try:
                row = self._client.get_entity("credit_dossier", agent_id)
            except _SDKNotFound:
                return None
            body = row.get("body")
            if isinstance(body, str):
                try:
                    body = json.loads(body)
                except Exception:
                    return None
            try:
                return CreditDossier.model_validate(body)
            except Exception:
                return None
        assert self.store is not None
        records = self.store.search(query=f"DOSSIER-{agent_id}", tier=MemoryTier.WARM.value, limit=1)
        if records and "metadata" in records[0]:
            try:
                return CreditDossier.model_validate(records[0]["metadata"])
            except Exception:
                return None
        return None

    def list_agent_dossiers(self) -> List[CreditDossier]:
        if self._use_sdk:
            assert self._client is not None
            out: List[CreditDossier] = []
            for r in self._client.list_entities("credit_dossier", limit=100):
                body = r.get("body")
                if isinstance(body, str):
                    try:
                        body = json.loads(body)
                    except Exception:
                        continue
                try:
                    out.append(CreditDossier.model_validate(body))
                except Exception:
                    pass
            return out
        assert self.store is not None
        records = self.store.get_records_by_tier(tier=MemoryTier.WARM.value, limit=100)
        dossiers = []
        for r in records:
            if "metadata" in r and r["metadata"]:
                try:
                    dossiers.append(CreditDossier.model_validate(r["metadata"]))
                except Exception:
                    pass
        return dossiers

    # ==================================================================
    # 3. COLD TIER (Immutable Event & Transaction Journal)
    # ==================================================================
    def log_cold_journal_event(
        self,
        event_type: str,
        tx_hash: str,
        description: str,
        entity_id: Optional[str] = None,
        payload: Optional[Dict[str, Any]] = None,
    ) -> None:
        if self._use_sdk:
            assert self._client is not None
            self._client.write_event(
                acted=[description],
                extra={
                    "tx_hash": tx_hash,
                    "event_type": event_type,
                    "entity_id": entity_id,
                    "payload": payload or {},
                },
            )
            return
        assert self.store is not None
        record_id = f"EVENT-{tx_hash[:12]}"
        self.store.insert_record(
            record_id=record_id,
            tier=MemoryTier.COLD.value,
            title=f"Onchain Event: {event_type}",
            content=f"Hash: {tx_hash}. Type: {event_type}. Detail: {description}",
            entity_id=entity_id or tx_hash,
            tags=["cold_journal", "onchain", event_type],
            metadata={"tx_hash": tx_hash, "event_type": event_type, "payload": payload or {}},
        )

    # ==================================================================
    # 4. REFERENCE TIER (Statutes & Legal Code)
    # ==================================================================
    def search_statutes(self, query: str, limit: int = 5) -> List[Dict[str, Any]]:
        if self._use_sdk:
            assert self._client is not None
            t0 = time.perf_counter()
            hits = self._client.search(query, limit=limit, tiers=("reference",))
            elapsed = (time.perf_counter() - t0) * 1000.0
            return [_sdk_hit_to_legacy(h, elapsed) for h in hits]
        assert self.store is not None
        return self.store.search(query=query, tier=MemoryTier.REFERENCE.value, limit=limit)

    # ==================================================================
    # 5. ARCHIVE TIER (Adjudicated Case Precedents)
    # ==================================================================
    def archive_case_ruling(self, ruling: CaseRuling) -> None:
        if self._use_sdk:
            assert self._client is not None
            # Searchable precedent entity; status marks the ARCHIVE bucket.
            self._client.set_entity(
                "case_ruling",
                ruling.case_id,
                ruling.model_dump(),
                status="adjudicated",
            )
            return
        assert self.store is not None
        summary = (
            f"Case {ruling.case_id} for Mandate {ruling.mandate_id}. Ruling: {ruling.ruling_type.value}. "
            f"Slash: {ruling.slash_percentage}%. Plaintiff Award: {ruling.plaintiff_award_usdc} USDC. "
            f"Rationale: {ruling.legal_rationale}. Statutes Cited: {', '.join(ruling.cited_statutes)}."
        )
        self.store.insert_record(
            record_id=f"CASE-{ruling.case_id}",
            tier=MemoryTier.ARCHIVE.value,
            title=f"Adjudicated Case Precedent: {ruling.case_id}",
            content=summary,
            entity_id=ruling.case_id,
            tags=["archive", "precedent", ruling.ruling_type.value, ruling.mandate_id],
            metadata=ruling.model_dump(),
        )

    def search_precedents(self, query: str, limit: int = 5) -> List[Dict[str, Any]]:
        if self._use_sdk:
            assert self._client is not None
            t0 = time.perf_counter()
            hits = self._client.search(query, limit=limit * 2, tiers=("entity",))
            filtered = [h for h in hits if h.get("category") == "case_ruling"][:limit]
            if not filtered and not hits:
                # Safety net: FTS can AND-strict-miss rare token combos while
                # seeded precedents exist. Only fires when NOTHING matched, so
                # a query that matched non-precedent entities stays honest.
                rows = self._client.list_entities("case_ruling", limit=limit)
                filtered = [
                    {
                        "tier": "entity",
                        "key": r.get("name", ""),
                        "category": "case_ruling",
                        "body": r.get("body"),
                        "rank": 0.0,
                        "snippet": "",
                        "ts": r.get("updated_at", ""),
                    }
                    for r in rows
                ][:limit]
            elapsed = (time.perf_counter() - t0) * 1000.0
            return [_sdk_hit_to_legacy(h, elapsed) for h in filtered]
        assert self.store is not None
        return self.store.search(query=query, tier=MemoryTier.ARCHIVE.value, limit=limit)

    # ==================================================================
    # GENERAL UTILITIES
    # ==================================================================
    def search_all_tiers(self, query: str, limit: int = 20, tier: Optional[str] = None) -> List[Dict[str, Any]]:
        """Cross-tier search. Optional tier filter (HOT/WARM/COLD/REFERENCE/ARCHIVE).

        Kept backward compatible: existing callers pass (query, limit) only.
        """
        if self._use_sdk:
            assert self._client is not None
            t0 = time.perf_counter()
            norm = (tier or "").upper()
            sdk_tiers = _TIER_TO_SDK.get(norm) if tier else None
            fetch_n = limit * 2 if norm in ("WARM", "ARCHIVE") else limit
            hits = self._client.search(query, limit=fetch_n, tiers=sdk_tiers)
            if norm == "ARCHIVE":
                hits = [h for h in hits if h.get("category") == "case_ruling"]
            elif norm == "WARM":
                hits = [h for h in hits if h.get("category") == "credit_dossier"]
            hits = hits[:limit]
            elapsed = (time.perf_counter() - t0) * 1000.0
            return [_sdk_hit_to_legacy(h, elapsed) for h in hits]
        assert self.store is not None
        return self.store.search(query=query, tier=tier or None, limit=limit)

    def get_tier_counts(self) -> Dict[str, int]:
        if self._use_sdk:
            assert self._client is not None
            try:
                with self._client._storage.connection() as conn:
                    tenant = self._client._tenant_id
                    s = conn.execute(
                        "SELECT COUNT(*) AS n FROM state_documents WHERE tenant_id=?", (tenant,)
                    ).fetchone()["n"]
                    j = conn.execute(
                        "SELECT COUNT(*) AS n FROM journal_events WHERE tenant_id=?", (tenant,)
                    ).fetchone()["n"]
                    r = conn.execute(
                        "SELECT COUNT(*) AS n FROM reference_documents WHERE tenant_id=?", (tenant,)
                    ).fetchone()["n"]
                    w = conn.execute(
                        "SELECT COUNT(*) AS n FROM entities WHERE tenant_id=? AND category='credit_dossier'",
                        (tenant,),
                    ).fetchone()["n"]
                    a = conn.execute(
                        "SELECT COUNT(*) AS n FROM entities WHERE tenant_id=? AND category='case_ruling'",
                        (tenant,),
                    ).fetchone()["n"]
                    return {"HOT": int(s), "WARM": int(w), "COLD": int(j), "REFERENCE": int(r), "ARCHIVE": int(a)}
            except Exception:
                pass
            return {"HOT": 0, "WARM": 0, "COLD": 0, "REFERENCE": 0, "ARCHIVE": 0}
        assert self.store is not None
        return self.store.count_by_tier()

    def get_tier_records(self, tier: str, limit: int = 50) -> List[Dict[str, Any]]:
        if self._use_sdk:
            assert self._client is not None
            norm = (tier or "").upper()
            sql_by_tier = {
                "HOT": "SELECT document_key AS id, body, updated_at FROM state_documents WHERE tenant_id=? LIMIT ?",
                "WARM": "SELECT name AS id, body, updated_at FROM entities WHERE tenant_id=? AND category='credit_dossier' LIMIT ?",
                "COLD": "SELECT id, acted AS body, ts AS updated_at FROM journal_events WHERE tenant_id=? LIMIT ?",
                "REFERENCE": "SELECT doc_key AS id, body, updated_at FROM reference_documents WHERE tenant_id=? LIMIT ?",
                "ARCHIVE": "SELECT name AS id, body, updated_at FROM entities WHERE tenant_id=? AND category='case_ruling' LIMIT ?",
            }
            sql = sql_by_tier.get(norm)
            if sql is None:
                return []
            try:
                with self._client._storage.connection() as conn:
                    tenant = self._client._tenant_id
                    rows = conn.execute(sql, (tenant, limit)).fetchall()
                return [
                    {
                        "id": r["id"],
                        "tier": norm,
                        "title": str(r["id"]),
                        "content": str(r["body"])[:500],
                        "entity_id": str(r["id"]),
                        "tags": [],
                        "metadata": {},
                        "created_at": r["updated_at"] or "",
                    }
                    for r in rows
                ]
            except Exception:
                return []
        assert self.store is not None
        return self.store.get_records_by_tier(tier=tier, limit=limit)

    def reset_to_clean_state(self) -> None:
        """Reset and re-seed clean state."""
        if self._use_sdk:
            try:
                self._sdk_wipe()
            except Exception:
                pass
            self._seed_reference_and_initial_data()
            return
        assert self.store is not None
        self.store.clear_all()
        self._seed_reference_and_initial_data()

    def clear_all(self) -> None:
        """Raw wipe WITHOUT re-seeding (litmus memory-off scenario)."""
        if self._use_sdk:
            try:
                self._sdk_wipe()
            except Exception:
                pass
            return
        assert self.store is not None
        self.store.clear_all()

    def close(self) -> None:
        if self._use_sdk and self._client is not None:
            try:
                self._client._storage.close()
            except Exception:
                pass
        elif self.store is not None:
            try:
                self.store.close()
            except Exception:
                pass
