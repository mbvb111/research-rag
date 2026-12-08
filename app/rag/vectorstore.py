"""ChromaDB-backed vector store with profile-level access filtering.

Every chunk is stored with ``profile_id`` and ``document_id`` metadata. Queries are always
filtered by the profiles the requesting user can access, so retrieval itself enforces
authorization (a user can never receive context from a paper outside their profiles).
"""

from dataclasses import dataclass
from functools import lru_cache

import chromadb

from app.config import get_settings
from app.rag.embeddings import get_embedder
from app.rag.ingest import Chunk


@dataclass
class Hit:
    text: str
    document_id: int
    profile_id: int
    title: str
    page: int
    score: float  # cosine similarity, higher is better


class VectorStore:
    def __init__(self, client: chromadb.ClientAPI):
        self.embedder = get_embedder()
        # One collection per embedding provider: vector dimensions differ between models.
        self.col = client.get_or_create_collection(
            name=f"paper_chunks_{self.embedder.name}", metadata={"hnsw:space": "cosine"}
        )

    def add_document(self, document_id: int, profile_id: int, title: str, chunks: list[Chunk]) -> int:
        if not chunks:
            return 0
        texts = [c.text for c in chunks]
        self.col.add(
            ids=[f"doc{document_id}_c{c.index}" for c in chunks],
            documents=texts,
            embeddings=self.embedder.embed(texts),
            metadatas=[
                {"document_id": document_id, "profile_id": profile_id, "title": title[:300], "page": c.page}
                for c in chunks
            ],
        )
        return len(chunks)

    def delete_document(self, document_id: int) -> None:
        self.col.delete(where={"document_id": document_id})

    def move_document(self, document_id: int, new_profile_id: int) -> None:
        res = self.col.get(where={"document_id": document_id}, include=["metadatas"])
        if res["ids"]:
            metas = [{**m, "profile_id": new_profile_id} for m in res["metadatas"]]
            self.col.update(ids=res["ids"], metadatas=metas)

    def search(
        self, query: str, profile_ids: list[int], document_ids: list[int] | None = None, k: int = 5
    ) -> list[Hit]:
        if not profile_ids:
            return []
        clauses: list[dict] = [{"profile_id": {"$in": profile_ids}}]
        if document_ids:
            clauses.append({"document_id": {"$in": document_ids}})
        where = clauses[0] if len(clauses) == 1 else {"$and": clauses}

        res = self.col.query(
            query_embeddings=self.embedder.embed([query]),
            n_results=k,
            where=where,
            include=["documents", "metadatas", "distances"],
        )
        hits: list[Hit] = []
        for text, meta, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0], strict=True):
            hits.append(
                Hit(
                    text=text,
                    document_id=int(meta["document_id"]),
                    profile_id=int(meta["profile_id"]),
                    title=meta.get("title", ""),
                    page=int(meta.get("page", 0)),
                    score=round(1.0 - float(dist), 4),
                )
            )
        return hits


@lru_cache
def get_vectorstore() -> VectorStore:
    client = chromadb.PersistentClient(path=str(get_settings().chroma_dir))
    return VectorStore(client)
