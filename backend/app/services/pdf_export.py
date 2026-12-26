"""Professional navy/white PDF Intelligence Dossier exporter powered by ReportLab."""

from __future__ import annotations

import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.schemas.research import IntelligenceDossier

NAVY = colors.HexColor("#0F2744")
SLATE = colors.HexColor("#334155")
MUTED = colors.HexColor("#64748B")
BORDER = colors.HexColor("#CBD5E1")
LIGHT_BG = colors.HexColor("#F1F5F9")


def _safe(text: str) -> str:
    return escape(str(text or "")).replace("\n", "<br/>")


def generate_dossier_pdf(dossier: IntelligenceDossier) -> bytes:
    """Render an IntelligenceDossier Pydantic model to PDF bytes."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=1.8 * cm,
        rightMargin=1.8 * cm,
        topMargin=1.8 * cm,
        bottomMargin=1.8 * cm,
        title=dossier.title,
        author="Enterprise Intelligence Agent (EIA)",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "EIATitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=19,
        leading=23,
        textColor=NAVY,
        spaceAfter=6,
    )
    subtitle_style = ParagraphStyle(
        "EIASubtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        textColor=MUTED,
        spaceAfter=12,
    )
    h2_style = ParagraphStyle(
        "EIAH2",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=12.5,
        leading=16,
        textColor=NAVY,
        spaceBefore=12,
        spaceAfter=5,
    )
    body_style = ParagraphStyle(
        "EIABody",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=14,
        textColor=SLATE,
        spaceAfter=6,
    )
    bullet_style = ParagraphStyle(
        "EIABullet",
        parent=body_style,
        leftIndent=12,
        bulletIndent=4,
        spaceAfter=3.5,
    )

    story = [
        Paragraph("ENTERPRISE INTELLIGENCE AGENT  |  INTELLIGENCE DOSSIER", subtitle_style),
        Paragraph(_safe(dossier.title), title_style),
        HRFlowable(width="100%", thickness=1.5, color=NAVY, spaceAfter=10),
    ]

    def add_section(heading: str, content: str) -> None:
        story.append(Paragraph(_safe(heading), h2_style))
        story.append(Paragraph(_safe(content or "Not available."), body_style))

    def add_bullets(heading: str, items: list[str], fallback: str = "None identified.") -> None:
        story.append(Paragraph(_safe(heading), h2_style))
        if not items:
            story.append(Paragraph(_safe(fallback), body_style))
            return
        for item in items:
            story.append(Paragraph(f"&bull;  {_safe(item)}", bullet_style))

    add_section("1. Executive Summary", dossier.executive_summary)
    add_section("2. Research Objective", dossier.research_objective)
    add_section("3. Investigation Methodology", dossier.investigation_methodology)
    add_bullets("4. Key Findings", dossier.key_findings)
    add_section("5. Detailed Analysis", dossier.detailed_analysis)

    # Comparative tables
    if dossier.comparative_tables:
        story.append(Paragraph("6. Comparative Analysis Tables", h2_style))
        for tbl in dossier.comparative_tables:
            story.append(Paragraph(f"<b>{_safe(tbl.title)}</b>", body_style))
            data = [[_safe(col) for col in tbl.columns]]
            for row in tbl.rows:
                data.append(
                    [_safe(row.entity)]
                    + [_safe(row.attributes.get(col, "—")) for col in tbl.columns[1:]]
                )
            col_count = max(1, len(tbl.columns))
            col_width = (doc.width) / col_count
            table = Table(
                data,
                colWidths=[col_width] * col_count,
                repeatRows=1,
            )
            table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, -1), 8),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
                        ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("TOPPADDING", (0, 0), (-1, -1), 5),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                        ("LEFTPADDING", (0, 0), (-1, -1), 5),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ]
                )
            )
            story.extend([table, Spacer(1, 8)])

    add_section("7. Pricing Analysis", dossier.pricing_analysis)
    add_section("8. Security & Compliance Analysis", dossier.security_compliance_analysis)
    add_bullets("9. Risks & Limitations", dossier.risks_and_limitations)
    add_bullets("10. Conflicting Information", dossier.conflicting_information, "No material conflicts detected.")
    add_bullets("11. Verified Conclusions", dossier.verified_conclusions)
    add_bullets("12. Unverified or Missing Information", dossier.unverified_or_missing, "No major gaps flagged.")

    # References
    ref_lines: list[str] = []
    for ref in dossier.references:
        if ref.source_type == "web" and ref.url:
            ref_lines.append(f"[{ref.source_id}] {ref.title} — {ref.url}")
        elif ref.source_type == "document":
            pg = f", p.{ref.page_number}" if ref.page_number else ""
            ref_lines.append(f"[{ref.source_id}] {ref.document_name} ({ref.chunk_id}{pg}) [Internal Document]")
        elif ref.source_type == "sql":
            ref_lines.append(f"[{ref.source_id}] {ref.title} — {ref.sql_query}")
        else:
            ref_lines.append(f"[{ref.source_id}] {ref.title} [Episodic Memory]")
    add_bullets("13. Source References", ref_lines, "No references cited.")

    # Execution Metadata
    meta_lines = [f"{k}: {v}" for k, v in dossier.execution_metadata.items()]
    add_bullets("14. Execution Metadata", meta_lines)

    doc.build(story)
    return buffer.getvalue()
