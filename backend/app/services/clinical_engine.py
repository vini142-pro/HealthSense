"""Clinical symptom & differential knowledge engine driven by data/clinical_knowledge.json."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any


@lru_cache
def load_clinical_knowledge() -> dict[str, Any]:
    """Load structured symptom patterns, domain follow-ups, and differential condition profiles."""
    kb_path = Path(__file__).resolve().parents[3] / "data" / "clinical_knowledge.json"
    with kb_path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


CONDITION_KEYWORDS = (
    "diabetes",
    "asthma",
    "hypertension",
    "high blood pressure",
    "heart disease",
    "kidney disease",
    "thyroid",
    "copd",
    "pregnant",
    "pregnancy",
)


class ClinicalKnowledgeEngine:
    """Multi-domain symptom extractor, adaptive follow-up selector, and differential scorer."""

    def __init__(self) -> None:
        self.kb = load_clinical_knowledge()
        self.patterns: list[tuple[re.Pattern[str], dict[str, Any]]] = [
            (re.compile(item["pattern"], flags=re.IGNORECASE), item)
            for item in self.kb.get("symptom_patterns", [])
        ]

    def extract(self, user_prompt: str) -> dict[str, Any]:
        """Extract all matching symptoms, domains, duration, severity, body_part, age, conditions."""
        lowered = user_prompt.lower()
        symptoms: list[str] = []
        body_part: str | None = None

        for compiled, item in self.patterns:
            if compiled.search(lowered):
                label = item["symptom"]
                if label not in symptoms:
                    symptoms.append(label)
                if body_part is None and item.get("body_part"):
                    body_part = item["body_part"]

        if not symptoms:
            cleaned_phrase = re.sub(
                r"\b(i have|i am having|feeling|since|for|from|last|past|days?|hours?|weeks?|months?|mild|moderate|severe|very|really|a bit|little|my|the|and|with)\b",
                " ",
                lowered,
            )
            cleaned_phrase = re.sub(r"[^a-z0-9\s/-]", " ", cleaned_phrase)
            cleaned_phrase = re.sub(r"\s+", " ", cleaned_phrase).strip()
            symptoms = [cleaned_phrase[:60]] if len(cleaned_phrase) >= 3 else ["unspecified symptom"]

        duration_match = re.search(
            r"\b(\d+\s*(?:hour|hours|hr|hrs|day|days|week|weeks|month|months))\b",
            lowered,
        )
        duration = duration_match.group(1) if duration_match else None

        severity = "unknown"
        if any(w in lowered for w in ("severe", "unbearable", "intense", "extreme", "very bad", "bahut zyada")):
            severity = "severe"
        elif any(w in lowered for w in ("moderate", "worsening", "bad", "high fever", "persistent")):
            severity = "moderate"
        elif any(w in lowered for w in ("mild", "slight", "little", "minor", "halka", "thoda")):
            severity = "mild"

        age_match = re.search(
            r"\b(?:age|aged|i am|i'm)\s*(\d{1,3})\b|\b(\d{1,3})\s*(?:years old|yo|yrs)\b",
            lowered,
        )
        age = None
        if age_match:
            age_str = age_match.group(1) or age_match.group(2)
            parsed_age = int(age_str)
            if 0 <= parsed_age <= 120:
                age = parsed_age

        conditions = [cond for cond in CONDITION_KEYWORDS if cond in lowered]
        return {
            "symptoms": symptoms,
            "duration": duration,
            "severity": severity,
            "body_part": body_part,
            "age": age,
            "existing_conditions": conditions,
        }

    def infer_domains(self, symptom_and_body_text: str) -> list[str]:
        """Infer active clinical domains ONLY from positive symptom/body_part text."""
        lowered = symptom_and_body_text.lower()
        domains: list[str] = []
        for compiled, item in self.patterns:
            if compiled.search(lowered):
                domain = item.get("domain", "general")
                if domain not in domains:
                    domains.append(domain)

        cue_map = {
            "fever": ("fever", "chills"),
            "throat": ("sore throat", "hoarse"),
            "respiratory": ("cough", "nasal", "sinus", "shortness of breath", "phlegm", "wheez"),
            "gi_acidity": ("acidity", "heartburn", "bloating", "indigestion"),
            "gi": ("stomach", "abdominal", "nausea", "vomit", "diarrhea", "constipation", "jaundice"),
            "neuro": ("headache", "migraine"),
            "vertigo": ("dizziness", "vertigo"),
            "neuro_nerve": ("tingling", "numbness"),
            "msk": ("knee", "ankle", "sprain", "back", "shoulder", "wrist", "joint", "neck", "swelling", "aches"),
            "urinary": ("urination", "flank", "pelvis", "urine"),
            "skin": ("rash", "hives", "itching", "blister", "fungal"),
            "dental": ("tooth", "gum", "mouth ulcer"),
            "ent": ("ear", "nosebleed", "tinnitus"),
            "eye": ("eye", "vision", "stye"),
            "reproductive": ("menstrual", "period", "pelvic"),
            "cardio_anxiety": ("palpitation", "anxiety", "panic"),
            "metabolic": ("fatigue", "weakness", "excessive thirst"),
        }
        for domain, cues in cue_map.items():
            if any(c in lowered for c in cues) and domain not in domains:
                domains.append(domain)

        if not domains:
            domains.append("general")
        return domains

    def select_followups(self, payload: dict[str, Any]) -> list[dict[str, Any]]:
        """Select 3-5 discriminating questions spanning all active symptom domains."""
        symptoms_text = " ".join(payload.get("symptoms", []))
        body_part = str(payload.get("body_part") or "")
        raw_text = str(payload.get("raw_text") or "")
        combined = f"{symptoms_text} {body_part} {raw_text}"

        domains = self.infer_domains(combined)
        answered = set(payload.get("answered_ids", []))
        questions_by_domain = self.kb.get("questions_by_domain", {})

        selected: list[dict[str, Any]] = []
        seen_ids: set[str] = set(answered)

        def add_question(q_raw: dict[str, Any]) -> None:
            qid = q_raw["id"]
            if qid in seen_ids or len(selected) >= 5:
                return
            seen_ids.add(qid)
            selected.append(
                {
                    "id": qid,
                    "field": q_raw.get("field", qid),
                    "question": q_raw["question"],
                    "input_type": "choice",
                    "options": q_raw["options"],
                    "required": True,
                }
            )

        max_per_domain = max((len(questions_by_domain.get(d, [])) for d in domains), default=0)
        for idx in range(max_per_domain):
            for domain in domains:
                q_list = questions_by_domain.get(domain, [])
                if idx < len(q_list):
                    add_question(q_list[idx])
                if len(selected) >= 4:
                    break
            if len(selected) >= 4:
                break

        if payload.get("duration") is None:
            add_question(
                {
                    "id": "duration",
                    "field": "duration",
                    "question": "How long have these symptoms been going on?",
                    "options": ["Less than 24 hours", "1 to 3 days", "4 to 7 days", "More than 1 week"],
                }
            )

        if payload.get("age") is None:
            add_question(
                {
                    "id": "age_group",
                    "field": "age",
                    "question": "What is the patient's age group?",
                    "options": [
                        "Infant / Under 2 years",
                        "Child (2-12 years)",
                        "Teen / Adult (13-64 years)",
                        "Older adult (65+ years)",
                    ],
                }
            )

        if not payload.get("existing_conditions"):
            add_question(
                {
                    "id": "existing_conditions",
                    "field": "existing_conditions",
                    "question": "Do you have any existing medical conditions?",
                    "options": [
                        "None",
                        "Asthma / lung condition",
                        "Diabetes",
                        "High blood pressure / heart condition",
                        "Weakened immune system",
                    ],
                }
            )

        if len(selected) < 3:
            for q_raw in questions_by_domain.get("fever", [])[:1]:
                add_question(q_raw)
            for q_raw in questions_by_domain.get("respiratory", [])[:1]:
                add_question(q_raw)

        return selected[:5]

    def score_conditions(
        self,
        symptoms: list[str],
        answers: dict[str, str],
        body_part: str | None = None,
    ) -> dict[str, Any]:
        """Rank differential possible explanations and exact condition-matched while-waiting tips."""
        symptom_blob = f"{' '.join(symptoms)} {body_part or ''}".lower()
        answer_blob = " ".join(str(v) for v in answers.values()).lower()
        has_high_fever = any(
            marker in answer_blob for marker in ("moderate-high fever", "very high fever", "101", "102", "103")
        ) or "high fever" in symptom_blob
        has_any_fever = (
            "fever" in symptom_blob
            or "mild fever" in answer_blob
            or has_high_fever
        )

        scored: list[tuple[float, dict[str, Any]]] = []
        for cond in self.kb.get("conditions", []):
            triggers: list[str] = cond.get("triggers", [])
            boosts: list[str] = cond.get("answer_boosts", [])

            trigger_hits = sum(1 for t in triggers if t in symptom_blob)
            boost_hits = sum(1 for b in boosts if b in answer_blob and f"no {b}" not in answer_blob)
            if trigger_hits == 0 and boost_hits == 0:
                continue

            name_lower = cond["name"].lower()
            if "appendicitis" in name_lower and "lower right abdomen" not in answer_blob:
                continue
            if "gallstones" in name_lower and "upper right abdomen" not in answer_blob:
                continue
            if "kidney stone" in name_lower and not any(
                k in symptom_blob for k in ("flank", "painful urination")
            ) and "flank-to-groin" not in answer_blob and "fever, chills, or back/side pain" not in answer_blob:
                continue
            if "typhoid" in name_lower and not has_any_fever:
                continue
            if "malaria" in name_lower and not has_high_fever and "cyclic chills" not in answer_blob:
                continue
            if "dengue" in name_lower and not has_high_fever and "dengue" not in answer_blob and trigger_hits < 3:
                continue
            if "tonsillitis" in name_lower and not has_any_fever and "swollen tonsils" not in answer_blob:
                continue
            if "influenza" in name_lower and not has_any_fever:
                continue
            if "pneumonia" in name_lower and not (has_any_fever and ("cough" in symptom_blob or "thick phlegm" in answer_blob)):
                continue
            if "bronchitis" in name_lower and "cough with phlegm" not in symptom_blob and "shortness of breath" not in symptom_blob and "thick phlegm" not in answer_blob:
                continue
            if "migraine" in name_lower and "migraine" not in symptom_blob and "throbbing on one side" not in answer_blob:
                continue
            if "anemia" in name_lower and "more than 1 week" not in answer_blob and "excessive thirst" not in symptom_blob and "pale skin" not in answer_blob:
                continue
            if "hepatitis" in name_lower and "jaundice" not in symptom_blob and "yellow eyes" not in symptom_blob and "yellow eyes" not in answer_blob:
                continue
            if "gout" in name_lower and "localized swelling" not in symptom_blob and "sudden hot, swollen" not in answer_blob:
                continue

            coverage_ratio = trigger_hits / max(1, len(triggers))
            score = trigger_hits * 1.4 + boost_hits * 2.2 + coverage_ratio

            if "allerg" in name_lower and has_high_fever:
                score -= 2.0

            scored.append((score, cond))

        scored.sort(key=lambda item: item[0], reverse=True)

        explanations: list[dict[str, str]] = []
        next_steps: list[str] = []
        while_waiting_tips: list[str] = []
        recommended_urgency = "self_care"

        if scored:
            top_score = scored[0][0]
            for idx, (score, cond) in enumerate(scored[:4]):
                if idx == 0 and score >= 2.0:
                    likelihood = "likely"
                elif score >= max(1.4, top_score * 0.62):
                    likelihood = "possible"
                else:
                    likelihood = "less likely"

                explanations.append(
                    {
                        "name": cond["name"],
                        "likelihood": likelihood,
                        "rationale": cond["rationale"],
                    }
                )
                for step in cond.get("next_steps", []):
                    if step not in next_steps:
                        next_steps.append(step)
                # Use exact condition-specific while_waiting_tips ONLY from top matching conditions
                if idx == 0 or (idx == 1 and likelihood in ("likely", "possible")):
                    for tip in cond.get("while_waiting_tips", []):
                        if tip not in while_waiting_tips:
                            while_waiting_tips.append(tip)
                if idx == 0 or likelihood == "likely":
                    if cond.get("default_urgency") == "see_doctor_soon":
                        recommended_urgency = "see_doctor_soon"

        if not explanations:
            label = symptoms[0] if symptoms else "reported symptoms"
            explanations = [
                {
                    "name": f"Localized irritation or transient strain related to {label}",
                    "likelihood": "possible",
                    "rationale": f"Based on your report of {label}, mild self-limited irritation is possible, though a clinician can evaluate specific underlying causes.",
                },
                {
                    "name": "Early stage of an evolving inflammatory or infectious process",
                    "likelihood": "less likely",
                    "rationale": "Monitoring progression over 24-48 hours helps clarify whether symptoms resolve or need care.",
                },
            ]
            next_steps = [
                f"Monitor how '{label}' changes over the next 24-48 hours.",
                "Prioritize rest, adequate hydration, and avoiding aggravating triggers.",
                "Consult a healthcare professional if symptoms persist, spread, or worsen.",
            ]

        if not while_waiting_tips:
            while_waiting_tips = self.build_while_waiting_tips(
                symptoms=symptoms,
                answers=answers,
                body_part=body_part,
            )
        else:
            pharmacist_tip = (
                "Avoid self-medicating with leftover prescriptions or unverified doses. If your consultation is delayed, ask a licensed local pharmacist or nurse triage line which safe over-the-counter comfort options suit your age, allergies, and medical conditions."
            )
            if pharmacist_tip not in while_waiting_tips:
                while_waiting_tips.append(pharmacist_tip)

        return {
            "possible_explanations": explanations,
            "what_to_do_next": next_steps[:5],
            "while_waiting_guidance": while_waiting_tips[:5],
            "recommended_urgency": recommended_urgency,
        }

    def build_while_waiting_tips(
        self,
        symptoms: list[str],
        answers: dict[str, str],
        body_part: str | None = None,
    ) -> list[str]:
        """Generate fallback drug-free comfort tips strictly from positive symptom domains (never negative answers)."""
        positive_text = f"{' '.join(symptoms)} {body_part or ''}".lower()
        answer_blob = " ".join(str(v) for v in answers.values()).lower()
        if any(m in answer_blob for m in ("mild fever", "moderate-high fever", "very high fever")):
            positive_text += " fever"

        domains = self.infer_domains(positive_text)
        tips: list[str] = []

        if "gi_acidity" in domains:
            tips.append("Eat small bland meals (oats, plain rice, toast) and sip plain water; stay upright for 2-3 hours after eating.")
            tips.append("Avoid coffee, carbonated drinks, citrus, and spicy or fried foods while waiting.")
        elif "gi" in domains:
            tips.append("Sip oral rehydration solution (ORS) or clear broth every 10-15 minutes to prevent dehydration.")
            tips.append("Stick to bland easily digested foods once nausea pauses; avoid dairy, greasy meals, and caffeine.")

        if "respiratory" in domains or "throat" in domains:
            tips.append("Drink warm water, clear soup, or herbal tea to soothe the throat and help thin airway mucus.")
            tips.append("Gargle gently with warm salt water or inhale clean warm steam for congestion relief.")

        if "fever" in domains:
            tips.append("Wear light breathable clothing in a cool ventilated room and apply a lukewarm damp cloth to your forehead.")

        if "neuro" in domains or "vertigo" in domains:
            tips.append("Rest in a quiet, dimly lit room away from bright screens and sip plain water steadily.")

        if "msk" in domains:
            tips.append("Rest and elevate the sore joint or limb; use a wrapped cool pack if swollen or gentle warmth for stiff muscles.")

        if "urinary" in domains:
            tips.append("Drink steady glasses of plain water and avoid caffeine, soda, alcohol, and spicy foods.")

        if "skin" in domains:
            tips.append("Keep skin clean and cool with loose breathable cotton; avoid scratching and pause new soaps or lotions.")

        if "dental" in domains:
            tips.append("Rinse gently with warm salt water after meals and avoid very hot, icy cold, hard, or sugary foods.")

        if "ent" in domains:
            tips.append("Keep the affected ear dry, avoid cotton swabs, and apply a gentle warm cloth externally if soothing.")

        if "eye" in domains:
            tips.append("Remove contact lenses, avoid rubbing your eyes, and gently clean crusting with clean cooled boiled water.")

        if not tips:
            tips.append("Prioritize rest, steady plain water intake, and light balanced meals while monitoring your symptoms.")

        tips.append(
            "Avoid self-medicating with leftover prescriptions or unverified doses. If your consultation is delayed, ask a licensed local pharmacist or nurse triage line which safe over-the-counter comfort options suit your age, allergies, and medical conditions."
        )
        return tips[:5]
