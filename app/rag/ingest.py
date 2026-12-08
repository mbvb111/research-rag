"""PDF text extraction and chunking."""

import re
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader


@dataclass
class Chunk:
    text: str
    page: int  # 1-based page number
    index: int  # chunk position within the document


@dataclass
class ParsedPaper:
    pages: list[str]
    title_guess: str
    author_guess: str


def _clean(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"-\n(\w)", r"\1", text)  # re-join words hyphenated across lines
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def parse_pdf(path: Path) -> ParsedPaper:
    reader = PdfReader(str(path))
    pages = [_clean(p.extract_text() or "") for p in reader.pages]

    meta = reader.metadata or {}
    title = (getattr(meta, "title", None) or "").strip()
    author = (getattr(meta, "author", None) or "").strip()
    if not title:
        # Fall back to the first reasonably long line on page 1.
        for line in (pages[0] if pages else "").splitlines():
            line = line.strip()
            if 10 <= len(line) <= 200:
                title = line
                break
    return ParsedPaper(pages=pages, title_guess=title or path.stem, author_guess=author)


def parse_text(text: str) -> ParsedPaper:
    """Plain-text / markdown papers: treat form-feeds as page breaks."""
    pages = [_clean(p) for p in text.split("\f")]
    first = next((ln.strip() for ln in pages[0].splitlines() if ln.strip()), "Untitled") if pages else "Untitled"
    return ParsedPaper(pages=pages, title_guess=first[:200], author_guess="")


def chunk_pages(pages: list[str], chunk_size: int = 1000, overlap: int = 200) -> list[Chunk]:
    """Split each page into overlapping character windows, preferring sentence boundaries.

    Chunking per page keeps the page number accurate for citations.
    """
    if overlap >= chunk_size:
        raise ValueError("chunk_overlap must be smaller than chunk_size")

    chunks: list[Chunk] = []
    idx = 0
    for page_no, page in enumerate(pages, start=1):
        text = page.strip()
        start = 0
        while start < len(text):
            end = min(start + chunk_size, len(text))
            if end < len(text):
                # try to end on a sentence boundary, else whitespace
                window = text[start:end]
                cut = max(window.rfind(". "), window.rfind(".\n"), window.rfind("? "), window.rfind("! "))
                if cut > chunk_size * 0.5:
                    end = start + cut + 1
                else:
                    ws = window.rfind(" ")
                    if ws > chunk_size * 0.5:
                        end = start + ws
            piece = text[start:end].strip()
            if len(piece) >= 30:  # skip near-empty fragments (page numbers, headers)
                chunks.append(Chunk(text=piece, page=page_no, index=idx))
                idx += 1
            if end >= len(text):
                break
            start = max(end - overlap, start + 1)
    return chunks
