"""Language style detection (Hindi Devanagari / Hinglish / English) and localized protocol lookup."""

from __future__ import annotations

import re
from typing import Literal

from app.protocols.loader import get_protocol_bank

LanguageStyle = Literal["hi", "hinglish", "en"]

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")

_HINGLISH_MARKERS = (
    "mujhe",
    "merko",
    "mera",
    "meri",
    "kal se",
    "aaj",
    "subah",
    "raat",
    "din",
    "bukhaar",
    "bukhar",
    "khansi",
    "zukam",
    "pet dard",
    "sar dard",
    "chakkar",
    "seene",
    "chhati",
    "saans",
    "paseena",
    "kamzori",
    "dard",
    "ulti",
    "dast",
    "peshab",
    "jalan",
    "khujli",
    "haan",
    "nahi",
    "kardo",
    "batao",
    "dikhao",
    "chahiye",
    "dhundho",
    "parivar",
    "madad",
    "dobara",
    "boliye",
    "kya",
    "aur",
    "mein",
    "hai",
    "karoon",
    "baje",
    "le jana",
)


def detect_language_style(text: str) -> LanguageStyle:
    """Detect whether user input is Hindi (Devanagari), Hinglish, or English."""
    cleaned = text.strip()
    if not cleaned:
        return "en"
    if _DEVANAGARI_RE.search(cleaned):
        return "hi"
    lowered = f" {cleaned.lower()} "
    if any(re.search(rf"\b{re.escape(marker)}\b", lowered) for marker in _HINGLISH_MARKERS):
        return "hinglish"
    return "en"


def get_localized_question_text(question_id: str, fallback_text: str, lang: LanguageStyle) -> str:
    """Resolve native hi/hinglish/en question wording from the Complaint Protocol Bank."""
    bank = get_protocol_bank()
    for protocol in bank.values():
        for q in [*protocol.red_flag_questions, *protocol.required_questions, *protocol.conditional_questions]:
            if q.id == question_id:
                localized = getattr(q.text, lang, None) or q.text.en
                if localized:
                    return localized
    return fallback_text


def tts_locale_for_style(lang: LanguageStyle) -> str:
    """Map conversation language style to BCP-47 Web Speech voice locale."""
    if lang == "hi":
        return "hi-IN"
    if lang == "hinglish":
        return "en-IN"
    return "en-IN"
