"""Provider-agnostic LLM wrapper supporting Gemini, OpenAI, Anthropic, and smart local Mock."""

import json
import re
from abc import ABC, abstractmethod
from typing import Any

import httpx

from app.config import get_settings
from app.services.clinical_engine import ClinicalKnowledgeEngine


class LLMProviderError(RuntimeError):
    """Raised when an external LLM provider fails or returns invalid output."""


class BaseLLMClient(ABC):
    """Abstract interface for symptom extraction, follow-ups, and clinical reasoning."""

    @abstractmethod
    def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        """Generate a strict JSON object from the provider."""


class GeminiLLMClient(BaseLLMClient):
    """Google Gemini REST API adapter."""

    def __init__(self, api_key: str, model: str = "gemini-2.5-flash") -> None:
        self.api_key = api_key
        self.model = model

    def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        if not self.api_key:
            raise LLMProviderError("GEMINI_API_KEY is not configured.")
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent?key={self.api_key}"
        )
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.2,
                "responseMimeType": "application/json",
            },
        }
        with httpx.Client(timeout=20.0) as client:
            response = client.post(url, json=payload)
        if response.status_code >= 400:
            raise LLMProviderError(f"Gemini API error ({response.status_code}).")
        data = response.json()
        try:
            text = data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMProviderError("Unexpected Gemini response format.") from exc
        return _parse_json_object(text)


class OpenAILLMClient(BaseLLMClient):
    """OpenAI Chat Completions REST API adapter."""

    def __init__(self, api_key: str, model: str = "gpt-4o-mini") -> None:
        self.api_key = api_key
        self.model = model

    def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        if not self.api_key:
            raise LLMProviderError("OPENAI_API_KEY is not configured.")
        url = "https://api.openai.com/v1/chat/completions"
        headers = {"Authorization": f"Bearer {self.api_key}"}
        payload = {
            "model": self.model,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        with httpx.Client(timeout=20.0) as client:
            response = client.post(url, headers=headers, json=payload)
        if response.status_code >= 400:
            raise LLMProviderError(f"OpenAI API error ({response.status_code}).")
        data = response.json()
        try:
            text = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMProviderError("Unexpected OpenAI response format.") from exc
        return _parse_json_object(text)


class AnthropicLLMClient(BaseLLMClient):
    """Anthropic Messages REST API adapter."""

    def __init__(self, api_key: str, model: str = "claude-3-5-haiku-latest") -> None:
        self.api_key = api_key
        self.model = model

    def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        if not self.api_key:
            raise LLMProviderError("ANTHROPIC_API_KEY is not configured.")
        url = "https://api.anthropic.com/v1/messages"
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        payload = {
            "model": self.model,
            "max_tokens": 1024,
            "temperature": 0.2,
            "system": f"{system_prompt}\nRespond ONLY with valid JSON.",
            "messages": [{"role": "user", "content": user_prompt}],
        }
        with httpx.Client(timeout=20.0) as client:
            response = client.post(url, headers=headers, json=payload)
        if response.status_code >= 400:
            raise LLMProviderError(f"Anthropic API error ({response.status_code}).")
        data = response.json()
        try:
            text = data["content"][0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMProviderError("Unexpected Anthropic response format.") from exc
        return _parse_json_object(text)


class MockLLMClient(BaseLLMClient):
    """Deterministic clinical-domain mock LLM backed by ClinicalKnowledgeEngine."""

    def __init__(self) -> None:
        self.engine = ClinicalKnowledgeEngine()

    def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        prompt_lower = system_prompt.lower()
        if "follow-up question" in prompt_lower:
            data = json.loads(user_prompt)
            return {"questions": self.engine.select_followups(data)}
        if "triage reasoning" in prompt_lower:
            data = json.loads(user_prompt)
            return self.engine.score_conditions(
                symptoms=[str(s) for s in data.get("symptoms", [])],
                answers=data.get("answers", {}),
                body_part=data.get("body_part"),
            )
        return self.engine.extract(user_prompt)


def _parse_json_object(raw_text: str) -> dict[str, Any]:
    """Parse JSON even if wrapped in markdown code fences."""
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise LLMProviderError("LLM response was not valid JSON.") from exc
    if not isinstance(parsed, dict):
        raise LLMProviderError("LLM JSON response must be an object.")
    return parsed


def get_llm_client() -> BaseLLMClient:
    """Instantiate configured LLM client, falling back to MockLLMClient if key is missing."""
    settings = get_settings()
    provider = settings.llm_provider
    if provider == "gemini" and settings.gemini_api_key:
        return GeminiLLMClient(api_key=settings.gemini_api_key, model=settings.llm_model)
    if provider == "openai" and settings.openai_api_key:
        return OpenAILLMClient(api_key=settings.openai_api_key, model=settings.llm_model)
    if provider == "anthropic" and settings.anthropic_api_key:
        return AnthropicLLMClient(api_key=settings.anthropic_api_key, model=settings.llm_model)
    return MockLLMClient()
