"""LLM client factory driven by Settings."""

from __future__ import annotations

from app.core.config import Settings
from app.llm.base import LLMClient, LLMNotConfiguredError
from app.llm.gemini_client import GeminiClient
from app.llm.openai_client import OpenAIClient


def create_llm_client(settings: Settings) -> LLMClient:
    """Instantiate the configured LLM provider client."""
    provider = settings.llm_provider.lower()
    if provider == "gemini":
        return GeminiClient(
            api_key=settings.gemini_api_key,
            model_name=settings.gemini_model,
        )
    if provider == "openai":
        return OpenAIClient(
            api_key=settings.openai_api_key,
            model_name=settings.openai_model,
            base_url=settings.openai_base_url,
        )
    raise LLMNotConfiguredError(f"Unsupported LLM provider: {provider}")
