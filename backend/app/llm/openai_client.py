"""OpenAI (and OpenAI-compatible) API client."""

from __future__ import annotations

import logging

from app.llm.base import LLMClient, LLMNotConfiguredError

logger = logging.getLogger(__name__)


class OpenAIClient(LLMClient):
    provider_name = "openai"

    def __init__(
        self,
        api_key: str,
        model_name: str = "gpt-4o-mini",
        base_url: str = "",
    ) -> None:
        if not api_key or not api_key.strip():
            raise LLMNotConfiguredError(
                "OPENAI_API_KEY is not configured. Set OPENAI_API_KEY in .env or switch LLM_PROVIDER to gemini."
            )
        self.model_name = model_name
        from openai import AsyncOpenAI

        kwargs: dict = {"api_key": api_key.strip()}
        if base_url.strip():
            kwargs["base_url"] = base_url.strip()
        self._client = AsyncOpenAI(**kwargs)

    async def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        max_tokens: int = 2500,
    ) -> str:
        response = await self._client.chat.completions.create(
            model=self.model_name,
            temperature=temperature,
            max_tokens=max_tokens,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        return response.choices[0].message.content or ""
