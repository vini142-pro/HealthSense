"""ChromaDB RAG retriever returning trusted citations and evidence strength."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import chromadb

from app.config import get_settings
from app.models.schemas import CitationChunk, EvidenceStrength
from app.scripts.ingest_rag import (
    HashEmbeddingFunction,
    build_embedding_function,
    ingest_documents,
)


@dataclass
class RetrievalResponse:
    """Retrieved medical guidance citations and overall evidence strength."""

    citations: list[CitationChunk]
    evidence_strength: EvidenceStrength
    uncertain_context_note: str | None


class RagRetriever:
    """Queries ChromaDB for trusted medical guidance chunks."""

    def __init__(
        self,
        persist_dir: str | Path | None = None,
        sources_dir: str | Path | None = None,
        collection_name: str = "medical_guidance",
        use_sentence_transformers: bool = False,
        min_similarity: float | None = None,
    ) -> None:
        settings = get_settings()
        self.persist_dir = Path(persist_dir or settings.chroma_persist_dir)
        self.sources_dir = Path(sources_dir or settings.data_sources_dir)
        self.collection_name = collection_name
        self.min_similarity = (
            settings.rag_min_similarity if min_similarity is None else min_similarity
        )
        self.embed_fn = build_embedding_function(
            use_sentence_transformers=use_sentence_transformers,
            model_name=settings.embedding_model,
        )
        self._client = chromadb.PersistentClient(path=str(self.persist_dir))
        self._collection = self._get_or_bootstrap_collection(use_sentence_transformers)

    def _get_or_bootstrap_collection(self, use_sentence_transformers: bool):
        try:
            collection = self._client.get_collection(
                name=self.collection_name,
                embedding_function=self.embed_fn,
            )
            if collection.count() > 0:
                return collection
        except Exception:
            pass

        if self.sources_dir.exists() and any(self.sources_dir.glob("*.md")):
            ingest_documents(
                sources_dir=self.sources_dir,
                persist_dir=self.persist_dir,
                collection_name=self.collection_name,
                use_sentence_transformers=use_sentence_transformers,
            )
            return self._client.get_or_create_collection(
                name=self.collection_name,
                metadata={"hnsw:space": "cosine"},
                embedding_function=self.embed_fn,
            )

        return self._client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
            embedding_function=HashEmbeddingFunction(),
        )

    def retrieve(self, query: str, top_k: int | None = None) -> RetrievalResponse:
        """Retrieve top-k trusted chunks and detect weak/insufficient evidence."""
        settings = get_settings()
        k = top_k or settings.rag_top_k
        count = self._collection.count()
        if count == 0 or not query.strip():
            return RetrievalResponse(
                citations=[],
                evidence_strength="weak",
                uncertain_context_note=(
                    "I'm not sure — I could not find enough trusted reference context for these "
                    "exact symptoms. Please consult a qualified clinician for reliable guidance."
                ),
            )

        results = self._collection.query(
            query_texts=[query],
            n_results=min(k, count),
            include=["documents", "metadatas", "distances"],
        )

        docs = (results.get("documents") or [[]])[0]
        metas = (results.get("metadatas") or [[]])[0]
        dists = (results.get("distances") or [[]])[0]

        citations: list[CitationChunk] = []
        for doc, meta, dist in zip(docs, metas, dists):
            # Cosine distance in Chroma is 1 - cosine_similarity
            similarity = max(0.0, min(1.0, round(1.0 - float(dist), 3)))
            if similarity < self.min_similarity:
                continue
            citations.append(
                CitationChunk(
                    source_org=str(meta.get("source_org", "Trusted Source")),
                    title=str(meta.get("title", "Medical Guidance")),
                    url=str(meta.get("url", "")),
                    snippet=str(doc)[:320],
                    score=similarity,
                )
            )

        if not citations:
            return RetrievalResponse(
                citations=[],
                evidence_strength="weak",
                uncertain_context_note=(
                    "I'm not sure — the retrieved reference material was too weak to give specific "
                    "symptom context. Please discuss these symptoms directly with a doctor."
                ),
            )

        top_score = max(c.score for c in citations)
        strength: EvidenceStrength = "strong" if top_score >= 0.5 else "moderate"
        return RetrievalResponse(
            citations=citations,
            evidence_strength=strength,
            uncertain_context_note=None,
        )
