"""Recursive character text chunker preserving document, chunk, and page provenance."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.rag.extractors import ExtractedSection


@dataclass
class TextChunk:
    chunk_id: str
    document_id: str
    document_name: str
    text: str
    page_number: int | None = None
    chunk_index: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)


_DEFAULT_SEPARATORS = ("\n\n", "\n", ". ", "; ", " ", "")


def recursive_split_text(
    text: str,
    chunk_size: int = 900,
    chunk_overlap: int = 150,
    separators: tuple[str, ...] = _DEFAULT_SEPARATORS,
) -> list[str]:
    """Split text recursively using semantic boundary separators with overlap."""
    text = text.strip()
    if not text:
        return []
    if len(text) <= chunk_size:
        return [text]

    chunk_overlap = min(chunk_overlap, max(0, chunk_size // 2))

    # Pick the coarsest separator that actually occurs in the text
    sep = ""
    remaining_seps: tuple[str, ...] = ()
    for i, candidate in enumerate(separators):
        if candidate == "" or candidate in text:
            sep = candidate
            remaining_seps = separators[i + 1 :]
            break

    if sep == "":
        # Hard character window fallback
        chunks: list[str] = []
        step = max(1, chunk_size - chunk_overlap)
        for start in range(0, len(text), step):
            piece = text[start : start + chunk_size].strip()
            if piece:
                chunks.append(piece)
            if start + chunk_size >= len(text):
                break
        return chunks

    raw_parts = text.split(sep)
    merged: list[str] = []
    current = ""

    for part in raw_parts:
        candidate_piece = part.strip()
        if not candidate_piece:
            continue
        if len(candidate_piece) > chunk_size and remaining_seps:
            if current:
                merged.append(current.strip())
                current = ""
            sub_chunks = recursive_split_text(
                candidate_piece, chunk_size=chunk_size, chunk_overlap=chunk_overlap, separators=remaining_seps
            )
            merged.extend(sub_chunks)
            continue

        joiner = sep if current else ""
        if len(current) + len(joiner) + len(candidate_piece) <= chunk_size:
            current = f"{current}{joiner}{candidate_piece}"
        else:
            if current:
                merged.append(current.strip())
            # Seed next chunk with overlap tail from previous chunk
            if chunk_overlap > 0 and current:
                tail = current[-chunk_overlap:].lstrip()
                if tail and len(tail) + len(sep) + len(candidate_piece) <= chunk_size:
                    current = f"{tail}{sep}{candidate_piece}"
                else:
                    current = candidate_piece
            else:
                current = candidate_piece

    if current.strip():
        merged.append(current.strip())

    return merged


def chunk_sections(
    sections: list[ExtractedSection],
    document_id: str,
    document_name: str,
    file_type: str,
    chunk_size: int = 900,
    chunk_overlap: int = 150,
    base_metadata: dict[str, Any] | None = None,
) -> list[TextChunk]:
    """Convert extracted document sections into metadata-rich TextChunks."""
    chunks: list[TextChunk] = []
    chunk_index = 0
    for section in sections:
        pieces = recursive_split_text(
            section.text, chunk_size=chunk_size, chunk_overlap=chunk_overlap
        )
        for piece in pieces:
            chunk_id = f"{document_id}_c{chunk_index:04d}"
            meta: dict[str, Any] = {
                **(base_metadata or {}),
                "document_id": document_id,
                "document_name": document_name,
                "file_type": file_type,
                "chunk_id": chunk_id,
                "chunk_index": chunk_index,
            }
            if section.page_number is not None:
                meta["page_number"] = section.page_number
            if section.section_title:
                meta["section_title"] = section.section_title

            chunks.append(
                TextChunk(
                    chunk_id=chunk_id,
                    document_id=document_id,
                    document_name=document_name,
                    text=piece,
                    page_number=section.page_number,
                    chunk_index=chunk_index,
                    metadata=meta,
                )
            )
            chunk_index += 1
    return chunks
