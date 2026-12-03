"""RAG corpus chunking, embedding, and ChromaDB ingestion script."""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import chromadb
import yaml

from app.config import get_settings


@dataclass
class DocumentChunk:
    """Single chunk prepared for ChromaDB indexing."""

    chunk_id: str
    text: str
    metadata: dict[str, str]


class HashEmbeddingFunction:
    """Lightweight deterministic character/token n-gram embedding fallback for offline tests."""

    dim: int = 128

    def name(self) -> str:
        return "hash_ngram_v1"

    def __call__(self, input: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in input:
            vec = [0.0] * self.dim
            tokens = re.findall(r"[a-z0-9]+", text.lower())
            for token in tokens:
                digest = hashlib.sha256(token.encode("utf-8")).digest()
                idx = int.from_bytes(digest[:2], "big") % self.dim
                vec[idx] += 1.0
                if len(token) >= 4:
                    for i in range(len(token) - 2):
                        trigram = token[i : i + 3]
                        t_idx = int.from_bytes(
                            hashlib.sha256(trigram.encode("utf-8")).digest()[:2], "big"
                        ) % self.dim
                        vec[t_idx] += 0.5
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            vectors.append([v / norm for v in vec])
        return vectors

    def embed_query(self, input: list[str]) -> list[list[float]]:
        return self.__call__(input)


class SentenceTransformerEmbeddingAdapter:
    """ChromaDB-compatible embedding adapter backed by sentence-transformers."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        from sentence_transformers import SentenceTransformer

        self.model_name = model_name
        self._model = SentenceTransformer(model_name)

    def name(self) -> str:
        return f"sentence_transformer_{self.model_name}"

    def __call__(self, input: list[str]) -> list[list[float]]:
        embeddings = self._model.encode(input, normalize_embeddings=True)
        return [emb.tolist() for emb in embeddings]

    def embed_query(self, input: list[str]) -> list[list[float]]:
        return self.__call__(input)


def parse_markdown_with_frontmatter(path: Path) -> tuple[dict[str, str], str]:
    """Parse YAML frontmatter and body from a source markdown document."""
    content = path.read_text(encoding="utf-8")
    if content.startswith("---"):
        parts = content.split("---", 2)
        if len(parts) == 3:
            meta_raw = yaml.safe_load(parts[1]) or {}
            metadata = {str(k): str(v) for k, v in meta_raw.items()}
            return metadata, parts[2].strip()
    return {"title": path.stem, "source_org": "Unknown", "url": "", "topic": "general"}, content.strip()


def chunk_text(text: str, chunk_size: int = 450, overlap: int = 80) -> list[str]:
    """Split text into overlapping chunks along paragraph/word boundaries."""
    paragraphs = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[str] = []
    current = ""
    for para in paragraphs:
        if len(current) + len(para) + 1 <= chunk_size:
            current = f"{current} {para}".strip()
        else:
            if current:
                chunks.append(current)
            if len(para) <= chunk_size:
                tail = current[-overlap:] if overlap and current else ""
                current = f"{tail} {para}".strip() if tail else para
            else:
                start = 0
                while start < len(para):
                    end = min(len(para), start + chunk_size)
                    chunks.append(para[start:end].strip())
                    if end == len(para):
                        break
                    start = max(0, end - overlap)
                current = ""
    if current:
        chunks.append(current)
    return chunks


def load_source_chunks(sources_dir: str | Path) -> list[DocumentChunk]:
    """Load and chunk all markdown documents from `sources_dir`."""
    directory = Path(sources_dir)
    all_chunks: list[DocumentChunk] = []
    for path in sorted(directory.glob("*.md")):
        metadata, body = parse_markdown_with_frontmatter(path)
        for idx, piece in enumerate(chunk_text(body)):
            all_chunks.append(
                DocumentChunk(
                    chunk_id=f"{path.stem}_chunk_{idx}",
                    text=piece,
                    metadata={
                        "title": metadata.get("title", path.stem),
                        "source_org": metadata.get("source_org", "Trusted Source"),
                        "url": metadata.get("url", ""),
                        "topic": metadata.get("topic", "general"),
                    },
                )
            )
    return all_chunks


def build_embedding_function(use_sentence_transformers: bool = True, model_name: str = "all-MiniLM-L6-v2"):
    """Create sentence-transformers embedding function with graceful fallback."""
    if use_sentence_transformers:
        try:
            return SentenceTransformerEmbeddingAdapter(model_name=model_name)
        except Exception:
            return HashEmbeddingFunction()
    return HashEmbeddingFunction()


def ingest_documents(
    sources_dir: str | Path | None = None,
    persist_dir: str | Path | None = None,
    collection_name: str = "medical_guidance",
    use_sentence_transformers: bool = True,
) -> int:
    """Chunk, embed, and upsert trusted medical guidance into ChromaDB."""
    settings = get_settings()
    src_dir = Path(sources_dir or settings.data_sources_dir)
    db_dir = Path(persist_dir or settings.chroma_persist_dir)
    db_dir.mkdir(parents=True, exist_ok=True)

    chunks: Iterable[DocumentChunk] = load_source_chunks(src_dir)
    chunk_list = list(chunks)
    if not chunk_list:
        return 0

    embed_fn = build_embedding_function(
        use_sentence_transformers=use_sentence_transformers,
        model_name=settings.embedding_model,
    )

    client = chromadb.PersistentClient(path=str(db_dir))
    collection = client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
        embedding_function=embed_fn,
    )
    collection.upsert(
        ids=[c.chunk_id for c in chunk_list],
        documents=[c.text for c in chunk_list],
        metadatas=[c.metadata for c in chunk_list],
    )
    return len(chunk_list)


if __name__ == "__main__":
    count = ingest_documents(use_sentence_transformers=True)
    print(f"Ingested {count} chunks into ChromaDB.")
