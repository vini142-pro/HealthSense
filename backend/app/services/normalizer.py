"""Hinglish and Hindi (Romanized + Devanagari) symptom text normalizer."""

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


@dataclass
class NormalizationResult:
    """Normalized symptom text and explicit term mappings applied."""

    normalized_text: str
    applied_mappings: list[dict[str, str]]


@lru_cache
def load_hinglish_lexicon(lexicon_path: str | None = None) -> dict[str, str]:
    """Load Hinglish/Hindi -> standard English symptom mappings."""
    default_path = Path(__file__).resolve().parents[3] / "data" / "hinglish_lexicon.json"
    path = Path(lexicon_path) if lexicon_path else default_path
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as handle:
        raw = json.load(handle)
    return {str(k).strip().lower(): str(v).strip().lower() for k, v in raw.items()}


def normalize_with_mappings(text: str, lexicon_path: str | None = None) -> NormalizationResult:
    """Normalize Hinglish/Hindi phrases and return both normalized text and applied mappings."""
    cleaned = re.sub(r"\s+", " ", text.strip())
    lowered = cleaned.lower()
    lexicon = load_hinglish_lexicon(lexicon_path)
    applied: list[dict[str, str]] = []

    for term, standard in sorted(lexicon.items(), key=lambda item: len(item[0]), reverse=True):
        # Use boundary-safe matching for ASCII terms and direct substring matching for Devanagari
        is_ascii = term.isascii()
        pattern = (
            re.compile(rf"(?<!\w){re.escape(term)}(?!\w)", flags=re.IGNORECASE)
            if is_ascii
            else re.compile(re.escape(term))
        )
        if pattern.search(lowered):
            lowered = pattern.sub(standard, lowered)
            applied.append({"original": term, "standardized": standard})

    return NormalizationResult(
        normalized_text=re.sub(r"\s+", " ", lowered).strip(),
        applied_mappings=applied,
    )


def normalize_symptom_text(text: str) -> str:
    """Normalize Hinglish/Hindi colloquial expressions while preserving original meaning."""
    return normalize_with_mappings(text).normalized_text
