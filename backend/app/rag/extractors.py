"""Document text extraction and cleanup for PDF, Markdown, and HTML files."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from bs4 import BeautifulSoup
from pypdf import PdfReader


@dataclass
class ExtractedSection:
    text: str
    page_number: int | None = None
    section_title: str | None = None


def clean_text(raw: str) -> str:
    """Normalize whitespace, strip control characters, and remove noisy formatting."""
    if not raw:
        return ""
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    # Remove null bytes and non-printable control chars (keep tab/newline)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    # Collapse excessive horizontal whitespace
    text = re.sub(r"[ \t]{2,}", " ", text)
    # Collapse 3+ newlines into paragraph break
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_pdf(file_path: Path) -> tuple[list[ExtractedSection], dict]:
    """Extract per-page text from a PDF file."""
    reader = PdfReader(str(file_path))
    sections: list[ExtractedSection] = []
    for idx, page in enumerate(reader.pages, start=1):
        try:
            content = page.extract_text() or ""
        except Exception:
            content = ""
        cleaned = clean_text(content)
        if cleaned:
            sections.append(ExtractedSection(text=cleaned, page_number=idx))

    meta: dict = {"page_count": len(reader.pages)}
    if reader.metadata:
        if reader.metadata.title:
            meta["title"] = str(reader.metadata.title).strip()
        if reader.metadata.author:
            meta["author"] = str(reader.metadata.author).strip()
    return sections, meta


def extract_markdown(file_path: Path) -> tuple[list[ExtractedSection], dict]:
    """Extract text from Markdown, stripping HTML comments and excessive markup."""
    raw = file_path.read_text(encoding="utf-8", errors="replace")
    raw = re.sub(r"<!--.*?-->", "", raw, flags=re.DOTALL)
    # Extract title from first H1 heading if present
    title_match = re.search(r"^#\s+(.+)$", raw, flags=re.MULTILINE)
    meta: dict = {"page_count": 1}
    if title_match:
        meta["title"] = title_match.group(1).strip()

    # Split gently by top-level headings to preserve section titles
    parts = re.split(r"(?=^#{1,2}\s+)", raw, flags=re.MULTILINE)
    sections: list[ExtractedSection] = []
    for part in parts:
        cleaned = clean_text(part)
        if not cleaned:
            continue
        heading_match = re.match(r"^#{1,2}\s+(.+)$", cleaned, flags=re.MULTILINE)
        sections.append(
            ExtractedSection(
                text=cleaned,
                page_number=1,
                section_title=heading_match.group(1).strip() if heading_match else None,
            )
        )
    if not sections:
        cleaned = clean_text(raw)
        if cleaned:
            sections.append(ExtractedSection(text=cleaned, page_number=1))
    return sections, meta


def extract_html(file_path: Path) -> tuple[list[ExtractedSection], dict]:
    """Extract clean readable text from HTML, dropping scripts, styles, nav, and footers."""
    raw = file_path.read_text(encoding="utf-8", errors="replace")
    soup = BeautifulSoup(raw, "lxml" if _has_lxml() else "html.parser")

    for tag in soup(["script", "style", "noscript", "svg", "iframe"]):
        tag.decompose()

    meta: dict = {"page_count": 1}
    if soup.title and soup.title.string:
        meta["title"] = soup.title.string.strip()

    main = soup.find("main") or soup.find("article") or soup.body or soup
    text = main.get_text(separator="\n")
    cleaned = clean_text(text)
    sections = [ExtractedSection(text=cleaned, page_number=1, section_title=meta.get("title"))] if cleaned else []
    return sections, meta


def _has_lxml() -> bool:
    try:
        import lxml  # noqa: F401
        return True
    except ImportError:
        return False


def extract_document(file_path: Path, file_type: str) -> tuple[list[ExtractedSection], dict]:
    """Dispatch document extraction by normalized file type."""
    normalized = file_type.lower()
    if normalized == "pdf":
        return extract_pdf(file_path)
    if normalized in {"markdown", "md"}:
        return extract_markdown(file_path)
    if normalized in {"html", "htm"}:
        return extract_html(file_path)
    raise ValueError(f"Unsupported file type for extraction: {file_type}")
