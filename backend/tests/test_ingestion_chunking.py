"""Unit tests for PDF, Markdown, and HTML extraction and recursive chunking."""

from __future__ import annotations

from pathlib import Path

from reportlab.pdfgen import canvas

from app.rag.chunker import chunk_sections, recursive_split_text
from app.rag.extractors import ExtractedSection, clean_text, extract_document


def test_clean_text_normalizes_whitespace_and_controls():
    raw = "Hello\x00   world\r\n\r\n\r\n\r\nSecond\t\tline"
    cleaned = clean_text(raw)
    assert "\x00" not in cleaned
    assert "Hello world" in cleaned
    assert "\n\n\n" not in cleaned


def test_markdown_extraction_preserves_title_and_sections(tmp_path: Path):
    md = tmp_path / "sample.md"
    md.write_text("# Fintech Memo\n<!-- secret comment -->\nIntro text.\n\n## Pricing\nTier A costs 10 EUR.", encoding="utf-8")
    sections, meta = extract_document(md, "markdown")
    assert meta["title"] == "Fintech Memo"
    assert meta["page_count"] == 1
    assert any("Tier A costs 10 EUR" in s.text for s in sections)
    assert all("secret comment" not in s.text for s in sections)


def test_html_extraction_strips_scripts_and_styles(tmp_path: Path):
    html = tmp_path / "policy.html"
    html.write_text(
        "<html><head><title>DORA Guide</title><style>body{color:red}</style>"
        "<script>alert('xss')</script></head><body><main><p>ICT risk rules apply.</p></main></body></html>",
        encoding="utf-8",
    )
    sections, meta = extract_document(html, "html")
    assert meta["title"] == "DORA Guide"
    joined = " ".join(s.text for s in sections)
    assert "ICT risk rules apply" in joined
    assert "alert(" not in joined
    assert "color:red" not in joined


def test_pdf_extraction_tracks_page_numbers(tmp_path: Path):
    pdf_path = tmp_path / "report.pdf"
    c = canvas.Canvas(str(pdf_path))
    c.drawString(100, 750, "Page One Enterprise Security Overview")
    c.showPage()
    c.drawString(100, 750, "Page Two PSD2 Regulatory Requirements")
    c.save()

    sections, meta = extract_document(pdf_path, "pdf")
    assert meta["page_count"] == 2
    assert len(sections) == 2
    assert sections[0].page_number == 1
    assert sections[1].page_number == 2
    assert "PSD2" in sections[1].text


def test_recursive_chunker_bounds_and_provenance():
    long_text = "\n\n".join(
        f"Paragraph {i}: Enterprise API security requires ISO 27001, SOC 2 Type II, and GDPR controls."
        for i in range(18)
    )
    pieces = recursive_split_text(long_text, chunk_size=300, chunk_overlap=50)
    assert len(pieces) > 2
    assert all(len(p) <= 300 for p in pieces)

    chunks = chunk_sections(
        sections=[ExtractedSection(text=long_text, page_number=3, section_title="Security")],
        document_id="doc_abc",
        document_name="security.pdf",
        file_type="pdf",
        chunk_size=300,
        chunk_overlap=50,
    )
    assert all(c.document_id == "doc_abc" for c in chunks)
    assert all(c.document_name == "security.pdf" for c in chunks)
    assert all(c.page_number == 3 for c in chunks)
    assert len({c.chunk_id for c in chunks}) == len(chunks)
