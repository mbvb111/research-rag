"""High-level RAG operations used by the API routers."""

from pathlib import Path

from app.config import get_settings
from app.rag.ingest import chunk_pages, parse_pdf, parse_text
from app.rag.llm import generate_answer
from app.rag.vectorstore import Hit, get_vectorstore


def ingest_file(path: Path, document_id: int, profile_id: int, title: str) -> tuple[int, int]:
    """Parse, chunk, embed and index a paper. Returns (num_pages, num_chunks)."""
    s = get_settings()
    parsed = parse_pdf(path) if path.suffix.lower() == ".pdf" else parse_text(path.read_text("utf-8", "ignore"))
    chunks = chunk_pages(parsed.pages, s.chunk_size, s.chunk_overlap)
    n = get_vectorstore().add_document(document_id, profile_id, title, chunks)
    return len(parsed.pages), n


def guess_metadata(path: Path) -> tuple[str, str]:
    parsed = parse_pdf(path) if path.suffix.lower() == ".pdf" else parse_text(path.read_text("utf-8", "ignore"))
    return parsed.title_guess, parsed.author_guess


def answer_question(
    question: str,
    profile_ids: list[int],
    document_ids: list[int] | None = None,
    history: list[dict] | None = None,
    top_k: int | None = None,
) -> tuple[str, list[Hit]]:
    k = top_k or get_settings().top_k
    hits = get_vectorstore().search(question, profile_ids, document_ids, k)
    return generate_answer(question, hits, history), hits
