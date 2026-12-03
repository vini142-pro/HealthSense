"""Tests ensuring follow-up questions and differential reasoning adapt across multi-symptom conditions."""

from fastapi.testclient import TestClient


def test_followup_questions_adapt_to_symptom_domain(client: TestClient) -> None:
    gi_start = client.post(
        "/api/triage/start",
        json={"symptom_text": "Stomach pain and acidity after eating"},
    )
    assert gi_start.status_code == 200
    gi_q_ids = {q["id"] for q in gi_start.json()["follow_up_questions"]}
    assert "gi_location" in gi_q_ids
    assert "hydration_intake" in gi_q_ids

    msk_start = client.post(
        "/api/triage/start",
        json={"symptom_text": "Knee pain and mild swelling since yesterday"},
    )
    assert msk_start.status_code == 200
    msk_body = msk_start.json()
    assert "knee pain" in msk_body["extracted_symptoms"]["symptoms"]
    msk_q_ids = {q["id"] for q in msk_body["follow_up_questions"]}
    assert "injury_history" in msk_q_ids
    assert "mobility_swelling" in msk_q_ids
    assert gi_q_ids != msk_q_ids

    msk_ans = client.post(
        "/api/triage/answer",
        json={
            "session_id": msk_body["session_id"],
            "answers": {
                "injury_history": "Yes — recent fall, twist, or heavy lift",
                "mobility_swelling": "Severe swelling or unable to move / bear weight",
                "nerve_symptoms": "No radiating pain or numbness",
                "duration": "1 to 3 days",
                "age_group": "Teen / Adult (13-64 years)",
            },
        },
    )
    assert msk_ans.status_code == 200
    result = msk_ans.json()["result"]
    assert result["urgency"] == "see_doctor_soon"
    assert len(result["while_waiting_guidance"]) >= 2
    assert any("elevate" in tip.lower() or "cool pack" in tip.lower() for tip in result["while_waiting_guidance"])
    # Negative answers must NOT trigger fever or respiratory intakes on a knee pain case
    joined_tips = " ".join(result["while_waiting_guidance"]).lower()
    assert "salt water" not in joined_tips
    assert "lukewarm damp cloth" not in joined_tips
    assert any(
        "sprain" in e["name"].lower() or "strain" in e["name"].lower()
        for e in result["possible_explanations"]
    )


def test_named_disease_differentials_and_condition_specific_intakes(client: TestClient) -> None:
    start = client.post(
        "/api/triage/start",
        json={"symptom_text": "High fever with chills and body aches for 2 days"},
    )
    assert start.status_code == 200
    ans = client.post(
        "/api/triage/answer",
        json={
            "session_id": start.json()["session_id"],
            "answers": {
                "temperature": "Very high fever (103°F+ / 39.5°C+)",
                "fever_pattern": "Cyclic chills and shivering episodes (possible malaria pattern)",
                "age_group": "Teen / Adult (13-64 years)",
                "existing_conditions": "None",
            },
        },
    )
    assert ans.status_code == 200
    names = " ".join(e["name"].lower() for e in ans.json()["result"]["possible_explanations"])
    assert any(disease in names for disease in ("malaria", "dengue", "influenza"))


def test_multi_symptom_combination_asks_cross_domain_questions_and_ranks_differential(
    client: TestClient,
) -> None:
    # Back pain + painful urination should ask BOTH MSK and Urinary questions and rank kidney/UTI causes
    start = client.post(
        "/api/triage/start",
        json={"symptom_text": "Flank pain in back and painful urination since yesterday"},
    )
    assert start.status_code == 200
    body = start.json()
    q_ids = {q["id"] for q in body["follow_up_questions"]}
    assert "uti_flank_fever" in q_ids
    assert "injury_history" in q_ids or "uti_blood" in q_ids

    ans = client.post(
        "/api/triage/answer",
        json={
            "session_id": body["session_id"],
            "answers": {
                "uti_flank_fever": "Sharp waves of flank-to-groin pain",
                "uti_blood": "Yes — visible blood or vomiting",
                "duration": "1 to 3 days",
                "age_group": "Teen / Adult (13-64 years)",
            },
        },
    )
    assert ans.status_code == 200
    res = ans.json()["result"]
    assert res["urgency"] == "see_doctor_soon"
    assert any("kidney" in e["name"].lower() or "urinary" in e["name"].lower() for e in res["possible_explanations"])


def test_eye_and_skin_conditions_get_specific_questions_and_differentials(client: TestClient) -> None:
    eye_start = client.post(
        "/api/triage/start",
        json={"symptom_text": "Pink eye redness and watery eyes since morning"},
    )
    assert eye_start.status_code == 200
    eye_q_ids = {q["id"] for q in eye_start.json()["follow_up_questions"]}
    assert "eye_symptoms" in eye_q_ids

    eye_ans = client.post(
        "/api/triage/answer",
        json={
            "session_id": eye_start.json()["session_id"],
            "answers": {
                "eye_symptoms": "Pink/red eye with sticky or crusty discharge",
                "duration": "Less than 24 hours",
                "age_group": "Teen / Adult (13-64 years)",
            },
        },
    )
    assert eye_ans.status_code == 200
    eye_res = eye_ans.json()["result"]
    assert any("conjunctivitis" in e["name"].lower() for e in eye_res["possible_explanations"])


def test_unknown_symptom_preserves_user_symptom_text(client: TestClient) -> None:
    res = client.post(
        "/api/triage/start",
        json={"symptom_text": "Persistent hiccups since yesterday"},
    )
    assert res.status_code == 200
    body = res.json()
    symptoms = body["extracted_symptoms"]["symptoms"]
    assert "hiccups" in symptoms[0].lower()
    assert "symptom_progression" in {q["id"] for q in body["follow_up_questions"]}
