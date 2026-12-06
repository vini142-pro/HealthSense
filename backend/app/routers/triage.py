"""Core triage API endpoints: /start, /answer, /{session_id}/result (with Privacy Mode)."""

import logging
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.database import get_db
from app.db.models import FamilyProfile, MedicalProfile, TriageSession, User
from app.models.schemas import (
    MANDATORY_DISCLAIMER,
    ExtractedSymptoms,
    TriageAnswerRequest,
    TriageAnswerResponse,
    TriageResult,
    TriageStartRequest,
    TriageStartResponse,
)
from app.services.encryption import decrypt_json_list
from app.services.explainer import TriageExplainer
from app.services.followup_agent import FollowUpAgent
from app.services.normalizer import normalize_with_mappings
from app.services.rag_retriever import RagRetriever
from app.services.reasoning import TriageReasoningService
from app.services.red_flag_engine import get_red_flag_engine
from app.services.security import get_optional_user
from app.services.symptom_extractor import SymptomExtractor
from app.utils.logging import get_logger, log_event
from app.utils.rate_limit import enforce_rate_limit

router = APIRouter(
    prefix="/api/triage",
    tags=["triage"],
    dependencies=[Depends(enforce_rate_limit)],
)

logger = get_logger("healthsense.triage")


def _is_privacy_mode(header_value: str | None, body_flag: bool) -> bool:
    return body_flag or (header_value or "").strip().lower() in ("1", "true", "yes")


@router.post("/start", response_model=TriageStartResponse)
def start_triage(
    payload: TriageStartRequest,
    x_privacy_mode: str | None = Header(default=None),
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> TriageStartResponse:
    """Start a triage session: run rule-based red flags FIRST before any LLM call."""
    settings = get_settings()
    privacy_mode = _is_privacy_mode(x_privacy_mode, payload.privacy_mode)
    emergency_number = (payload.emergency_number or settings.default_emergency_number).strip()
    session_id = f"priv-{uuid.uuid4()}" if privacy_mode else str(uuid.uuid4())

    combined_input = (
        f"{payload.symptom_text} ({payload.body_part})"
        if payload.body_part
        else payload.symptom_text
    )
    red_flag_engine = get_red_flag_engine()
    red_flag = red_flag_engine.check(
        raw_text=combined_input,
        emergency_number=emergency_number,
    )
    norm_result = normalize_with_mappings(payload.symptom_text)
    normalized_text = norm_result.normalized_text

    if red_flag.is_emergency:
        reasoning = TriageReasoningService()
        emergency_result = reasoning.build_emergency_result(
            session_id=session_id,
            red_flag=red_flag,
            extracted=None,
            answers={},
            emergency_number=emergency_number,
        )
        if not privacy_mode:
            session = TriageSession(
                id=session_id,
                user_id=current_user.id if current_user is not None else None,
                status="emergency",
                emergency_number=emergency_number,
                is_emergency=True,
                red_flag_payload=red_flag.model_dump(mode="json"),
                initial_text=payload.symptom_text,
                normalized_text=normalized_text,
                result_payload=emergency_result.model_dump(mode="json"),
            )
            db.add(session)
            db.commit()

        log_event(
            logger,
            logging.WARNING,
            "triage_started_emergency",
            session_id=session_id,
            privacy_mode=privacy_mode,
            matched_rule_ids=[rule.rule_id for rule in red_flag.matched_rules],
        )
        return TriageStartResponse(
            session_id=session_id,
            status="emergency",
            privacy_mode=privacy_mode,
            red_flag=red_flag,
            extracted_symptoms=None,
            normalized_mappings=norm_result.applied_mappings,
            follow_up_questions=[],
            result=emergency_result,
            emergency_number=emergency_number,
            disclaimer=MANDATORY_DISCLAIMER,
        )

    extractor = SymptomExtractor()
    extracted = extractor.extract(normalized_text)
    if payload.body_part:
        extracted = extracted.model_copy(update={"body_part": payload.body_part})

    # Apply optional family profile + encrypted medical profile context (or inline privacy context)
    profile_age = payload.profile_age
    profile_conditions = list(payload.profile_conditions)
    if payload.profile_id and not privacy_mode:
        profile = db.get(FamilyProfile, payload.profile_id)
        if profile and (
            profile.owner_user_id is None
            or (current_user is not None and profile.owner_user_id == current_user.id)
        ):
            if profile_age is None:
                profile_age = profile.age
            for cond in profile.existing_conditions or []:
                if cond not in profile_conditions:
                    profile_conditions.append(cond)
            med = db.scalar(
                select(MedicalProfile).where(MedicalProfile.profile_id == profile.id)
            )
            if med is not None:
                for cond in decrypt_json_list(med.chronic_conditions_enc):
                    if cond not in profile_conditions:
                        profile_conditions.append(cond)

    if profile_age is not None and extracted.age is None:
        extracted = extracted.model_copy(update={"age": profile_age})
    if profile_conditions:
        merged_conds = list(dict.fromkeys([*extracted.existing_conditions, *profile_conditions]))
        extracted = extracted.model_copy(update={"existing_conditions": merged_conds})

    # Re-check age-dependent red flags once structured age is known
    if extracted.age is not None and extracted.age <= 1 and any("fever" in s.lower() for s in extracted.symptoms):
        infant_flag = red_flag_engine.check(
            raw_text=f"infant high fever {payload.symptom_text}",
            emergency_number=emergency_number,
            age=extracted.age,
        )
        if infant_flag.is_emergency:
            reasoning = TriageReasoningService()
            emergency_result = reasoning.build_emergency_result(
                session_id=session_id,
                red_flag=infant_flag,
                extracted=extracted,
                answers={},
                emergency_number=emergency_number,
            )
            if not privacy_mode:
                session = TriageSession(
                    id=session_id,
                    user_id=current_user.id if current_user is not None else None,
                    status="emergency",
                    emergency_number=emergency_number,
                    is_emergency=True,
                    red_flag_payload=infant_flag.model_dump(mode="json"),
                    initial_text=payload.symptom_text,
                    normalized_text=normalized_text,
                    extracted_symptoms=extracted.model_dump(mode="json"),
                    result_payload=emergency_result.model_dump(mode="json"),
                )
                db.add(session)
                db.commit()
            log_event(
                logger,
                logging.WARNING,
                "triage_started_infant_emergency",
                session_id=session_id,
                privacy_mode=privacy_mode,
            )
            return TriageStartResponse(
                session_id=session_id,
                status="emergency",
                privacy_mode=privacy_mode,
                red_flag=infant_flag,
                extracted_symptoms=extracted,
                normalized_mappings=norm_result.applied_mappings,
                follow_up_questions=[],
                result=emergency_result,
                emergency_number=emergency_number,
                disclaimer=MANDATORY_DISCLAIMER,
            )

    followup_agent = FollowUpAgent()
    questions = followup_agent.generate_questions(
        extracted,
        raw_text=f"{payload.symptom_text} {normalized_text}",
        session_id=session_id,
    )

    if not privacy_mode:
        session = TriageSession(
            id=session_id,
            user_id=current_user.id if current_user is not None else None,
            status="needs_followup",
            emergency_number=emergency_number,
            is_emergency=False,
            red_flag_payload=red_flag.model_dump(mode="json"),
            initial_text=payload.symptom_text,
            normalized_text=normalized_text,
            extracted_symptoms=extracted.model_dump(mode="json"),
            asked_questions=[q.model_dump(mode="json") for q in questions],
            answers={},
        )
        db.add(session)
        db.commit()

    log_event(
        logger,
        logging.INFO,
        "triage_started_followup",
        session_id=session_id,
        privacy_mode=privacy_mode,
        question_count=len(questions),
        symptom_count=len(extracted.symptoms),
    )

    return TriageStartResponse(
        session_id=session_id,
        status="needs_followup",
        privacy_mode=privacy_mode,
        red_flag=red_flag,
        extracted_symptoms=extracted,
        normalized_mappings=norm_result.applied_mappings,
        follow_up_questions=questions,
        result=None,
        emergency_number=emergency_number,
        disclaimer=MANDATORY_DISCLAIMER,
    )


@router.post("/answer", response_model=TriageAnswerResponse)
def answer_followup(
    payload: TriageAnswerRequest,
    x_privacy_mode: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> TriageAnswerResponse:
    """Record follow-up answers, re-run red-flag checks, and compute final result."""
    privacy_mode = _is_privacy_mode(x_privacy_mode, payload.privacy_mode) or payload.session_id.startswith("priv-")

    if privacy_mode:
        if payload.ephemeral_context is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Privacy Mode requires ephemeral_context to evaluate answers without storage.",
            )
        initial_text = payload.ephemeral_context.initial_text
        normalized_text = normalize_with_mappings(initial_text).normalized_text
        extracted = payload.ephemeral_context.extracted_symptoms
        emergency_number = payload.ephemeral_context.emergency_number
        merged_answers = {str(k): str(v).strip() for k, v in payload.answers.items()}
        session = None
    else:
        session = db.get(TriageSession, payload.session_id)
        if session is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Triage session not found.")

        if session.status == "emergency" and session.result_payload:
            existing_result = TriageResult.model_validate(session.result_payload)
            return TriageAnswerResponse(
                session_id=session.id,
                status="emergency",
                privacy_mode=False,
                red_flag=existing_result.red_flag_result,
                follow_up_questions=[],
                result=existing_result,
                emergency_number=session.emergency_number,
                disclaimer=MANDATORY_DISCLAIMER,
            )

        merged_answers = dict(session.answers or {})
        for key, val in payload.answers.items():
            merged_answers[str(key)] = str(val).strip()
        initial_text = session.initial_text
        normalized_text = session.normalized_text
        extracted = ExtractedSymptoms.model_validate(session.extracted_symptoms or {})
        emergency_number = session.emergency_number

    combined_answer_text = " ".join(merged_answers.values())
    red_flag_engine = get_red_flag_engine()
    red_flag = red_flag_engine.check(
        raw_text=f"{initial_text} {combined_answer_text}",
        emergency_number=emergency_number,
        answers=merged_answers,
        age=extracted.age,
    )

    reasoning = TriageReasoningService()

    if red_flag.is_emergency:
        emergency_result = reasoning.build_emergency_result(
            session_id=payload.session_id,
            red_flag=red_flag,
            extracted=extracted,
            answers=merged_answers,
            emergency_number=emergency_number,
        )
        if session is not None:
            session.answers = merged_answers
            session.is_emergency = True
            session.status = "emergency"
            session.red_flag_payload = red_flag.model_dump(mode="json")
            session.result_payload = emergency_result.model_dump(mode="json")
            db.commit()

        log_event(
            logger,
            logging.WARNING,
            "triage_followup_emergency",
            session_id=payload.session_id,
            privacy_mode=privacy_mode,
            matched_rule_ids=[r.rule_id for r in red_flag.matched_rules],
        )
        return TriageAnswerResponse(
            session_id=payload.session_id,
            status="emergency",
            privacy_mode=privacy_mode,
            red_flag=red_flag,
            follow_up_questions=[],
            result=emergency_result,
            emergency_number=emergency_number,
            disclaimer=MANDATORY_DISCLAIMER,
        )

    followup_agent = FollowUpAgent()
    asked_ids = {q.get("id") for q in (session.asked_questions or [])} if session is not None else set(merged_answers.keys())
    next_questions = followup_agent.generate_questions(
        extracted,
        existing_answers=merged_answers,
        raw_text=f"{initial_text} {normalized_text}",
        asked_ids=asked_ids,
        session_id=payload.session_id,
    )
    if next_questions:
        if session is not None:
            session.answers = merged_answers
            existing_q_list = list(session.asked_questions or [])
            known_ids = {q.get("id") for q in existing_q_list}
            for q in next_questions:
                if q.id not in known_ids:
                    existing_q_list.append(q.model_dump(mode="json"))
            session.asked_questions = existing_q_list
            db.commit()
        return TriageAnswerResponse(
            session_id=payload.session_id,
            status="needs_followup",
            privacy_mode=privacy_mode,
            red_flag=red_flag,
            follow_up_questions=next_questions,
            result=None,
            emergency_number=emergency_number,
            disclaimer=MANDATORY_DISCLAIMER,
        )

    base_result = reasoning.evaluate(
        session_id=payload.session_id,
        extracted=extracted,
        answers=merged_answers,
        emergency_number=emergency_number,
        raw_text=f"{initial_text} {normalized_text}",
    )
    retriever = RagRetriever()
    retrieval_query = f"{normalized_text} {' '.join(extracted.symptoms)}"
    retrieval = retriever.retrieve(retrieval_query)
    explainer = TriageExplainer()
    norm_result = normalize_with_mappings(initial_text)
    final_result = explainer.enrich(
        result=base_result,
        extracted=extracted,
        answers=merged_answers,
        retrieval=retrieval,
    ).model_copy(update={"normalized_mappings": norm_result.applied_mappings})

    if session is not None:
        session.answers = merged_answers
        session.status = "completed"
        session.result_payload = final_result.model_dump(mode="json")
        db.commit()

    log_event(
        logger,
        logging.INFO,
        "triage_completed",
        session_id=payload.session_id,
        privacy_mode=privacy_mode,
        urgency=final_result.urgency,
        confidence=final_result.confidence,
    )

    return TriageAnswerResponse(
        session_id=payload.session_id,
        status="completed",
        privacy_mode=privacy_mode,
        red_flag=red_flag,
        follow_up_questions=[],
        result=final_result,
        emergency_number=emergency_number,
        disclaimer=MANDATORY_DISCLAIMER,
    )


@router.get("/{session_id}/result", response_model=TriageResult)
def get_triage_result(
    session_id: str,
    db: Session = Depends(get_db),
) -> TriageResult:
    """Retrieve the computed triage result for a session."""
    session = db.get(TriageSession, session_id)
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Triage session not found.")
    if not session.result_payload:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Follow-up questions must be answered before retrieving final result.",
        )
    return TriageResult.model_validate(session.result_payload)
