"""Unified voice conversation manager ('Sehat Saathi') reusing existing triage and booking."""

from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.db.models import (
    Appointment,
    Doctor,
    DoctorSlot,
    EmergencyContact,
    FamilyProfile,
    MedicalProfile,
    TriageSession,
    User,
)
from app.models.schemas import ExtractedSymptoms, FollowUpQuestion, RedFlagResult, TriageResult
from app.services.doctor_mapping import (
    build_suggested_questions,
    build_what_to_carry_checklist,
    map_triage_to_specialties,
)
from app.services.doctor_seed import ensure_demo_doctors_seeded
from app.services.encryption import decrypt_json_list
from app.services.explainer import TriageExplainer
from app.services.followup_agent import FollowUpAgent
from app.services.language_style import (
    LanguageStyle,
    detect_language_style,
    get_localized_question_text,
    tts_locale_for_style,
)
from app.services.normalizer import normalize_with_mappings
from app.services.rag_retriever import RagRetriever
from app.services.reasoning import TriageReasoningService
from app.services.red_flag_engine import get_red_flag_engine
from app.services.safety_guard import SafetyGuard
from app.services.symptom_extractor import SymptomExtractor
from app.utils.logging import get_logger, log_event

logger = get_logger("healthsense.voice_agent")

_YES_TOKENS = ("yes", "yeah", "yup", "haan", "ha", "han", "ji", "ok", "okay", "confirm", "kar do", "kardo", "book it", "हाँ", "जी", "ठीक है")
_NO_TOKENS = ("no", "nope", "nah", "nahi", "na", "mat", "cancel", "rehne do", "नहीं", "मत")


@dataclass
class VoiceConversationState:
    """Ephemeral turn state for multi-turn voice dialog."""

    conversation_id: str
    language: LanguageStyle = "en"
    triage_session_id: str | None = None
    pending_question: FollowUpQuestion | None = None
    pending_booking: dict[str, Any] | None = None
    latest_appointment_id: str | None = None
    last_urgency: str | None = None
    last_symptoms: list[str] = field(default_factory=list)
    profile_id: str | None = None


_CONVERSATIONS: dict[str, VoiceConversationState] = {}


def reset_voice_conversations() -> None:
    """Reset in-memory voice conversation store for tests."""
    _CONVERSATIONS.clear()


def _get_or_create_state(conversation_id: str | None) -> VoiceConversationState:
    if conversation_id and conversation_id in _CONVERSATIONS:
        return _CONVERSATIONS[conversation_id]
    new_id = conversation_id or str(uuid.uuid4())
    state = VoiceConversationState(conversation_id=new_id)
    _CONVERSATIONS[new_id] = state
    return state


def _msg_by_lang(lang: LanguageStyle, *, en: str, hi: str, hinglish: str) -> str:
    if lang == "hi":
        return hi
    if lang == "hinglish":
        return hinglish
    return en


def _matches_any(text_lower: str, phrases: tuple[str, ...]) -> bool:
    return any(re.search(rf"(?<!\w){re.escape(p)}(?!\w)", text_lower) for p in phrases)


def _format_slot_spoken(slot_start: datetime, lang: LanguageStyle) -> str:
    dt = slot_start.replace(tzinfo=timezone.utc) if slot_start.tzinfo is None else slot_start
    time_str = dt.strftime("%I:%M %p").lstrip("0")
    date_str = dt.strftime("%d %b")
    if lang == "hinglish":
        return f"{date_str} ko {time_str}"
    if lang == "hi":
        return f"{date_str} को {time_str}"
    return f"{date_str} at {time_str}"


class VoiceConversationManager:
    """Orchestrates voice turns cleanly across emergency, triage, booking, family & checklists."""

    def handle_turn(
        self,
        *,
        db: Session,
        transcript: str,
        conversation_id: str | None = None,
        preferred_language: str | None = None,
        emergency_number: str = "112 / 108",
        profile_id: str | None = None,
        city: str | None = None,
        current_user: User | None = None,
    ) -> dict[str, Any]:
        settings = get_settings()
        assistant_name = settings.assistant_name
        state = _get_or_create_state(conversation_id)
        if profile_id:
            state.profile_id = profile_id

        cleaned = (transcript or "").strip()
        if len(cleaned) < 2:
            lang = state.language
            return {
                "conversation_id": state.conversation_id,
                "assistant_name": assistant_name,
                "avatar_provider": settings.avatar_provider,
                "language": lang,
                "tts_locale": tts_locale_for_style(lang),
                "intent": "clarify",
                "action": "repeat_prompt",
                "reply_text": _msg_by_lang(
                    lang,
                    en="Sorry, I did not hear clearly. Please say that again.",
                    hi="माफ कीजिए, साफ सुनाई नहीं दिया। कृपया दोबारा बोलिए।",
                    hinglish="Maaf kijiye, dobara boliye.",
                ),
                "disclaimer": f"I am {assistant_name}, an AI health assistant, NOT a doctor.",
                "is_emergency": False,
                "suggested_replies": ["Fever and cough", "Find doctor", "Call family"],
            }

        detected = detect_language_style(cleaned)
        if preferred_language in ("en", "hi", "hinglish"):
            lang: LanguageStyle = preferred_language  # type: ignore[assignment]
        elif detected != "en" or state.language == "en":
            lang = detected
        else:
            # Keep hi/hinglish conversation style on short neutral answers like "yes" or "2 days"
            lang = state.language
        state.language = lang

        # 1. Deterministic Red-Flag Engine ALWAYS runs first on every voice turn
        red_flag = get_red_flag_engine().check(raw_text=cleaned, emergency_number=emergency_number)
        if red_flag.is_emergency:
            state.last_urgency = "urgent_care_now"
            reply = _msg_by_lang(
                lang,
                en=f"Emergency signs detected. Please call {emergency_number} immediately or go to the nearest hospital right now.",
                hi=f"आपातकालीन लक्षण दिखे हैं। कृपया तुरंत {emergency_number} पर कॉल करें या नजदीकी अस्पताल जाएं।",
                hinglish=f"Emergency ke sanket hain. Kripya turant {emergency_number} par call karein ya nazdeeki hospital jayein.",
            )
            return self._build_response(
                state=state,
                assistant_name=assistant_name,
                avatar_provider=settings.avatar_provider,
                intent="emergency",
                action="trigger_emergency",
                reply_text=reply,
                is_emergency=True,
                red_flag=red_flag,
                suggested_replies=[f"Call {emergency_number}", "Call family"],
            )

        lowered = cleaned.lower()

        # 2. Voice confirmation gate when a booking proposal is pending
        if state.pending_booking is not None:
            if _matches_any(lowered, _YES_TOKENS):
                return self._execute_confirmed_booking(db=db, state=state, current_user=current_user)
            if _matches_any(lowered, _NO_TOKENS):
                state.pending_booking = None
                return self._build_response(
                    state=state,
                    assistant_name=assistant_name,
                    avatar_provider=settings.avatar_provider,
                    intent="booking_declined",
                    action="none",
                    reply_text=_msg_by_lang(
                        lang,
                        en="Okay, I did not book the appointment. Tell me if you want a different doctor or time.",
                        hi="ठीक है, मैंने अपॉइंटमेंट बुक नहीं किया। अगर आप कोई दूसरा समय चाहते हैं तो बताएं।",
                        hinglish="Theek hai, booking nahi ki gayi hai. Agar doosra doctor ya time chahiye toh batayein.",
                    ),
                    suggested_replies=["Find doctor", "Describe symptoms"],
                )

        # 3. Intent routing for non-triage and action intents
        if any(p in lowered for p in ("cancel appointment", "cancel booking", "appointment cancel", "बुकिंग कैंसिल", "अपॉइंटमेंट रद्द")):
            return self._handle_cancel_appointment(db=db, state=state, current_user=current_user)

        if any(p in lowered for p in ("what to carry", "kya le kar", "kya le jana", "checklist", "क्या ले जाना", "कागज")):
            return self._handle_what_to_carry(db=db, state=state, current_user=current_user)

        if any(p in lowered for p in ("call family", "alert family", "family ko call", "parivar ko", "ghar phone", "परिवार को कॉल", "घर पर कॉल")):
            return self._handle_call_family(db=db, state=state, current_user=current_user)

        if any(p in lowered for p in ("add family", "family member", "maa ka profile", "papa ka profile", "प्रोफ़ाइल जोड़ें", "परिवार जोड़ें")):
            return self._handle_add_family(db=db, state=state, text=cleaned, current_user=current_user)

        if any(p in lowered for p in ("find doctor", "book doctor", "book appointment", "doctor dhundho", "doctor dikhao", "डॉक्टर दिखाओ", "डॉक्टर से मिलना", "अपॉइंटमेंट")):
            return self._handle_find_and_propose_doctor(
                db=db, state=state, city=city, symptom_hint=cleaned
            )

        # 4. Continue active follow-up question or start fresh triage
        if state.triage_session_id and state.pending_question is not None:
            return self._advance_triage_followup(
                db=db,
                state=state,
                answer_text=cleaned,
                emergency_number=emergency_number,
            )

        return self._start_voice_triage(
            db=db,
            state=state,
            symptom_text=cleaned,
            emergency_number=emergency_number,
            current_user=current_user,
        )

    def _build_response(
        self,
        *,
        state: VoiceConversationState,
        assistant_name: str,
        avatar_provider: str,
        intent: str,
        action: str,
        reply_text: str,
        is_emergency: bool = False,
        red_flag: RedFlagResult | None = None,
        follow_up_question: FollowUpQuestion | None = None,
        triage_result: TriageResult | None = None,
        doctor_suggestion: dict[str, Any] | None = None,
        appointment: dict[str, Any] | None = None,
        checklist: list[str] | None = None,
        contacts: list[dict[str, Any]] | None = None,
        suggested_replies: list[str] | None = None,
    ) -> dict[str, Any]:
        # Enforce SafetyGuard on all spoken replies so no drug/dosage/diagnosis leaks
        safe_reply, _ = SafetyGuard().sanitize_sentence(
            reply_text,
            fallback=_msg_by_lang(
                state.language,
                en="Please consult a doctor for personalized medical advice.",
                hi="कृपया सही चिकित्सकीय सलाह के लिए डॉक्टर से मिलें।",
                hinglish="Kripya sahi jaankari ke liye doctor se salah lein.",
            ),
        )
        return {
            "conversation_id": state.conversation_id,
            "assistant_name": assistant_name,
            "avatar_provider": avatar_provider,
            "language": state.language,
            "tts_locale": tts_locale_for_style(state.language),
            "intent": intent,
            "action": action,
            "reply_text": safe_reply,
            "disclaimer": f"I am {assistant_name}, an AI health assistant, NOT a doctor.",
            "is_emergency": is_emergency,
            "red_flag": red_flag.model_dump(mode="json") if red_flag else None,
            "follow_up_question": follow_up_question.model_dump(mode="json") if follow_up_question else None,
            "triage_result": triage_result.model_dump(mode="json") if triage_result else None,
            "doctor_suggestion": doctor_suggestion,
            "appointment": appointment,
            "checklist": checklist or [],
            "contacts": contacts or [],
            "suggested_replies": suggested_replies or [],
        }

    def _start_voice_triage(
        self,
        *,
        db: Session,
        state: VoiceConversationState,
        symptom_text: str,
        emergency_number: str,
        current_user: User | None,
    ) -> dict[str, Any]:
        settings = get_settings()
        norm_result = normalize_with_mappings(symptom_text)
        extracted = SymptomExtractor().extract(norm_result.normalized_text)

        if state.profile_id:
            prof = db.get(FamilyProfile, state.profile_id)
            if prof and (prof.owner_user_id is None or (current_user and prof.owner_user_id == current_user.id)):
                if prof.age is not None and extracted.age is None:
                    extracted = extracted.model_copy(update={"age": prof.age})
                conds = list(prof.existing_conditions or [])
                med = db.scalar(select(MedicalProfile).where(MedicalProfile.profile_id == prof.id))
                if med is not None:
                    conds.extend(decrypt_json_list(med.chronic_conditions_enc))
                if conds:
                    merged = list(dict.fromkeys([*extracted.existing_conditions, *conds]))
                    extracted = extracted.model_copy(update={"existing_conditions": merged})

        session_id = str(uuid.uuid4())
        state.triage_session_id = session_id
        state.last_symptoms = list(extracted.symptoms or [])

        questions = FollowUpAgent().generate_questions(
            extracted,
            raw_text=f"{symptom_text} {norm_result.normalized_text}",
            session_id=session_id,
        )
        # Keep ONLY ONE question at a time for warm voice conversation!
        next_q = questions[0] if questions else None

        session = TriageSession(
            id=session_id,
            user_id=current_user.id if current_user is not None else None,
            status="needs_followup" if next_q else "completed",
            emergency_number=emergency_number,
            is_emergency=False,
            initial_text=symptom_text,
            normalized_text=norm_result.normalized_text,
            extracted_symptoms=extracted.model_dump(mode="json"),
            asked_questions=[next_q.model_dump(mode="json")] if next_q else [],
            answers={},
        )
        db.add(session)
        db.commit()

        if next_q is not None:
            localized_q = get_localized_question_text(next_q.id, next_q.question, state.language)
            next_q_localized = next_q.model_copy(update={"question": localized_q})
            state.pending_question = next_q_localized

            prefix = _msg_by_lang(
                state.language,
                en="I am Sehat Saathi, an AI health assistant, not a doctor. Let me understand better.",
                hi="मैं सेहत साथी हूँ, एक एआई स्वास्थ्य सहायक, डॉक्टर नहीं। मुझे थोड़ा और बताएं।",
                hinglish="Main Sehat Saathi hoon, ek AI health assistant, doctor nahi. Mujhe thoda aur batayein.",
            )
            return self._build_response(
                state=state,
                assistant_name=settings.assistant_name,
                avatar_provider=settings.avatar_provider,
                intent="describe_symptoms",
                action="ask_followup",
                reply_text=f"{prefix} {localized_q}",
                follow_up_question=next_q_localized,
                suggested_replies=next_q_localized.options[:3] or ["Yes", "No"],
            )

        return self._finalize_voice_triage(db=db, state=state, session=session, emergency_number=emergency_number)

    def _advance_triage_followup(
        self,
        *,
        db: Session,
        state: VoiceConversationState,
        answer_text: str,
        emergency_number: str,
    ) -> dict[str, Any]:
        settings = get_settings()
        assert state.triage_session_id and state.pending_question
        session = db.get(TriageSession, state.triage_session_id)
        if session is None:
            state.triage_session_id = None
            state.pending_question = None
            return self._start_voice_triage(
                db=db,
                state=state,
                symptom_text=answer_text,
                emergency_number=emergency_number,
                current_user=None,
            )

        merged_answers = dict(session.answers or {})
        merged_answers[state.pending_question.id] = answer_text
        extracted = ExtractedSymptoms.model_validate(session.extracted_symptoms or {})

        # Re-run deterministic red flags after each spoken answer
        red_flag = get_red_flag_engine().check(
            raw_text=f"{session.initial_text} {' '.join(merged_answers.values())}",
            emergency_number=emergency_number,
            answers=merged_answers,
            age=extracted.age,
        )
        if red_flag.is_emergency:
            session.is_emergency = True
            session.status = "emergency"
            session.answers = merged_answers
            db.commit()
            state.pending_question = None
            state.last_urgency = "urgent_care_now"
            return self._build_response(
                state=state,
                assistant_name=settings.assistant_name,
                avatar_provider=settings.avatar_provider,
                intent="emergency",
                action="trigger_emergency",
                reply_text=_msg_by_lang(
                    state.language,
                    en=f"Emergency warning signs detected from your answer. Call {emergency_number} right away.",
                    hi=f"आपके जवाब में आपातकालीन लक्षण मिले हैं। कृपया तुरंत {emergency_number} पर कॉल करें।",
                    hinglish=f"Aapke jawab mein emergency sanket mile hain. Turant {emergency_number} par call karein.",
                ),
                is_emergency=True,
                red_flag=red_flag,
            )

        asked_ids = {q.get("id") for q in (session.asked_questions or [])}
        asked_ids.update(merged_answers.keys())
        remaining = FollowUpAgent().generate_questions(
            extracted,
            existing_answers=merged_answers,
            raw_text=f"{session.initial_text} {session.normalized_text}",
            asked_ids=asked_ids,
            session_id=session.id,
        )
        if remaining and len(merged_answers) < 4:
            next_q = remaining[0]
            localized_q = get_localized_question_text(next_q.id, next_q.question, state.language)
            next_q_localized = next_q.model_copy(update={"question": localized_q})
            state.pending_question = next_q_localized

            session.answers = merged_answers
            q_list = list(session.asked_questions or [])
            q_list.append(next_q_localized.model_dump(mode="json"))
            session.asked_questions = q_list
            db.commit()

            return self._build_response(
                state=state,
                assistant_name=settings.assistant_name,
                avatar_provider=settings.avatar_provider,
                intent="answer_followup",
                action="ask_followup",
                reply_text=localized_q,
                follow_up_question=next_q_localized,
                suggested_replies=next_q_localized.options[:3] or ["Yes", "No"],
            )

        session.answers = merged_answers
        return self._finalize_voice_triage(
            db=db, state=state, session=session, emergency_number=emergency_number
        )

    def _finalize_voice_triage(
        self,
        *,
        db: Session,
        state: VoiceConversationState,
        session: TriageSession,
        emergency_number: str,
    ) -> dict[str, Any]:
        settings = get_settings()
        extracted = ExtractedSymptoms.model_validate(session.extracted_symptoms or {})
        answers = dict(session.answers or {})

        base_result = TriageReasoningService().evaluate(
            session_id=session.id,
            extracted=extracted,
            answers=answers,
            emergency_number=emergency_number,
            raw_text=f"{session.initial_text} {session.normalized_text}",
        )
        retrieval = RagRetriever().retrieve(f"{session.normalized_text} {' '.join(extracted.symptoms)}")
        final_result = TriageExplainer().enrich(
            result=base_result,
            extracted=extracted,
            answers=answers,
            retrieval=retrieval,
        )

        session.status = "completed"
        session.result_payload = final_result.model_dump(mode="json")
        db.commit()

        state.pending_question = None
        state.last_urgency = final_result.urgency
        state.last_symptoms = list(extracted.symptoms or [])

        top_cause = (
            final_result.possible_explanations[0].name
            if final_result.possible_explanations
            else "general viral or mild illness"
        )
        if final_result.urgency == "urgent_care_now":
            reply = _msg_by_lang(
                state.language,
                en=f"This needs urgent medical attention. Please visit the nearest hospital or call {emergency_number}.",
                hi="इसे तुरंत डॉक्टर को दिखाने की जरूरत है। कृपया नजदीकी अस्पताल जाएं।",
                hinglish=f"Ise turant doctor ko dikhane ki zaroorat hai. Nazdeeki hospital jayein ya {emergency_number} call karein.",
            )
            action = "trigger_emergency"
        else:
            reply = _msg_by_lang(
                state.language,
                en=f"Thank you. {final_result.urgency_label}. One possibility to discuss with a doctor is {top_cause}. Would you like me to find a nearby doctor?",
                hi=f"धन्यवाद। सलाह: {final_result.urgency_label}। डॉक्टर से {top_cause} के बारे में बात करें। क्या मैं नजदीकी डॉक्टर ढूंढूं?",
                hinglish=f"Shukriya. Salah: {final_result.urgency_label}. Doctor se {top_cause} ke baare mein baat karein. Kya main nazdeeki doctor dhundhun?",
            )
            action = "triage_complete"

        log_event(logger, logging.INFO, "voice_triage_completed", session_id=session.id, lang=state.language)
        return self._build_response(
            state=state,
            assistant_name=settings.assistant_name,
            avatar_provider=settings.avatar_provider,
            intent="triage_result",
            action=action,
            reply_text=reply,
            is_emergency=(final_result.urgency == "urgent_care_now"),
            triage_result=final_result,
            suggested_replies=["Find doctor", "What to carry", "Call family"],
        )

    def _handle_find_and_propose_doctor(
        self,
        *,
        db: Session,
        state: VoiceConversationState,
        city: str | None,
        symptom_hint: str,
    ) -> dict[str, Any]:
        settings = get_settings()
        ensure_demo_doctors_seeded(db)

        specs = map_triage_to_specialties(symptom_text=f"{symptom_hint} {' '.join(state.last_symptoms)}")
        target_spec = specs[0]
        query = select(Doctor).options(selectinload(Doctor.slots)).where(Doctor.specialization == target_spec)
        if city:
            query = query.where(Doctor.city.ilike(city.strip()))
        docs = list(db.scalars(query))
        if not docs:
            docs = list(db.scalars(select(Doctor).options(selectinload(Doctor.slots))))

        now_utc = datetime.now(timezone.utc)
        chosen_doc: Doctor | None = None
        chosen_slot: DoctorSlot | None = None
        for d in docs:
            open_slots = [
                s
                for s in (d.slots or [])
                if not s.is_booked
                and (s.slot_start.replace(tzinfo=timezone.utc) if s.slot_start.tzinfo is None else s.slot_start)
                >= now_utc
            ]
            if open_slots:
                chosen_doc = d
                chosen_slot = open_slots[0]
                break

        if chosen_doc is None or chosen_slot is None:
            return self._build_response(
                state=state,
                assistant_name=settings.assistant_name,
                avatar_provider=settings.avatar_provider,
                intent="find_doctors",
                action="none",
                reply_text=_msg_by_lang(
                    state.language,
                    en="No open demo slots were found right now. Please open the Doctors page to adjust filters.",
                    hi="अभी कोई खाली स्लॉट नहीं मिला। कृपया डॉक्टर सूची में फ़िल्टर बदलकर देखें।",
                    hinglish="Abhi koi khali slot nahi mila. Kripya Doctors page mein filter badal kar dekhein.",
                ),
            )

        slot_label = _format_slot_spoken(chosen_slot.slot_start, state.language)
        state.pending_booking = {
            "doctor_id": chosen_doc.id,
            "doctor_name": chosen_doc.name,
            "specialization": chosen_doc.specialization,
            "clinic_name": chosen_doc.clinic_name,
            "fee_inr": chosen_doc.fee_inr,
            "slot_id": chosen_slot.id,
            "slot_start": chosen_slot.slot_start.isoformat(),
            "slot_label": slot_label,
        }
        reply = _msg_by_lang(
            state.language,
            en=f"I found {chosen_doc.name} ({chosen_doc.specialization}) at {chosen_doc.clinic_name}. Shall I book {slot_label}? Please say Yes or No.",
            hi=f"{slot_label} पर {chosen_doc.name} ({chosen_doc.specialization}) उपलब्ध हैं। क्या मैं अपॉइंटमेंट बुक करूं? हाँ या नहीं बोलें।",
            hinglish=f"{slot_label} par {chosen_doc.name} ({chosen_doc.specialization}) available hain. Kya main appointment book karoon? Haan ya Nahi bolein.",
        )
        return self._build_response(
            state=state,
            assistant_name=settings.assistant_name,
            avatar_provider=settings.avatar_provider,
            intent="find_doctors",
            action="confirm_booking",
            reply_text=reply,
            doctor_suggestion=state.pending_booking,
            suggested_replies=["Haan, book kar do", "Nahi"] if state.language != "en" else ["Yes, book it", "No"],
        )

    def _execute_confirmed_booking(
        self,
        *,
        db: Session,
        state: VoiceConversationState,
        current_user: User | None,
    ) -> dict[str, Any]:
        settings = get_settings()
        pending = state.pending_booking
        state.pending_booking = None
        if not pending:
            return self._build_response(
                state=state,
                assistant_name=settings.assistant_name,
                avatar_provider=settings.avatar_provider,
                intent="book_appointment",
                action="none",
                reply_text="No pending booking to confirm.",
            )

        res = db.execute(
            update(DoctorSlot)
            .where(
                DoctorSlot.id == pending["slot_id"],
                DoctorSlot.doctor_id == pending["doctor_id"],
                DoctorSlot.is_booked.is_(False),
            )
            .values(is_booked=True, version=DoctorSlot.version + 1)
        )
        if res.rowcount != 1:
            db.rollback()
            return self._build_response(
                state=state,
                assistant_name=settings.assistant_name,
                avatar_provider=settings.avatar_provider,
                intent="book_appointment",
                action="none",
                reply_text=_msg_by_lang(
                    state.language,
                    en="Sorry, that slot was just taken. Shall I search for another doctor?",
                    hi="माफ कीजिए, यह स्लॉट अभी बुक हो गया। क्या मैं दूसरा स्लॉट ढूंढूं?",
                    hinglish="Maaf kijiye, yeh slot abhi book ho gaya. Kya main doosra slot dhundhun?",
                ),
                suggested_replies=["Find doctor"],
            )

        checklist = build_what_to_carry_checklist(
            specialization=pending["specialization"],
            chief_symptoms=state.last_symptoms,
        )
        questions = build_suggested_questions(
            specialization=pending["specialization"],
            chief_symptoms=state.last_symptoms,
        )

        patient_name = current_user.full_name if current_user else "Voice Assistant User"
        appt = Appointment(
            id=str(uuid.uuid4()),
            user_id=current_user.id if current_user else None,
            profile_id=state.profile_id if current_user else None,
            doctor_id=pending["doctor_id"],
            slot_id=pending["slot_id"],
            session_id=state.triage_session_id,
            patient_name=patient_name,
            share_triage_summary=False,
            share_medical_profile=False,
            what_to_carry_checklist=checklist,
            suggested_questions=questions,
            status="confirmed",
            confirmation_channel="sms",
            confirmation_detail="Confirmed via Sehat Saathi voice booking (mock).",
        )
        db.add(appt)
        db.commit()
        state.latest_appointment_id = appt.id

        reply = _msg_by_lang(
            state.language,
            en=f"Confirmed! Your appointment with {pending['doctor_name']} for {pending['slot_label']} is booked. Ask 'What to carry' anytime.",
            hi=f"बधाई हो! {pending['slot_label']} के लिए {pending['doctor_name']} के साथ अपॉइंटमेंट बुक हो गया है।",
            hinglish=f"Confirm ho gaya! {pending['slot_label']} par {pending['doctor_name']} ke saath appointment book ho gaya hai.",
        )
        return self._build_response(
            state=state,
            assistant_name=settings.assistant_name,
            avatar_provider=settings.avatar_provider,
            intent="book_appointment",
            action="appointment_booked",
            reply_text=reply,
            appointment={"id": appt.id, **pending, "status": "confirmed"},
            checklist=checklist,
            suggested_replies=["What to carry", "Cancel appointment"],
        )

    def _handle_cancel_appointment(
        self,
        *,
        db: Session,
        state: VoiceConversationState,
        current_user: User | None,
    ) -> dict[str, Any]:
        settings = get_settings()
        appt: Appointment | None = None
        if state.latest_appointment_id:
            appt = db.get(Appointment, state.latest_appointment_id)
        elif current_user is not None:
            appt = db.scalar(
                select(Appointment)
                .where(Appointment.user_id == current_user.id, Appointment.status != "cancelled")
                .order_by(Appointment.created_at.desc())
                .limit(1)
            )
        if appt is None or appt.status == "cancelled":
            return self._build_response(
                state=state,
                assistant_name=settings.assistant_name,
                avatar_provider=settings.avatar_provider,
                intent="cancel_appointment",
                action="none",
                reply_text=_msg_by_lang(
                    state.language,
                    en="There is no active appointment to cancel.",
                    hi="रद्द करने के लिए कोई सक्रिय अपॉइंटमेंट नहीं मिला।",
                    hinglish="Cancel karne ke liye koi active appointment nahi mila.",
                ),
            )

        appt.status = "cancelled"
        db.execute(update(DoctorSlot).where(DoctorSlot.id == appt.slot_id).values(is_booked=False))
        db.commit()
        return self._build_response(
            state=state,
            assistant_name=settings.assistant_name,
            avatar_provider=settings.avatar_provider,
            intent="cancel_appointment",
            action="appointment_cancelled",
            reply_text=_msg_by_lang(
                state.language,
                en="Your appointment has been cancelled cleanly.",
                hi="आपका अपॉइंटमेंट रद्द कर दिया गया है।",
                hinglish="Aapka appointment cancel kar diya gaya hai.",
            ),
        )

    def _handle_what_to_carry(
        self,
        *,
        db: Session,
        state: VoiceConversationState,
        current_user: User | None,
    ) -> dict[str, Any]:
        settings = get_settings()
        checklist: list[str] | None = None
        if state.latest_appointment_id:
            appt = db.get(Appointment, state.latest_appointment_id)
            if appt and appt.what_to_carry_checklist:
                checklist = list(appt.what_to_carry_checklist)
        if not checklist:
            checklist = build_what_to_carry_checklist(
                specialization="General Physician",
                chief_symptoms=state.last_symptoms,
            )

        summary_items = ", ".join(checklist[:3])
        return self._build_response(
            state=state,
            assistant_name=settings.assistant_name,
            avatar_provider=settings.avatar_provider,
            intent="what_to_carry",
            action="show_checklist",
            reply_text=_msg_by_lang(
                state.language,
                en=f"Please carry: {summary_items}.",
                hi=f"कृपया साथ ले जाएं: {summary_items}।",
                hinglish=f"Kripya saath le jayein: {summary_items}.",
            ),
            checklist=checklist,
            suggested_replies=["Find doctor", "Call family"],
        )

    def _handle_call_family(
        self,
        *,
        db: Session,
        state: VoiceConversationState,
        current_user: User | None,
    ) -> dict[str, Any]:
        settings = get_settings()
        contacts: list[dict[str, Any]] = []
        if current_user is not None:
            rows = list(
                db.scalars(
                    select(EmergencyContact)
                    .where(EmergencyContact.user_id == current_user.id)
                    .order_by(EmergencyContact.priority_order.asc())
                )
            )
            contacts = [
                {
                    "id": c.id,
                    "name": c.name,
                    "relation": c.relation,
                    "phone_e164": c.phone_e164,
                }
                for c in rows
            ]

        if not contacts:
            return self._build_response(
                state=state,
                assistant_name=settings.assistant_name,
                avatar_provider=settings.avatar_provider,
                intent="call_family",
                action="none",
                reply_text=_msg_by_lang(
                    state.language,
                    en="No saved family contacts found yet. Sign in and add Emergency Contacts in Profiles.",
                    hi="अभी कोई पारिवारिक संपर्क सहेजा नहीं गया है। कृपया प्रोफ़ाइल में संपर्क जोड़ें।",
                    hinglish="Abhi koi saved family contact nahi mila. Profiles mein Emergency Contact jodein.",
                ),
            )

        primary = contacts[0]
        return self._build_response(
            state=state,
            assistant_name=settings.assistant_name,
            avatar_provider=settings.avatar_provider,
            intent="call_family",
            action="call_family",
            reply_text=_msg_by_lang(
                state.language,
                en=f"Ready to call {primary['name']} ({primary['relation']}). Tap the button below to dial.",
                hi=f"{primary['name']} ({primary['relation']}) को कॉल करने के लिए नीचे बटन दबाएं।",
                hinglish=f"{primary['name']} ({primary['relation']}) ko call karne ke liye neeche button dabayein.",
            ),
            contacts=contacts,
        )

    def _handle_add_family(
        self,
        *,
        db: Session,
        state: VoiceConversationState,
        text: str,
        current_user: User | None,
    ) -> dict[str, Any]:
        settings = get_settings()
        lowered = text.lower()
        rel = "other"
        if any(k in lowered for k in ("mother", "maa", "mom", "parent", "father", "papa")):
            rel = "parent"
        elif any(k in lowered for k in ("child", "beta", "beti", "son", "daughter")):
            rel = "child"
        elif any(k in lowered for k in ("wife", "husband", "spouse", "partner")):
            rel = "partner"

        age_match = re.search(r"\b(\d{1,3})\s*(?:years?|yrs?|saal)?\b", lowered)
        age = int(age_match.group(1)) if age_match and 0 <= int(age_match.group(1)) <= 120 else None
        label = (
            "Mother" if "mother" in lowered or "maa" in lowered or "mom" in lowered
            else "Father" if "father" in lowered or "papa" in lowered
            else "Family Member"
        )

        profile = FamilyProfile(
            id=str(uuid.uuid4()),
            owner_user_id=current_user.id if current_user else None,
            label=label,
            relationship_type=rel,
            age=age,
            existing_conditions=[],
            allergies=[],
        )
        db.add(profile)
        db.commit()
        state.profile_id = profile.id

        return self._build_response(
            state=state,
            assistant_name=settings.assistant_name,
            avatar_provider=settings.avatar_provider,
            intent="add_family_member",
            action="profile_created",
            reply_text=_msg_by_lang(
                state.language,
                en=f"Added {label} profile. You can now describe symptoms for {label}.",
                hi=f"{label} की प्रोफ़ाइल जुड़ गई है। अब आप उनके लक्षण बता सकते हैं।",
                hinglish=f"{label} ki profile add ho gayi hai. Ab aap unke symptoms bata sakte hain.",
            ),
            suggested_replies=["Describe symptoms", "Find doctor"],
        )
