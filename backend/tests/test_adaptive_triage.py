"""Tests ensuring follow-up questions and differential reasoning adapt across complaint protocols."""

from fastapi.testclient import TestClient


def _complete_followup(client: TestClient, session_id: str, answers: dict[str, str]) -> dict:
    res = client.post("/api/triage/answer", json={"session_id": session_id, "answers": answers})
    assert res.status_code == 200
    body = res.json()
    while body["status"] == "needs_followup":
        next_ans = {
            q["id"]: answers.get(q["id"], q["options"][0] if q.get("options") else "No")
            for q in body["follow_up_questions"]
        }
        res = client.post("/api/triage/answer", json={"session_id": session_id, "answers": next_ans})
        assert res.status_code == 200
        body = res.json()
    return body["result"]


def test_followup_questions_adapt_to_symptom_domain(client: TestClient) -> None:
    gi_start = client.post(
        "/api/triage/start",
        json={"symptom_text": "Stomach pain and acidity after eating"},
    )
    assert gi_start.status_code == 200
    gi_q_ids = {q["id"] for q in gi_start.json()["follow_up_questions"]}
    assert "abd_red_flags" in gi_q_ids
    assert "abd_location" in gi_q_ids

    msk_start = client.post(
        "/api/triage/start",
        json={"symptom_text": "Knee pain and mild swelling since yesterday"},
    )
    assert msk_start.status_code == 200
    msk_body = msk_start.json()
    assert "knee pain" in msk_body["extracted_symptoms"]["symptoms"]
    msk_q_ids = {q["id"] for q in msk_body["follow_up_questions"]}
    assert "joint_red_flags" in msk_q_ids
    assert "joint_injury" in msk_q_ids
    assert gi_q_ids != msk_q_ids

    result = _complete_followup(
        client,
        msk_body["session_id"],
        {
            "joint_red_flags": "No open wound, high fever, or cold pale foot",
            "joint_injury": "Yes — recent twist, fall, or strain",
            "joint_weight_bearing": "Severe swelling — completely unable to bear weight or move",
        },
    )
    assert result["urgency"] == "see_doctor_soon"
    assert len(result["while_waiting_guidance"]) >= 2
    joined_tips = " ".join(result["while_waiting_guidance"]).lower()
    assert "salt water" not in joined_tips
    assert "lukewarm damp cloth" not in joined_tips
    assert any(
        "sprain" in e["name"].lower() or "strain" in e["name"].lower()
        for e in result["possible_explanations"]
    )
    assert len(result["possible_explanations"][0]["influencing_answers"]) >= 1


def test_named_disease_differentials_and_condition_specific_intakes(client: TestClient) -> None:
    start = client.post(
        "/api/triage/start",
        json={"symptom_text": "High fever with chills and body aches for 2 days"},
    )
    assert start.status_code == 200
    result = _complete_followup(
        client,
        start.json()["session_id"],
        {
            "fever_red_flags": "No neck stiffness, confusion, or severe headache",
            "fever_temp": "103.2",
            "fever_associated": "Cyclic chills and sweating episodes",
            "fever_rash_bleed": "No rash or bleeding",
        },
    )
    names = " ".join(e["name"].lower() for e in result["possible_explanations"])
    assert "malaria" in names


def test_multi_symptom_combination_asks_cross_domain_questions_and_ranks_differential(
    client: TestClient,
) -> None:
    start = client.post(
        "/api/triage/start",
        json={"symptom_text": "High fever and burning urination with flank pain since yesterday"},
    )
    assert start.status_code == 200
    body = start.json()
    q_ids = {q["id"] for q in body["follow_up_questions"]}
    assert "uti_red_flags" in q_ids
    assert "fever_red_flags" in q_ids

    res = _complete_followup(
        client,
        body["session_id"],
        {
            "uti_red_flags": "Yes — fever, chills, and flank/back pain",
            "fever_red_flags": "No neck stiffness, confusion, or severe headache",
            "fever_temp": "102.5",
            "fever_associated": "Mild tiredness only",
            "uti_urine_look": "Cloudy or strong-smelling urine, no visible blood",
            "uti_flank": "Sharp waves of side/back pain radiating toward groin",
        },
    )
    assert res["urgency"] == "see_doctor_soon"
    assert any(
        "pyelonephritis" in e["name"].lower() or "kidney" in e["name"].lower()
        for e in res["possible_explanations"]
    )


def test_eye_and_skin_conditions_get_specific_questions_and_differentials(client: TestClient) -> None:
    eye_start = client.post(
        "/api/triage/start",
        json={"symptom_text": "Pink eye redness and watery eyes since morning"},
    )
    assert eye_start.status_code == 200
    eye_q_ids = {q["id"] for q in eye_start.json()["follow_up_questions"]}
    assert "ent_red_flags" in eye_q_ids
    assert "ent_focus" in eye_q_ids

    eye_res = _complete_followup(
        client,
        eye_start.json()["session_id"],
        {
            "ent_red_flags": "No severe eye pain or loss of vision",
            "ent_focus": "Pink/red eye with sticky discharge",
            "eye_contacts": "No contact lens wear",
        },
    )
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
