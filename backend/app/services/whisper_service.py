"""Configurable Whisper transcription adapter (local faster-whisper, OpenAI API, or mock)."""

from __future__ import annotations

import tempfile
from abc import ABC, abstractmethod
from pathlib import Path

import httpx

from app.config import get_settings


class WhisperTranscriptionError(RuntimeError):
    """Raised when audio transcription fails or input is invalid."""


class BaseWhisperAdapter(ABC):
    """Abstract voice transcription backend."""

    name: str = "base"

    @abstractmethod
    def transcribe(self, audio_bytes: bytes, filename: str, content_type: str) -> str:
        """Transcribe audio bytes into text."""


class FasterWhisperAdapter(BaseWhisperAdapter):
    """Local offline transcription using faster-whisper when installed."""

    name = "faster_whisper"

    def __init__(self, model_size: str = "base") -> None:
        self.model_size = model_size

    def transcribe(self, audio_bytes: bytes, filename: str, content_type: str) -> str:
        try:
            from faster_whisper import WhisperModel  # type: ignore[import-not-found]
        except ImportError as exc:
            raise WhisperTranscriptionError(
                "faster-whisper is not installed. Switch WHISPER_BACKEND to openai_api or install faster-whisper."
            ) from exc

        suffix = Path(filename).suffix or ".webm"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=True) as tmp:
            tmp.write(audio_bytes)
            tmp.flush()
            model = WhisperModel(self.model_size, device="cpu", compute_type="int8")
            segments, _info = model.transcribe(tmp.name)
            return " ".join(seg.text.strip() for seg in segments).strip()


class OpenAIWhisperAdapter(BaseWhisperAdapter):
    """Cloud transcription via OpenAI Audio Transcriptions API."""

    name = "openai_api"

    def __init__(self, api_key: str, model: str = "whisper-1") -> None:
        self.api_key = api_key
        self.model = model

    def transcribe(self, audio_bytes: bytes, filename: str, content_type: str) -> str:
        if not self.api_key:
            raise WhisperTranscriptionError("OPENAI_API_KEY is required for openai_api Whisper backend.")
        files = {"file": (filename or "symptom.webm", audio_bytes, content_type or "audio/webm")}
        data = {"model": self.model}
        headers = {"Authorization": f"Bearer {self.api_key}"}
        with httpx.Client(timeout=30.0) as client:
            res = client.post(
                "https://api.openai.com/v1/audio/transcriptions",
                headers=headers,
                data=data,
                files=files,
            )
        if res.status_code >= 400:
            raise WhisperTranscriptionError(f"OpenAI Whisper API error ({res.status_code}).")
        return str(res.json().get("text", "")).strip()


class MockWhisperAdapter(BaseWhisperAdapter):
    """Deterministic mock transcriber for local development and tests."""

    name = "mock"

    def transcribe(self, audio_bytes: bytes, filename: str, content_type: str) -> str:
        if len(audio_bytes) == 0:
            raise WhisperTranscriptionError("Audio recording was empty.")
        return "Mild fever and cough for 2 days"


def get_whisper_adapter() -> BaseWhisperAdapter:
    """Instantiate configured Whisper transcription backend."""
    settings = get_settings()
    if settings.whisper_backend == "faster_whisper":
        return FasterWhisperAdapter(model_size=settings.whisper_model)
    if settings.whisper_backend == "openai_api":
        return OpenAIWhisperAdapter(api_key=settings.openai_api_key)
    return MockWhisperAdapter()
