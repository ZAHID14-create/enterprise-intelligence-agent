"""Fact Verification & Citation Auditor preventing fabricated sources and flagging conflicts."""

from __future__ import annotations

import logging
from typing import Any

from app.guardrails.injection import isolate_untrusted_content
from app.llm.base import LLMClient
from app.llm.prompts import VERIFIER_SYSTEM_PROMPT
from app.schemas.research import ClaimVerification, SourceReference

logger = logging.getLogger(__name__)


class FactVerifier:
    """Audits factual claims against retrieved sources with strict source-ID enforcement."""

    def __init__(self, llm: LLMClient) -> None:
        self.llm = llm

    async def verify_sources(
        self,
        goal: str,
        sources: list[SourceReference],
    ) -> tuple[list[ClaimVerification], list[str], list[str]]:
        """Extract and verify factual claims strictly grounded in retrieved sources.

        Returns (claims, conflicts, missing_gaps).
        """
        if not sources:
            return (
                [],
                [],
                ["No sources were retrieved from web, internal documents, or SQL database."],
            )

        # Only current, non-episodic sources are eligible to verify factual claims.
        # Historical memories may provide context but cannot independently support claims.
        valid_ids = {
    s.source_id
    for s in sources
    if s.source_type != "episodic_memory" and not s.is_stale
}
        sources_block = _format_sources_for_audit(sources)

        user_prompt = f"""
Research Objective:
{isolate_untrusted_content(goal, "goal", 1500)}

Retrieved Evidence Catalog (ONLY these Source IDs exist):
{isolate_untrusted_content(sources_block, "retrieved_evidence", 16000)}

Extract 6 to 12 material factual claims directly relevant to the research objective, verify each strictly against the catalog above, identify any conflicts across sources, and list key missing gaps.
""".strip()

        raw = await self.llm.generate_json(
            system_prompt=VERIFIER_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            temperature=0.1,
            max_tokens=2200,
        )

        claims = _sanitize_claims(raw.get("claims") or [], valid_ids)
        conflicts = [
            str(c)[:500] for c in (raw.get("conflicts") or []) if isinstance(c, str) and c.strip()
        ]
        gaps = [
            str(g)[:500] for g in (raw.get("missing_gaps") or []) if isinstance(g, str) and g.strip()
        ]
        return claims, conflicts, gaps


def _format_sources_for_audit(sources: list[SourceReference]) -> str:
    blocks: list[str] = []
    for src in sources[:30]:
        locator = ""
        if src.source_type == "web" and src.url:
            locator = f"URL: {src.url}"
        elif src.source_type == "document":
            locator = f"Doc: {src.document_name} | Chunk: {src.chunk_id}"
            if src.page_number:
                locator += f" | Page: {src.page_number}"
        elif src.source_type == "sql":
            locator = f"SQL: {src.sql_query}"
        elif src.source_type == "episodic_memory":
            locator = "Episodic Memory (historical" + (", STALE)" if src.is_stale else ")")
        blocks.append(
            f"[{src.source_id}] ({src.source_type}) {src.title}\n"
            f"{locator}\n"
            f"Excerpt: {src.snippet[:650]}"
        )
    return "\n\n".join(blocks)


def _sanitize_claims(
    raw_claims: list[Any], valid_ids: set[str]
) -> list[ClaimVerification]:
    """Ensure NO fabricated source IDs survive verification."""
    allowed_statuses = {"verified", "partially_supported", "unsupported", "conflicting"}
    verified: list[ClaimVerification] = []

    for idx, item in enumerate(raw_claims[:18], start=1):
        if not isinstance(item, dict):
            continue
        statement = str(item.get("statement", "")).strip()
        if not statement:
            continue

        # Strip any hallucinated citation IDs not in the retrieved evidence set
        claimed_ids = [
            str(sid).strip()
            for sid in (item.get("source_ids") or [])
            if isinstance(sid, str) and str(sid).strip() in valid_ids
        ]
        # Deduplicate while preserving order
        dedup_ids = list(dict.fromkeys(claimed_ids))

        status = str(item.get("verification_status", "partially_supported")).lower()
        if status not in allowed_statuses:
            status = "partially_supported"

        raw_conf = item.get("confidence", 0.5)
        try:
            confidence = max(0.0, min(1.0, float(raw_conf)))
        except (TypeError, ValueError):
            confidence = 0.5

        notes = str(item.get("notes", "")).strip()[:400]

        # Enforce integrity rule: a claim without valid retrieved sources CANNOT be "verified"
        if not dedup_ids and status in {"verified", "partially_supported"}:
            status = "unsupported"
            confidence = min(confidence, 0.25)
            notes = (notes + " [Downgraded: no valid retrieved source ID matched.]").strip()

        verified.append(
            ClaimVerification(
                claim_id=str(item.get("claim_id") or f"C{idx}")[:16],
                statement=statement[:600],
                verification_status=status,  # type: ignore[arg-type]
                confidence=round(confidence, 2),
                source_ids=dedup_ids,
                notes=notes,
            )
        )

    return verified
