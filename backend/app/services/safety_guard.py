"""Safety Guard validating every output against diagnostic, drug, and dosage rules."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.models.schemas import PossibleExplanation, TriageResult

MEDICINE_TERMS = (
    "paracetamol",
    "acetaminophen",
    "ibuprofen",
    "aspirin",
    "naproxen",
    "diclofenac",
    "amoxicillin",
    "azithromycin",
    "ciprofloxacin",
    "doxycycline",
    "cetirizine",
    "loratadine",
    "fexofenadine",
    "omeprazole",
    "pantoprazole",
    "metformin",
    "insulin",
    "prednisone",
    "dexamethasone",
    "tylenol",
    "advil",
    "motrin",
    "crocin",
    "dolo",
    "combiflam",
    "benadryl",
    "antibiotic",
    "antibiotics",
    "antihistamine",
    "painkiller",
    "steroid",
)

DOSAGE_PATTERNS = (
    re.compile(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|tablets?|tabs?|capsules?|caps?|pills?|drops?)\b", re.I),
    re.compile(r"\b(?:take|consume|give)\s+\d+\s*(?:pill|tablet|capsule|spoon|dose)s?\b", re.I),
    re.compile(r"\b(?:every|once|twice|thrice)\s+\d*\s*(?:hours?|hrs?|daily|a day)\b", re.I),
)

DIAGNOSIS_PATTERNS = (
    re.compile(r"\byou (?:definitely |certainly )?have\b", re.I),
    re.compile(r"\byou are diagnosed with\b", re.I),
    re.compile(r"\bconfirmed diagnosis of\b", re.I),
    re.compile(r"\bthis is definitely\b", re.I),
    re.compile(r"\byou suffer from\b", re.I),
)

SAFE_FALLBACK_GUIDANCE = (
    "Avoid self-medicating without a clinician's advice; focus on rest, hydration, and monitoring symptoms."
)


@dataclass
class SafetyCheckReport:
    """Result of running SafetyGuard over generated text or TriageResult."""

    passed: bool
    violations: list[str] = field(default_factory=list)


class SafetyGuard:
    """Blocks medicine names, dosages, and definitive diagnostic language."""

    def __init__(self) -> None:
        self._medicine_pattern = re.compile(
            r"\b(?:" + "|".join(re.escape(term) for term in MEDICINE_TERMS) + r")\b",
            flags=re.IGNORECASE,
        )

    def inspect_text(self, text: str) -> SafetyCheckReport:
        """Inspect a text string for prohibited clinical content."""
        violations: list[str] = []
        if self._medicine_pattern.search(text):
            violations.append("medicine_name")
        if any(pattern.search(text) for pattern in DOSAGE_PATTERNS):
            violations.append("dosage_instruction")
        if any(pattern.search(text) for pattern in DIAGNOSIS_PATTERNS):
            violations.append("definitive_diagnosis")
        return SafetyCheckReport(passed=len(violations) == 0, violations=sorted(set(violations)))

    def sanitize_sentence(self, text: str, fallback: str = SAFE_FALLBACK_GUIDANCE) -> tuple[str, bool]:
        """Return safe text; replace or reframe if safety violations are detected."""
        report = self.inspect_text(text)
        if report.passed:
            return text, False

        if "medicine_name" in report.violations or "dosage_instruction" in report.violations:
            return fallback, True

        reframed = text
        for pattern in DIAGNOSIS_PATTERNS:
            reframed = pattern.sub("A possible explanation to discuss with a clinician is", reframed)
        return reframed, True

    def enforce(self, result: TriageResult) -> TriageResult:
        """Validate and sanitize all user-facing fields of a TriageResult."""
        triggered = result.safety_guard_triggered

        safe_explanations: list[PossibleExplanation] = []
        for item in result.possible_explanations:
            safe_name, mod1 = self.sanitize_sentence(
                item.name, fallback="Possible non-specific cause (discuss with clinician)"
            )
            safe_rat, mod2 = self.sanitize_sentence(
                item.rationale,
                fallback="Consult a qualified healthcare professional to evaluate these symptoms safely.",
            )
            triggered = triggered or mod1 or mod2
            safe_explanations.append(
                PossibleExplanation(
                    name=safe_name,
                    likelihood=item.likelihood,
                    rationale=safe_rat,
                    influencing_answers=list(item.influencing_answers),
                )
            )

        safe_next: list[str] = []
        for step in result.what_to_do_next:
            cleaned, mod = self.sanitize_sentence(step)
            triggered = triggered or mod
            if cleaned not in safe_next:
                safe_next.append(cleaned)

        safe_waiting: list[str] = []
        for tip in result.while_waiting_guidance:
            cleaned, mod = self.sanitize_sentence(tip)
            triggered = triggered or mod
            if cleaned not in safe_waiting:
                safe_waiting.append(cleaned)

        safe_urgent: list[str] = []
        for warning in result.seek_urgent_care_if:
            cleaned, mod = self.sanitize_sentence(
                warning,
                fallback="Seek urgent medical attention if symptoms worsen rapidly or red-flag signs appear.",
            )
            triggered = triggered or mod
            if cleaned not in safe_urgent:
                safe_urgent.append(cleaned)

        updated_summary = result.doctor_summary.model_copy(
            update={
                "possible_explanations": safe_explanations,
                "general_guidance": safe_next,
                "while_waiting_guidance": safe_waiting,
                "seek_urgent_care_if": safe_urgent,
            }
        )

        updated_why = result.why_this_result
        if updated_why is not None:
            updated_why = updated_why.model_copy(update={"safety_guard_applied": triggered})

        return result.model_copy(
            update={
                "possible_explanations": safe_explanations,
                "what_to_do_next": safe_next,
                "while_waiting_guidance": safe_waiting,
                "seek_urgent_care_if": safe_urgent,
                "doctor_summary": updated_summary,
                "why_this_result": updated_why,
                "safety_guard_triggered": triggered,
            }
        )
