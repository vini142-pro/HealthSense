"""Deterministic YAML-driven red-flag engine executed BEFORE any LLM call."""

import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from app.config import get_settings
from app.models.schemas import RedFlagMatch, RedFlagResult
from app.services.normalizer import normalize_symptom_text

NEGATION_PREFIXES = (
    "no ",
    "not ",
    "without ",
    "denies ",
    "deny ",
    "never ",
    "no sign of ",
    "nahi ",
)


class RedFlagEngine:
    """Evaluates raw/normalized symptom text and structured answers against YAML red flags."""

    def __init__(self, rules_path: str | Path | None = None) -> None:
        path = Path(rules_path or get_settings().red_flags_path)
        with path.open("r", encoding="utf-8") as handle:
            data: dict[str, Any] = yaml.safe_load(handle) or {}
        self.template: str = data.get(
            "emergency_message_template",
            "Potential medical emergency detected. Call {emergency_number} immediately.",
        ).strip()
        self.rules: list[dict[str, Any]] = data.get("rules", [])
        self._compiled_rules: list[tuple[dict[str, Any], list[re.Pattern[str]]]] = [
            (
                rule,
                [re.compile(pattern, flags=re.IGNORECASE) for pattern in rule.get("patterns", [])],
            )
            for rule in self.rules
        ]

    @staticmethod
    def _is_negated(text: str, match_start: int) -> bool:
        """Check whether a matched phrase sits inside a negated clause/list."""
        window = text[max(0, match_start - 90) : match_start].lower()
        # Split only on sentence boundaries so negated lists ("No blood, fainting, or rigid belly") stay negated
        clause = re.split(r"[.;!?]", window)[-1]
        return any(clause.startswith(prefix) or f" {prefix}" in clause for prefix in NEGATION_PREFIXES)

    def check(
        self,
        raw_text: str,
        emergency_number: str = "112 / 911",
        answers: dict[str, str] | None = None,
        age: int | None = None,
    ) -> RedFlagResult:
        """Run rule-based emergency checks on raw text, normalized text, and follow-up answers."""
        normalized = normalize_symptom_text(raw_text)
        candidates = [raw_text.lower(), normalized]

        matched_by_id: dict[str, RedFlagMatch] = {}

        for rule, patterns in self._compiled_rules:
            rule_id = rule["id"]
            if rule_id in matched_by_id:
                continue
            for text_variant in candidates:
                for pattern in patterns:
                    match = pattern.search(text_variant)
                    if match and not self._is_negated(text_variant, match.start()):
                        matched_by_id[rule_id] = RedFlagMatch(
                            rule_id=rule_id,
                            category=rule["category"],
                            description=rule["description"],
                            action=rule["action"],
                        )
                        break
                if rule_id in matched_by_id:
                    break

        # Structured follow-up answer checks (catch emergencies revealed in Q&A)
        if answers:
            breathing_ans = str(answers.get("breathing", "")).lower()
            if any(token in breathing_ans for token in ("severe", "cannot", "struggling", "yes - severe")):
                matched_by_id["RF_SEVERE_BREATHING"] = RedFlagMatch(
                    rule_id="RF_SEVERE_BREATHING",
                    category="respiratory",
                    description="Severe difficulty breathing reported during follow-up",
                    action="Seek immediate emergency medical care.",
                )

            red_flag_ans = str(answers.get("red_flag_screen", "")).lower()
            if red_flag_ans in ("yes", "true", "chest pain", "fainting", "confusion"):
                matched_by_id["RF_FOLLOWUP_ALERT"] = RedFlagMatch(
                    rule_id="RF_FOLLOWUP_ALERT",
                    category="urgent_screen",
                    description="Emergency warning sign reported during follow-up",
                    action="Call emergency services immediately.",
                )

            gi_flag_ans = str(answers.get("gi_red_flags", "")).lower()
            if "blood in vomit" in gi_flag_ans or "severe worsening pain" in gi_flag_ans:
                matched_by_id["RF_SEVERE_BLEEDING"] = RedFlagMatch(
                    rule_id="RF_SEVERE_BLEEDING",
                    category="trauma_hemorrhage",
                    description="Blood in vomit/stool or severe worsening abdominal pain reported",
                    action="Seek urgent emergency medical evaluation immediately.",
                )

            neuro_ans = str(answers.get("neuro_associated", "")).lower()
            if "stiff neck" in neuro_ans or "one-sided weakness" in neuro_ans:
                matched_by_id["RF_STROKE_SIGNS"] = RedFlagMatch(
                    rule_id="RF_STROKE_SIGNS",
                    category="stroke",
                    description="Neurological red-flag signs (vision change, stiff neck, or one-sided weakness)",
                    action="Call emergency services immediately.",
                )

            onset_ans = str(answers.get("headache_onset", "")).lower()
            if "thunderclap" in onset_ans:
                matched_by_id["RF_STROKE_SIGNS"] = RedFlagMatch(
                    rule_id="RF_STROKE_SIGNS",
                    category="stroke",
                    description="Sudden thunderclap headache onset reported",
                    action="Seek emergency evaluation immediately.",
                )

            rash_ans = str(answers.get("rash_spread", "")).lower()
            if "facial/lip swelling" in rash_ans:
                matched_by_id["RF_ANAPHYLAXIS"] = RedFlagMatch(
                    rule_id="RF_ANAPHYLAXIS",
                    category="allergic_emergency",
                    description="Rapidly spreading rash with facial/lip swelling",
                    action="Call emergency services immediately.",
                )

            palp_ans = str(answers.get("palpitation_context", "")).lower()
            if "chest discomfort, faintness, or shortness of breath" in palp_ans:
                matched_by_id["RF_CHEST_PAIN"] = RedFlagMatch(
                    rule_id="RF_CHEST_PAIN",
                    category="cardiac",
                    description="Palpitations with chest discomfort, faintness, or shortness of breath",
                    action="Call emergency services immediately.",
                )

            pelvic_ans = str(answers.get("pelvic_severity", "")).lower()
            if "severe sudden pain, dizziness, or very heavy bleeding" in pelvic_ans:
                matched_by_id["RF_SEVERE_BLEEDING"] = RedFlagMatch(
                    rule_id="RF_SEVERE_BLEEDING",
                    category="trauma_hemorrhage",
                    description="Severe sudden pelvic pain with dizziness or heavy bleeding",
                    action="Seek immediate emergency evaluation.",
                )

            temp_ans = str(answers.get("temperature", "")).lower()
            effective_age = age
            if effective_age is None and str(answers.get("age", "")).isdigit():
                effective_age = int(answers["age"])
            if effective_age is not None and effective_age <= 1:
                if any(marker in temp_ans for marker in ("high", "102", "103", "104", "39", "40", "fever")):
                    matched_by_id["RF_INFANT_HIGH_FEVER"] = RedFlagMatch(
                        rule_id="RF_INFANT_HIGH_FEVER",
                        category="pediatric_emergency",
                        description="Fever/high temperature reported in an infant",
                        action="Seek urgent emergency pediatric evaluation right away.",
                    )

        matches = list(matched_by_id.values())
        is_emergency = len(matches) > 0
        message = (
            self.template.format(emergency_number=emergency_number)
            if is_emergency
            else "No immediate emergency red flags matched."
        )
        return RedFlagResult(is_emergency=is_emergency, matched_rules=matches, message=message)


@lru_cache
def get_red_flag_engine() -> RedFlagEngine:
    """Return cached RedFlagEngine instance."""
    return RedFlagEngine()
