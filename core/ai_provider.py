# core/ai_provider.py
"""
AI Provider Service with automatic fallback from Gemini to OpenAI.
Handles quota errors, rate limits, and provides user-friendly responses.
"""

import json
import re
from typing import Any, Dict, Optional, Type, Union
from dataclasses import dataclass
from enum import Enum

from google import genai
from google.genai import types as gemini_types
import openai

from core.config import settings, google_gemini_api_keys_from
from dependencies.logger import Logger
from core.responses import ErrorMessage
logger = Logger(name="AIProvider", level="INFO")


class AIProvider(str, Enum):
    GEMINI = "gemini"
    OPENAI = "openai"


@dataclass
class AIResponse:
    """Wrapper for AI provider responses"""
    success: bool
    data: Any = None
    provider: str = None
    error: str = None
    raw_text: str = None


# Error patterns that indicate quota or rate limit issues
QUOTA_ERROR_PATTERNS = [
    "429",
    "quota",
    "rate limit",
    "rate_limit",
    "resource exhausted",
    "resourceexhausted",
    "too many requests",
    "capacity",
    "overloaded",
]


def is_quota_error(error: Exception) -> bool:
    """Check if the error is related to quota or rate limiting"""
    error_str = str(error).lower()
    return any(pattern in error_str for pattern in QUOTA_ERROR_PATTERNS)


def should_retry_gemini_with_backup_key(error: Exception) -> bool:
    """
    True when a second Gemini API key may succeed (quota, rate limits, auth/key errors).
    """
    if is_quota_error(error):
        return True
    msg = str(error).lower()
    if "401" in msg or "403" in msg:
        return True
    markers = (
        "unauthenticated",
        "permission_denied",
        "permission denied",
        "invalid api key",
        "api key not valid",
        "api_key_invalid",
    )
    return any(m in msg for m in markers)


class AIService:
    """
    Unified AI service that handles Gemini and OpenAI with automatic fallback.
    """

    def __init__(self):
        self.gemini_client = None
        self.openai_client = None
        self._init_clients()

    def _init_clients(self):
        """Initialize AI provider clients based on available keys"""
        gemini_keys = google_gemini_api_keys_from(settings)
        if gemini_keys:
            self.gemini_client = genai.Client(api_key=gemini_keys[0])

        if settings.OPENAI_API_KEY:
            self.openai_client = openai.OpenAI(api_key=settings.OPENAI_API_KEY)

    def _get_primary_provider(self) -> AIProvider:
        """Get the configured primary provider"""
        if settings.AI_PRIMARY_PROVIDER.lower() == "openai":
            return AIProvider.OPENAI
        return AIProvider.GEMINI

    def _get_fallback_provider(self) -> Optional[AIProvider]:
        """Get the fallback provider if enabled"""
        if not settings.AI_FALLBACK_ENABLED:
            return None

        primary = self._get_primary_provider()
        if primary == AIProvider.GEMINI and settings.OPENAI_API_KEY:
            return AIProvider.OPENAI
        elif primary == AIProvider.OPENAI and google_gemini_api_keys_from(settings):
            return AIProvider.GEMINI
        return None

    def _call_gemini(
        self,
        prompt: str,
        model: str = None,
        response_schema: Type = None,
        file_bytes: bytes = None,
        file_mime_type: str = None,
        audio_bytes: bytes = None,
        audio_mime_type: str = "audio/mp3"
    ) -> AIResponse:
        """Make a call to Gemini API"""
        api_keys = google_gemini_api_keys_from(settings)
        if not api_keys:
            return AIResponse(success=False, error="Gemini API key not configured")

        model = model or settings.GEN_AI_MODEL_NAME

        contents = []

        if file_bytes and file_mime_type:
            contents.append(gemini_types.Part.from_bytes(
                data=file_bytes,
                mime_type=file_mime_type
            ))

        if audio_bytes:
            contents.append(gemini_types.Part.from_bytes(
                data=audio_bytes,
                mime_type=audio_mime_type
            ))

        contents.append(prompt)

        config = {}
        if response_schema:
            config["response_mime_type"] = "application/json"
            config["response_schema"] = response_schema

        last_error: Optional[str] = None
        for idx, api_key in enumerate(api_keys):
            client = genai.Client(api_key=api_key)
            try:
                response = client.models.generate_content(
                    model=model,
                    contents=contents,
                    config=config if config else None
                )

                if response_schema and hasattr(response, 'parsed'):
                    return AIResponse(
                        success=True,
                        data=response.parsed,
                        provider=AIProvider.GEMINI.value,
                        raw_text=getattr(response, 'text', None)
                    )

                return AIResponse(
                    success=True,
                    data=response.text,
                    provider=AIProvider.GEMINI.value,
                    raw_text=response.text
                )

            except Exception as e:
                last_error = str(e)
                logger.error(f"Gemini API error (key index {idx}): {last_error}")
                if idx + 1 < len(api_keys) and should_retry_gemini_with_backup_key(e):
                    logger.warning("Retrying Gemini with GOOGLE_API_KEY2")
                    continue
                return AIResponse(
                    success=False,
                    error=last_error,
                    provider=AIProvider.GEMINI.value
                )

        return AIResponse(
            success=False,
            error=last_error or "Gemini API call failed",
            provider=AIProvider.GEMINI.value
        )

    def _call_openai(
        self,
        prompt: str,
        model: str = None,
        response_schema: Type = None,
        system_prompt: str = None
    ) -> AIResponse:
        """Make a call to OpenAI API"""
        if not self.openai_client:
            return AIResponse(success=False, error="OpenAI API key not configured")

        model = model or settings.OPENAI_MODEL_NAME

        try:
            messages = []

            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})

            messages.append({"role": "user", "content": prompt})

            # Request JSON format if schema is provided
            response_format = None
            if response_schema:
                response_format = {"type": "json_object"}
                # Append JSON instruction to prompt if not already there
                if "json" not in prompt.lower():
                    messages[-1]["content"] += "\n\nRespond with valid JSON only."

            response = self.openai_client.chat.completions.create(
                model=model,
                messages=messages,
                response_format=response_format
            )

            content = response.choices[0].message.content

            # Parse JSON if schema was requested
            if response_schema:
                try:
                    parsed_data = json.loads(content)
                    return AIResponse(
                        success=True,
                        data=parsed_data,
                        provider=AIProvider.OPENAI.value,
                        raw_text=content
                    )
                except json.JSONDecodeError:
                    # Try to extract JSON from markdown blocks
                    cleaned = self._extract_json(content)
                    if cleaned:
                        return AIResponse(
                            success=True,
                            data=cleaned,
                            provider=AIProvider.OPENAI.value,
                            raw_text=content
                        )

            return AIResponse(
                success=True,
                data=content,
                provider=AIProvider.OPENAI.value,
                raw_text=content
            )

        except Exception as e:
            logger.error(f"OpenAI API error: {str(e)}")
            return AIResponse(
                success=False,
                error=str(e),
                provider=AIProvider.OPENAI.value
            )

    def _extract_json(self, content: str) -> Optional[dict]:
        """Extract JSON from text that may contain markdown code blocks"""
        # Remove markdown code blocks
        cleaned = re.sub(r"^```json\s*|\s*```$", "", content.strip(), flags=re.MULTILINE)

        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            # Try to find JSON in fenced blocks
            if "```" in content:
                try:
                    fenced = content.split("```")[1]
                    if fenced.lower().startswith("json"):
                        fenced = fenced.split("\n", 1)[1]
                    return json.loads(fenced)
                except Exception:
                    pass
        return None

    def generate(
        self,
        prompt: str,
        model: str = None,
        response_schema: Type = None,
        file_bytes: bytes = None,
        file_mime_type: str = None,
        audio_bytes: bytes = None,
        audio_mime_type: str = "audio/mp3",
        system_prompt: str = None
    ) -> AIResponse:
        """
        Generate content using AI with automatic fallback.

        Args:
            prompt: The text prompt
            model: Optional model name override
            response_schema: Pydantic/TypedDict schema for structured output
            file_bytes: Optional file content (PDF, etc)
            file_mime_type: MIME type of the file
            audio_bytes: Optional audio content
            audio_mime_type: MIME type of audio
            system_prompt: System prompt for OpenAI

        Returns:
            AIResponse with success status and data
        """
        primary = self._get_primary_provider()
        fallback = self._get_fallback_provider()

        # Try primary provider
        if primary == AIProvider.GEMINI:
            result = self._call_gemini(
                prompt=prompt,
                model = model or settings.GEN_AI_MODEL_NAME,
                response_schema=response_schema,
                file_bytes=file_bytes,
                file_mime_type=file_mime_type,
                audio_bytes=audio_bytes,
                audio_mime_type=audio_mime_type
            )
        else:
            result = self._call_openai(
                prompt=prompt,
                model=model,
                response_schema=response_schema,
                system_prompt=system_prompt
            )

        # If successful, return result
        if result.success:
            return result

        # Check if we should try fallback
        if fallback and is_quota_error(Exception(result.error)):
            logger.warning(
                f"{primary.value} quota error detected, falling back to {fallback.value}. "
                f"Error: {result.error}"
            )

            # Note: OpenAI doesn't support file/audio bytes directly, so we skip those
            if fallback == AIProvider.OPENAI:
                if file_bytes or audio_bytes:
                    logger.warning(
                        "File/audio content not supported in OpenAI fallback. "
                        "Returning error for this request."
                    )
                    return AIResponse(
                        success=False,
                        error=ErrorMessage.AI_UNAVAILABLE,
                        provider=primary.value
                    )

                fallback_result = self._call_openai(
                    prompt=prompt,
                    model=model,
                    response_schema=response_schema,
                    system_prompt=system_prompt
                )
            else:
                fallback_result = self._call_gemini(
                    prompt=prompt,
                    model = model or settings.GEN_AI_MODEL_NAME,
                    response_schema=response_schema,
                    file_bytes=file_bytes,
                    file_mime_type=file_mime_type,
                    audio_bytes=audio_bytes,
                    audio_mime_type=audio_mime_type
                )

            if fallback_result.success:
                logger.info(f"Fallback to {fallback.value} succeeded")
                return fallback_result

            # Both providers failed
            logger.error(
                f"Both providers failed. Primary ({primary.value}): {result.error}. "
                f"Fallback ({fallback.value}): {fallback_result.error}"
            )

        return result





# Singleton instance
_ai_service: Optional[AIService] = None


def get_ai_service() -> AIService:
    """Get or create the singleton AI service instance"""
    global _ai_service
    if _ai_service is None:
        _ai_service = AIService()
    return _ai_service
