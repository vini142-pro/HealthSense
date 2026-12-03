"""Tests for RAG chunking, ChromaDB retrieval with citations, and weak-context fallback."""

from pathlib import Path

from app.models.schemas import ExtractedSymptoms
from app.scripts.ingest_rag import ingest_documents
from app.services.explainer import TriageExplainer
from app.services.rag_retriever import RagRetriever
from app.services.reasoning import TriageReasoningService


def test_rag_ingest_and_retrieve_trusted_citations(tmp_path: Path) -> None:
    chroma_dir = tmp_path / "chroma"
    ingested = ingest_documents(
        persist_dir=chroma_dir,
        use_sentence_transformers=False,
    )
    assert ingested >= 6

    retriever = RagRetriever(
        persist_dir=chroma_dir,
        use_sentence_transformers=False,
        min_similarity=0.15,
    )
    response = retriever.retrieve("sore throat cough runny nose common cold fever")
    assert response.evidence_strength in ("strong", "moderate")
    assert len(response.citations) >= 1
    assert response.citations[0].url.startswith("https://")
    assert response.uncertain_context_note is None


def test_weak_context_triggers_im_not_sure_fallback(tmp_path: Path) -> None:
    empty_sources = tmp_path / "empty_sources"
    empty_sources.mkdir()
    chroma_dir = tmp_path / "empty_chroma"

    retriever = RagRetriever(
        persist_dir=chroma_dir,
        sources_dir=empty_sources,
        use_sentence_transformers=False,
    )
    retrieval = retriever.retrieve("rare unexplained symptom xyz")
    assert retrieval.evidence_strength == "weak"
    assert retrieval.citations == []
    assert retrieval.uncertain_context_note is not None
    assert "not sure" in retrieval.uncertain_context_note.lower()

    reasoning = TriageReasoningService()
    extracted = ExtractedSymptoms(symptoms=["unusual symptom"], severity="mild")
    base = reasoning.evaluate(
        session_id="sess-weak-1",
        extracted=extracted,
        answers={"breathing": "No, breathing normally"},
        emergency_number="112",
    )
    enriched = TriageExplainer().enrich(
        result=base,
        extracted=extracted,
        answers={"breathing": "No, breathing normally"},
        retrieval=retrieval,
    )
    assert enriched.evidence_strength == "weak"
    assert enriched.confidence <= 0.45
    assert "not sure" in enriched.possible_explanations[0].name.lower()
