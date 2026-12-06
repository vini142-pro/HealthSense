"""Triage -> Specialist mapping, city/pincode geolocation fallback, and booking checklists."""

from __future__ import annotations

import re

# Reference coordinates (lat, lng) for manual city/pincode fallback without GPS permission
CITY_COORDS: dict[str, tuple[float, float]] = {
    "delhi": (28.6139, 77.2090),
    "new delhi": (28.6139, 77.2090),
    "mumbai": (19.0760, 72.8777),
    "bengaluru": (12.9716, 77.5946),
    "bangalore": (12.9716, 77.5946),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "pune": (18.5204, 73.8567),
    "kolkata": (22.5726, 88.3639),
}

PINCODE_PREFIX_CITY: dict[str, str] = {
    "11": "delhi",
    "40": "mumbai",
    "56": "bengaluru",
    "50": "hyderabad",
    "60": "chennai",
    "41": "pune",
    "70": "kolkata",
}


def resolve_reference_coords(
    *,
    lat: float | None,
    lng: float | None,
    city: str | None,
    pincode: str | None,
) -> tuple[float | None, float | None]:
    """Use explicit GPS coords when provided, else approximate center from city or pincode."""
    if lat is not None and lng is not None:
        return lat, lng
    if city:
        key = city.strip().lower()
        if key in CITY_COORDS:
            return CITY_COORDS[key]
    if pincode:
        digits = re.sub(r"\D", "", pincode)
        if len(digits) >= 2 and digits[:2] in PINCODE_PREFIX_CITY:
            return CITY_COORDS[PINCODE_PREFIX_CITY[digits[:2]]]
    return None, None


_KEYWORD_TO_SPECIALTIES: list[tuple[tuple[str, ...], list[str]]] = [
    (
        ("chest pain", "chest tightness", "chest pressure", "seene", "palpitation", "cardiac", "heart", "blood pressure", "hypertension"),
        ["Cardiologist", "General Physician"],
    ),
    (
        ("skin", "rash", "itch", "khujli", "daane", "eczema", "hives", "fungal"),
        ["Dermatologist", "General Physician"],
    ),
    (
        ("stomach", "abdominal", "pet dard", "diarrhea", "vomit", "acidity", "gastritis", "nausea"),
        ["Gastroenterologist", "General Physician"],
    ),
    (
        ("cough", "khansi", "asthma", "wheez", "breath", "saans", "bronchitis"),
        ["Pulmonologist", "General Physician"],
    ),
    (
        ("headache", "sar dard", "migraine", "dizz", "chakkar", "vertigo", "numbness"),
        ["Neurologist", "General Physician"],
    ),
    (
        ("urinary", "urine", "peshab", "burning", "uti", "flank", "kidney"),
        ["Urologist", "General Physician"],
    ),
    (
        ("joint", "knee", "back pain", "kamar", "arthritis", "sprain", "shoulder"),
        ["Orthopedist", "General Physician"],
    ),
    (
        ("ear", "throat", "gala", "sinus", "tonsil", "kaan"),
        ["ENT Specialist", "General Physician"],
    ),
    (
        ("pregnan", "period", "pelvic", "menstrual", "gynec"),
        ["Gynecologist", "General Physician"],
    ),
    (
        ("eye", "vision", "blurred", "red eye", "aankh"),
        ["Ophthalmologist", "General Physician"],
    ),
    (
        ("anxiety", "sleep", "stress", "insomnia", "panic"),
        ["Psychiatrist", "General Physician"],
    ),
]


def map_triage_to_specialties(
    *,
    symptom_text: str | None = None,
    protocols: list[str] | None = None,
    age: int | None = None,
) -> list[str]:
    """Map triage symptoms/protocols/age deterministically to ordered doctor specialties."""
    combined = " ".join(
        [
            (symptom_text or "").lower(),
            " ".join(protocols or []).lower(),
        ]
    ).strip()

    matched: list[str] = []
    if age is not None and age < 16:
        matched.append("Pediatrician")

    for keywords, specs in _KEYWORD_TO_SPECIALTIES:
        if any(kw in combined for kw in keywords):
            for spec in specs:
                if spec not in matched:
                    matched.append(spec)

    if "General Physician" not in matched:
        matched.append("General Physician")
    return matched


def build_what_to_carry_checklist(
    *,
    specialization: str,
    chief_symptoms: list[str] | None = None,
    has_current_medicines: bool = False,
) -> list[str]:
    """Generate a practical, non-prescribing preparation checklist for the visit."""
    checklist = [
        "Government-issued photo ID (e.g., Aadhaar, PAN, Driver's License)",
        "Health insurance card or policy number (if insured)",
        "Previous lab reports, X-rays/scans, and past discharge summaries",
        (
            "Written list or photos of current medicines and allergies (already summarized in your profile if shared)"
            if has_current_medicines
            else "List or strips of any current medicines, vitamins, or inhalers you take"
        ),
        "HealthSense Triage Summary printout or PDF (optional, or shared digitally via consent)",
    ]
    spec_lower = specialization.lower()
    if "cardio" in spec_lower:
        checklist.append("Prior ECGs, echocardiograms, or home blood pressure log (if available)")
    elif "gastro" in spec_lower:
        checklist.append("Notes on meal triggers and stool/hydration changes over the past days")
    elif "dermat" in spec_lower:
        checklist.append("Clear well-lit photos of the skin rash from when it first started")
    elif "pediatric" in spec_lower:
        checklist.append("Child vaccination card and recent weight/temperature log")
    elif chief_symptoms and any("fever" in s.lower() for s in chief_symptoms):
        checklist.append("Log of temperature readings with dates and times")
    return checklist


def build_suggested_questions(
    *,
    specialization: str,
    chief_symptoms: list[str] | None = None,
) -> list[str]:
    """Return 4 safe, high-value questions for the patient to ask the clinician (NO medicine advice)."""
    topic = ", ".join(chief_symptoms[:2]) if chief_symptoms else "these symptoms"
    questions = [
        f"Based on my history with {topic}, what are the most likely explanations you want to check first?",
        "Which tests or exams would confirm what is going on, and when should I expect results?",
        "What specific warning signs mean I should seek urgent or emergency care right away?",
        f"When should I schedule a follow-up visit with a {specialization} if symptoms do not improve?",
    ]
    return questions
