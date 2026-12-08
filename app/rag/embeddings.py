"""Pluggable embedding providers.

* ``default`` – Chroma's built-in all-MiniLM-L6-v2 (ONNX, runs locally on CPU, no API key).
                The model (~80 MB) is downloaded once on first use.
* ``openai``  – Any OpenAI-compatible ``/embeddings`` endpoint (OpenAI, Ollama, LM Studio...).
* ``hash``    – Dependency-free lexical feature-hashing embedder. Used by the test suite and
                useful fully offline. Lower quality than a neural model.
"""

import hashlib
import math
import re
from functools import lru_cache
from typing import Protocol

import httpx

from app.config import get_settings


class Embedder(Protocol):
    name: str

    def embed(self, texts: list[str]) -> list[list[float]]: ...


_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = set(
    "a an and are as at be by for from has have in is it its of on or that the this to was were will with we our "
    "their they which what how why who when where does do did can".split()
)


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in _STOP and len(t) > 1]


class HashEmbedder:
    name = "hash"

    def __init__(self, dim: int = 512):
        self.dim = dim

    def _vec(self, text: str) -> list[float]:
        v = [0.0] * self.dim
        toks = tokenize(text)
        feats = toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:], strict=False)]  # unigrams + bigrams
        for f in feats:
            h = int(hashlib.md5(f.encode()).hexdigest(), 16)
            v[h % self.dim] += 1.0 if (h >> 8) & 1 else -1.0
        norm = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / norm for x in v]

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]


class ChromaDefaultEmbedder:
    name = "default"

    def __init__(self):
        from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

        self._fn = DefaultEmbeddingFunction()

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [list(map(float, v)) for v in self._fn(texts)]


class OpenAIEmbedder:
    name = "openai"

    def __init__(self, base_url: str, api_key: str, model: str):
        self.url = base_url.rstrip("/") + "/embeddings"
        self.headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self.model = model

    def embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), 64):  # batch to stay under request limits
            r = httpx.post(
                self.url, headers=self.headers, json={"model": self.model, "input": texts[i : i + 64]}, timeout=60
            )
            r.raise_for_status()
            data = sorted(r.json()["data"], key=lambda d: d["index"])
            out.extend(d["embedding"] for d in data)
        return out


@lru_cache
def get_embedder() -> Embedder:
    s = get_settings()
    if s.embedding_provider == "hash":
        return HashEmbedder()
    if s.embedding_provider == "openai":
        return OpenAIEmbedder(s.llm_base_url, s.llm_api_key, s.embedding_model)
    return ChromaDefaultEmbedder()
