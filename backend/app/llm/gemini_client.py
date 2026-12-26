"""Google Gemini API client using google-genai SDK."""

from __future__ import annotations

import asyncio
import logging

from app.llm.base import LLMClient, LLMNotConfiguredError

logger = logging.getLogger(__name__)


class GeminiClient(LLMClient):
    provider_name = "gemini"

    def __init__(self, api_key: str, model_name: str = "gemini-2.5-flash") -> None:
        if not api_key or not api_key.strip():
            raise LLMNotConfiguredError(
                "GEMINI_API_KEY is not configured. Set GEMINI_API_KEY in .env or switch LLM_PROVIDER to openai."
            )
        self._api_key = api_key.strip()
        self.model_name = model_name
        from google import genai

        self._client = genai.Client(api_key=self._api_key)

    async def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        max_tokens: int = 2500,
    ) -> str:
        from google.genai import types

        def _call() -> str:
            response = self._client.models.generate_content(
                model=self.model_name,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=temperature,
                    max_output_tokens=max_tokens,
                ),
            )
            return response.text or ""

        return await asyncio.to_thread(_call)
