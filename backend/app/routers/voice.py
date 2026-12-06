"""Voice transcription and Sehat Saathi unified conversational assistant endpoints."""

import logging

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import User
from app.services.language_style import detect_language_style
from app.services.security import get_optional_user
from app.services.voice_conversation import VoiceConversationManager
from app.services.whisper_service import WhisperTranscriptionError, get_whisper_adapter
from app.utils.logging import get_logger, log_event
from app.utils.rate_limit import enforce_rate_limit

router = APIRouter(
    prefix="/api/voice",
    tags=["voice"],
    dependencies=[Depends(enforce_rate_limit)],
)

logger = get_logger("healthsense.voice")

MAX_AUDIO_BYTES = 10 * 1024 * 1024
ALLOWED_AUDIO_TYPES = {
    "audio/webm",
    "audio/wav",
    "audio/x-wav",
    "audio/mpeg",
    "audio/mp3",
    "audio/mp4",
    "audio/ogg",
    "application/octet-stream",
}


class VoiceTranscribeResponse(BaseModel):
    """Response from POST /api/voice/transcribe."""

    transcript: str
    backend: str
    detected_language: str = "en"


class VoiceChatRequest(BaseModel):
    """Request payload for POST /api/voice/chat."""

    transcript: str = Field(default="", max_length=2000)
    conversation_id: str | None = Field(default=None, max_length=64)
    preferred_language: str | None = Field(default=None, max_length=16)
    emergency_number: str = Field(default="112 / 108", max_length=40)
    profile_id: str | None = Field(default=None, max_length=64)
    city: str | None = Field(default=None, max_length=64)


@router.post("/transcribe", response_model=VoiceTranscribeResponse)
async def transcribe_voice(audio: UploadFile = File(...)) -> VoiceTranscribeResponse:
    """Transcribe an uploaded symptom audio clip without logging raw transcript text."""
    content_type = (audio.content_type or "audio/webm").lower().split(";")[0].strip()
    if content_type not in ALLOWED_AUDIO_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported audio format: {content_type}",
        )

    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Empty audio upload.")
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Audio file exceeds 10 MB limit.",
        )

    adapter = get_whisper_adapter()
    try:
        transcript = adapter.transcribe(
            audio_bytes=audio_bytes,
            filename=audio.filename or "symptom.webm",
            content_type=content_type,
        )
    except WhisperTranscriptionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    detected = detect_language_style(transcript)
    log_event(
        logger,
        logging.INFO,
        "voice_transcribed",
        backend=adapter.name,
        audio_bytes=len(audio_bytes),
        detected_language=detected,
    )
    return VoiceTranscribeResponse(transcript=transcript, backend=adapter.name, detected_language=detected)


@router.post("/chat")
def voice_chat_turn(
    payload: VoiceChatRequest,
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> dict:
    """Process one conversational voice turn through the unified Sehat Saathi manager."""
    manager = VoiceConversationManager()
    response = manager.handle_turn(
        db=db,
        transcript=payload.transcript,
        conversation_id=payload.conversation_id,
        preferred_language=payload.preferred_language,
        emergency_number=payload.emergency_number,
        profile_id=payload.profile_id,
        city=payload.city,
        current_user=current_user,
    )
    log_event(
        logger,
        logging.INFO,
        "voice_chat_turn",
        conversation_id=response["conversation_id"],
        intent=response["intent"],
        language=response["language"],
    )
    return response
