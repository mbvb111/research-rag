"""Answer generation.

``openai`` provider calls any OpenAI-compatible ``/chat/completions`` endpoint, which covers
OpenAI, Azure OpenAI (via a compatible gateway), Groq, Together, Ollama (``http://localhost:11434/v1``)
and LM Studio.

``none`` provider runs an extractive fallback: it picks the sentences from the retrieved chunks
that best overlap the question and returns them with citations. No API key needed, which makes
the app fully demo-able offline.
"""

import re

import httpx

from app.config import get_settings
from app.rag.embeddings import tokenize
from app.rag.vectorstore import Hit

SYSTEM_PROMPT = """You are a research assistant that answers questions about scientific papers.
Rules:
- Use ONLY the numbered context passages provided. If the answer is not in them, say you could not find it in the uploaded papers.
- Cite passages inline with their numbers in square brackets, e.g. [1] or [2][3].
- Be precise and concise. Prefer the papers' own terminology, metrics and numbers.
- When papers disagree, point out the disagreement and cite both."""


def build_context(hits: list[Hit]) -> str:
    return "\n\n".join(f'[{i}] ("{h.title}", p. {h.page})\n{h.text}' for i, h in enumerate(hits, start=1))


def generate_answer(question: str, hits: list[Hit], history: list[dict] | None = None) -> str:
    if not hits:
        return "I couldn't find anything relevant in the papers you have access to. Try rephrasing, or ask an admin to add papers to your profile."
    s = get_settings()
    if s.llm_provider == "openai":
        return _openai_answer(question, hits, history or [])
    return _extractive_answer(question, hits)


def _openai_answer(question: str, hits: list[Hit], history: list[dict]) -> str:
    s = get_settings()
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages += history[-6:]  # short memory of the conversation for follow-up questions
    messages.append({"role": "user", "content": f"Context passages:\n\n{build_context(hits)}\n\nQuestion: {question}"})
    headers = {"Authorization": f"Bearer {s.llm_api_key}"} if s.llm_api_key else {}
    r = httpx.post(
        s.llm_base_url.rstrip("/") + "/chat/completions",
        headers=headers,
        json={"model": s.llm_model, "messages": messages, "temperature": s.llm_temperature},
        timeout=120,
    )
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"].strip()


_SENT = re.compile(r"(?<=[.!?])\s+")


def _extractive_answer(question: str, hits: list[Hit], max_sentences: int = 4) -> str:
    q = set(tokenize(question))
    scored: list[tuple[float, int, str]] = []
    for i, h in enumerate(hits, start=1):
        for sent in _SENT.split(h.text.replace("\n", " ")):
            sent = sent.strip()
            if len(sent) < 40:
                continue
            toks = set(tokenize(sent))
            overlap = len(q & toks) / (len(q) or 1)
            scored.append((overlap + 0.15 * h.score, i, sent))
    scored.sort(key=lambda x: x[0], reverse=True)
    top = [f"- {sent} [{i}]" for _, i, sent in scored[:max_sentences]]
    if not top:
        top = [f"- {hits[0].text[:400]}... [1]"]
    return (
        "Most relevant passages from your papers (extractive mode — set LLM_PROVIDER=openai "
        "for generated answers):\n\n" + "\n".join(top)
    )
