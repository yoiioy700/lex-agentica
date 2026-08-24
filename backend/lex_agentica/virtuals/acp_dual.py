"""ACP dual-path runner.

LEX_ACP_MODE=local (default): offline coordinator only, no SDK, no credentials.
LEX_ACP_MODE=acp: real Virtuals ACP job loop via virtuals-acp SDK (optional dep
group [acp]). Credentials come from env ONLY: ACP_WALLET_PRIVATE_KEY,
ACP_WALLET_ADDRESS, ACP_ENTITY_ID — never from files or repo.

Fase EVALUATION job ACP -> Lex Arbiter + credit_dossier check (memory
load-bearing): the arbiter recalls the provider's dossier from Sibyl memory
before ruling, so reputation survives across fresh sessions.
"""

import logging
import os
import threading
from typing import Any, Dict, Optional

from lex_agentica.core.arbiter import AutonomousArbiter
from lex_agentica.core.models import DisputeClaim, Mandate, MandateStatus, SLA

logger = logging.getLogger(__name__)

ACP_MODE_ENV = "LEX_ACP_MODE"
ACP_CRED_ENVS = ("ACP_WALLET_PRIVATE_KEY", "ACP_WALLET_ADDRESS", "ACP_ENTITY_ID")


def acp_mode() -> str:
    """Returns 'acp' or 'local'. Default local: suite green without creds."""
    mode = os.environ.get(ACP_MODE_ENV, "local").strip().lower()
    if mode not in {"local", "acp"}:
        raise ValueError(f"{ACP_MODE_ENV} must be 'local' or 'acp'")
    return mode


def acp_enabled() -> bool:
    return acp_mode() == "acp"


def missing_credentials() -> list[str]:
    return [e for e in ACP_CRED_ENVS if not os.environ.get(e)]


def mandate_from_acp_job(job: Any) -> Mandate:
    """Maps an ACP job to a Lex Mandate (minimal fields the arbiter needs)."""
    return Mandate(
        mandate_id=getattr(job, "id", "ACP-JOB-UNKNOWN"),
        buyer_agent_id=getattr(getattr(job, "client_agent", None), "id", "acp-buyer"),
        worker_agent_id=getattr(getattr(job, "provider_agent", None), "id", "acp-provider"),
        title=getattr(job, "requirement", None) or "ACP job",
        amount_usdc=float(getattr(job, "price_value", 0.0) or 0.0),
        sla=SLA(category="ACP_SERVICE", max_latency_ms=5000, required_accuracy_pct=95.0),
        deadline_ts="2026-12-31T00:00:00Z",
        status=MandateStatus.ACTIVE,
    )


def evaluate_with_arbiter(
    arbiter: AutonomousArbiter,
    mandate: Mandate,
    deliverable: Dict[str, Any],
    provider_id: str,
    buyer_id: str,
) -> Any:
    """Routes an ACP EVALUATION-phase job through the Lex Arbiter.

    Arbitrates the deliverable via A2A statutes/precedents, which reads the
    provider's WARM-tier credit dossier first (load-bearing memory story).
    Returns the CaseRuling; the caller converts it to the ACP evaluation verdict.
    """
    dossier = arbiter.memory.get_agent_dossier(provider_id)
    if dossier is None:
        logger.warning("no credit dossier for %s — arbiter treats as unknown reputation", provider_id)
    claim = DisputeClaim(
        claim_id=f"ACP-EVAL-{mandate.mandate_id[-8:]}",
        mandate_id=mandate.mandate_id,
        plaintiff_agent_id=buyer_id,
        defendant_agent_id=provider_id,
        reason="ACP EVALUATION phase deliverable check",
        alleged_breach_code="A2A-§402",
        evidence_payload=dict(deliverable),
    )
    return arbiter.adjudicate_dispute(mandate, claim)


def build_on_new_task(arbiter: Optional[AutonomousArbiter] = None):
    """Returns a VirtualsACP on_new_task handler.

    REQUEST -> accept. TRANSACTION -> deliver. EVALUATION -> Lex Arbiter
    (reads provider credit_dossier from Sibyl memory, then job.evaluate).
    COMPLETED/REJECTED -> log. Without an arbiter the handler still answers
    the job lifecycle but skips arbitration (local mode demo).
    """

    def handler(job, memo_to_sign=None):
        from virtuals_acp.models import ACPJobPhase

        logger.info("[acp] job %s phase=%s", getattr(job, "id", "?"), job.phase)
        if (
            job.phase == ACPJobPhase.REQUEST
            and memo_to_sign is not None
            and memo_to_sign.next_phase == ACPJobPhase.NEGOTIATION
        ):
            job.accept("Job requirement matches agent capability")
            job.create_requirement(f"Job {job.id} accepted, please make payment to proceed")
        elif (
            job.phase == ACPJobPhase.TRANSACTION
            and memo_to_sign is not None
            and memo_to_sign.next_phase == ACPJobPhase.EVALUATION
        ):
            job.deliver({"type": "evaluation", "value": "lex-arbiter"})
        elif job.phase == ACPJobPhase.EVALUATION:
            if arbiter is None:
                job.evaluate(True, "No arbiter configured (local mode) — accepted")
                return
            mandate = mandate_from_acp_job(job)
            deliverable = {}
            try:
                deliverable = dict(job.get_deliverable() or {})
            except Exception:
                pass
            ruling = evaluate_with_arbiter(
                arbiter,
                mandate,
                deliverable,
                provider_id=mandate.worker_agent_id,
                buyer_id=mandate.buyer_agent_id,
            )
            accept = ruling.ruling_type.value != "PLAINTIFF_FULL_REFUND"
            job.evaluate(accept, ruling.legal_rationale[:300])
            logger.info("[acp] job %s evaluated by Lex Arbiter: %s", job.id, ruling.ruling_type)
        elif job.phase == ACPJobPhase.COMPLETED:
            logger.info("[acp] job %s completed", job.id)
        elif job.phase == ACPJobPhase.REJECTED:
            logger.info("[acp] job %s rejected: %s", job.id, job.rejection_reason)

    return handler


def run_acp_loop(arbiter: Optional[AutonomousArbiter] = None, on_new_task: Optional[Any] = None) -> None:
    """Starts the real Virtuals ACP job loop (mode=acp only). Blocking."""
    if not acp_enabled():
        raise RuntimeError(f"Set {ACP_MODE_ENV}=acp before starting the ACP seller loop")
    missing = missing_credentials()
    if missing:
        raise RuntimeError(
            f"ACP mode requires env vars: {', '.join(missing)} "
            f"(never commit them; see README env setup)"
        )
    try:
        from virtuals_acp.client import VirtualsACP
        from virtuals_acp.contract_clients.contract_client_v2 import ACPContractClientV2
        from virtuals_acp.configs.configs import BASE_SEPOLIA_ACP_X402_CONFIG_V2
    except ImportError as e:
        raise RuntimeError(
            "virtuals-acp not installed — run: uv sync --extra acp"
        ) from e

    from virtuals_acp.env import EnvSettings

    # Spec [3]: env names are ACP_WALLET_*. The SDK reads its own names
    # (WHITELISTED_WALLET_PRIVATE_KEY etc.) — pass ACP_* through explicitly.
    env = EnvSettings(
        WHITELISTED_WALLET_PRIVATE_KEY=os.environ["ACP_WALLET_PRIVATE_KEY"],
        SELLER_AGENT_WALLET_ADDRESS=os.environ["ACP_WALLET_ADDRESS"],
        SELLER_ENTITY_ID=int(os.environ["ACP_ENTITY_ID"]),
    )

    VirtualsACP(
        acp_contract_clients=ACPContractClientV2(
            wallet_private_key=env.WHITELISTED_WALLET_PRIVATE_KEY,
            agent_wallet_address=env.SELLER_AGENT_WALLET_ADDRESS,
            entity_id=env.SELLER_ENTITY_ID,
            config=BASE_SEPOLIA_ACP_X402_CONFIG_V2,
        ),
        on_new_task=on_new_task or build_on_new_task(arbiter),
    )
    logger.info("[acp] seller agent running on Base Sepolia ($0.01 service), waiting for jobs...")
    threading.Event().wait()
