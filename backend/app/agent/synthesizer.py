"""Intelligence Dossier Synthesizer generating structured 15-section reports + Markdown."""

from __future__ import annotations

import logging
import re
from typing import Any

from app.guardrails.injection import isolate_untrusted_content
from app.llm.base import LLMClient
from app.llm.prompts import SYNTHESIZER_SYSTEM_PROMPT
from app.schemas.research import (
    ClaimVerification,
    ComparativeRow,
    ComparativeTable,
    IntelligenceDossier,
    ResearchPlan,
    SourceReference,
)

logger = logging.getLogger(__name__)


class DossierSynthesizer:
    """Produces executive-grade intelligence dossiers grounded strictly in verified sources."""

    def __init__(self, llm: LLMClient) -> None:
        self.llm = llm

    async def synthesize(
        self,
        goal: str,
        plan: ResearchPlan,
        sources: list[SourceReference],
        claims: list[ClaimVerification],
        conflicts: list[str],
        missing_gaps: list[str],
        execution_metadata: dict[str, Any],
    ) -> IntelligenceDossier:
        valid_ids = {s.source_id for s in sources}
        sources_text = "\n\n".join(
            f"[{s.source_id}] ({s.source_type}) {s.title}"
            + (f" | URL: {s.url}" if s.url else "")
            + (f" | Doc: {s.document_name} ({s.chunk_id})" if s.document_name else "")
            + (f" | SQL: {s.sql_query}" if s.sql_query else "")
            + f"\n{s.snippet[:600]}"
            for s in sources[:30]
        ) or "No sources retrieved."

        claims_text = "\n".join(
            f"- [{c.verification_status.upper()} | conf={c.confidence:.2f} | {', '.join(c.source_ids) or 'no source'}] {c.statement}"
            for c in claims
        ) or "No verified claims extracted."

        user_prompt = f"""
Original Research Goal:
{isolate_untrusted_content(goal, "goal", 1500)}

Investigation Plan Title: {plan.title}
Tasks Executed: {", ".join(f"{t.task_id}:{t.title}({t.status.value})" for t in plan.tasks)}

Retrieved Sources (cite strictly as [Source N]):
{isolate_untrusted_content(sources_text, "sources", 16000)}

Verified Claim Audit:
{isolate_untrusted_content(claims_text, "claims", 5000)}

Flagged Conflicts:
{conflicts or ["None identified"]}

Missing Gaps:
{missing_gaps or ["None identified"]}

Produce the complete JSON Intelligence Dossier.
""".strip()

        raw = await self.llm.generate_json(
            system_prompt=SYNTHESIZER_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            temperature=0.2,
            max_tokens=3600,
        )

        tables = _parse_comparative_tables(raw.get("comparative_tables") or [])
        all_conflicts = _dedup_strings(
            [str(x) for x in (raw.get("conflicting_information") or [])] + conflicts
        )
        all_missing = _dedup_strings(
            [str(x) for x in (raw.get("unverified_or_missing") or [])] + missing_gaps
        )

        dossier = IntelligenceDossier(
            title=str(raw.get("title") or plan.title)[:240],
            executive_summary=_scrub_invalid_citations(
                str(raw.get("executive_summary") or ""), valid_ids
            ),
            research_objective=str(raw.get("research_objective") or goal),
            investigation_methodology=str(
                raw.get("investigation_methodology") or plan.methodology_notes
            ),
            key_findings=[
                _scrub_invalid_citations(str(f), valid_ids)
                for f in (raw.get("key_findings") or [])
                if str(f).strip()
            ],
            detailed_analysis=_scrub_invalid_citations(
                str(raw.get("detailed_analysis") or ""), valid_ids
            ),
            comparative_tables=tables,
            pricing_analysis=_scrub_invalid_citations(
                str(raw.get("pricing_analysis") or "No verified pricing details were retrieved."),
                valid_ids,
            ),
            security_compliance_analysis=_scrub_invalid_citations(
                str(
                    raw.get("security_compliance_analysis")
                    or "No verified security or compliance details were retrieved."
                ),
                valid_ids,
            ),
            risks_and_limitations=[
                str(r) for r in (raw.get("risks_and_limitations") or []) if str(r).strip()
            ],
            conflicting_information=all_conflicts,
            verified_conclusions=[
                _scrub_invalid_citations(str(c), valid_ids)
                for c in (raw.get("verified_conclusions") or [])
                if str(c).strip()
            ],
            unverified_or_missing=all_missing,
            references=sources,
            claims=claims,
            execution_metadata=execution_metadata,
        )
        dossier.markdown = render_dossier_markdown(dossier)
        return dossier


def _parse_comparative_tables(raw_tables: list[Any]) -> list[ComparativeTable]:
    tables: list[ComparativeTable] = []
    for tbl in raw_tables[:4]:
        if not isinstance(tbl, dict):
            continue
        columns = [str(c) for c in (tbl.get("columns") or []) if str(c).strip()]
        rows: list[ComparativeRow] = []
        for r in (tbl.get("rows") or []):
            if not isinstance(r, dict):
                continue
            attrs = r.get("attributes") or {}
            if not isinstance(attrs, dict):
                continue
            rows.append(
                ComparativeRow(
                    entity=str(r.get("entity") or "Item"),
                    attributes={str(k): str(v) for k, v in attrs.items()},
                )
            )
        if columns and rows:
            tables.append(
                ComparativeTable(
                    title=str(tbl.get("title") or "Comparative Matrix"),
                    columns=columns,
                    rows=rows,
                )
            )
    return tables


def _scrub_invalid_citations(text: str, valid_ids: set[str]) -> str:
    """Remove any hallucinated [Source N] tags that do not match actual retrieved sources."""
    def _replace(match: re.Match[str]) -> str:
        tag = f"Source {match.group(1)}"
        return match.group(0) if tag in valid_ids else ""

    cleaned = re.sub(r"\[Source\s+(\d+)\]", _replace, text)
    return re.sub(r"[ \t]{2,}", " ", cleaned).strip()


def _dedup_strings(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        s = item.strip()
        if not s:
            continue
        key = s.lower()
        if key not in seen:
            seen.add(key)
            out.append(s)
    return out


def render_dossier_markdown(d: IntelligenceDossier) -> str:
    """Render the full 15-section Intelligence Dossier as clean Markdown."""
    lines = [
        f"# {d.title}",
        "",
        "## 1. Executive Summary",
        d.executive_summary or "No summary generated.",
        "",
        "## 2. Research Objective",
        d.research_objective,
        "",
        "## 3. Investigation Methodology",
        d.investigation_methodology,
        "",
        "## 4. Key Findings",
    ]
    lines.extend([f"- {f}" for f in d.key_findings] or ["- No key findings recorded."])
    lines.extend(["", "## 5. Detailed Analysis", d.detailed_analysis or "N/A", ""])

    lines.append("## 6. Comparative Tables")
    if d.comparative_tables:
        for tbl in d.comparative_tables:
            lines.append(f"### {tbl.title}")
            header = "| " + " | ".join(tbl.columns) + " |"
            sep = "| " + " | ".join("---" for _ in tbl.columns) + " |"
            lines.extend([header, sep])
            for row in tbl.rows:
                vals = [row.entity] + [row.attributes.get(col, "—") for col in tbl.columns[1:]]
                lines.append("| " + " | ".join(vals) + " |")
            lines.append("")
    else:
        lines.extend(["No structured comparative table produced.", ""])

    lines.extend(["## 7. Pricing Analysis", d.pricing_analysis, ""])
    lines.extend(["## 8. Security and Compliance Analysis", d.security_compliance_analysis, ""])
    lines.append("## 9. Risks and Limitations")
    lines.extend([f"- {r}" for r in d.risks_and_limitations] or ["- None documented."])
    lines.extend(["", "## 10. Conflicting Information"])
    lines.extend([f"- {c}" for c in d.conflicting_information] or ["- No material conflicts detected."])
    lines.extend(["", "## 11. Verified Conclusions"])
    lines.extend([f"- {c}" for c in d.verified_conclusions] or ["- None verified."])
    lines.extend(["", "## 12. Unverified or Missing Information"])
    lines.extend([f"- {u}" for u in d.unverified_or_missing] or ["- No significant gaps flagged."])
    lines.extend(["", "## 13. Source References"])
    for ref in d.references:
        if ref.source_type == "web" and ref.url:
            date_str = f" ({ref.published_date})" if ref.published_date else ""
            lines.append(f"- **[{ref.source_id}]** [{ref.title}]({ref.url}){date_str} — *Web*")
        elif ref.source_type == "document":
            pg = f", p.{ref.page_number}" if ref.page_number else ""
            lines.append(
                f"- **[{ref.source_id}]** {ref.document_name} (`{ref.chunk_id}`{pg}) — *Internal Document*"
            )
        elif ref.source_type == "sql":
            lines.append(f"- **[{ref.source_id}]** {ref.title}: `{ref.sql_query}` — *Internal SQLite*")
        else:
            stale = " [STALE]" if ref.is_stale else ""
            lines.append(f"- **[{ref.source_id}]** {ref.title}{stale} — *Episodic Memory*")

    lines.extend(["", "## 14. Execution Metadata"])
    for k, v in d.execution_metadata.items():
        lines.append(f"- **{k}**: {v}")
    return "\n".join(lines)
