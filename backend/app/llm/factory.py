"""Provider selection from environment settings.

Mock is the default and needs no key. Groq/Gemini require their env key;
a missing key raises ``LLMConfigError`` which the API layer converts to
``None`` (LLM disabled) — the app must never crash or silently switch to
another (paid) provider.
"""

import logging

from app.config import Settings, get_settings
from app.llm.base import LLMConfigError, LLMProvider
from app.llm.gemini_provider import DEFAULT_MODEL as GEMINI_DEFAULT_MODEL
from app.llm.gemini_provider import GeminiProvider
from app.llm.generic_provider import GenericProvider
from app.llm.groq_provider import DEFAULT_MODEL as GROQ_DEFAULT_MODEL
from app.llm.groq_provider import GroqProvider
from app.llm.mock import MockProvider

# Default base URL for the `local` preset (LM Studio). Override with
# LLM_BASE_URL for Ollama (http://127.0.0.1:11434/v1), vLLM
# (http://127.0.0.1:8000/v1), llama.cpp, etc.
LOCAL_DEFAULT_BASE_URL = "http://127.0.0.1:1234/v1"

logger = logging.getLogger("acme.llm")


def build_provider(settings: Settings) -> LLMProvider:
    provider = settings.llm_provider.strip().lower()
    common = {
        "timeout": settings.llm_timeout_seconds,
        "max_retries": settings.llm_max_retries,
        "backoff_base": settings.llm_backoff_base_seconds,
    }
    if provider == "mock":
        return MockProvider()
    if provider == "groq":
        api_key = settings.groq_api_key or settings.llm_api_key
        if not api_key:
            raise LLMConfigError("GROQ_API_KEY is not configured")
        return GroqProvider(api_key=api_key, model=settings.llm_model.strip() or GROQ_DEFAULT_MODEL, **common)
    if provider == "gemini":
        api_key = settings.gemini_api_key or settings.llm_api_key
        if not api_key:
            raise LLMConfigError("GEMINI_API_KEY is not configured")
        return GeminiProvider(api_key=api_key, model=settings.llm_model.strip() or GEMINI_DEFAULT_MODEL, **common)
    if provider == "local":
        # Local OpenAI-compatible server (LM Studio/Ollama/vLLM/…). Key optional.
        return GenericProvider(
            base_url=settings.llm_base_url.strip() or LOCAL_DEFAULT_BASE_URL,
            api_key=settings.llm_api_key,
            model=settings.llm_model.strip(),
            name=settings.llm_provider_name.strip() or "local",
            **common,
        )
    if provider in ("generic", "openai-compatible", "custom"):
        if not settings.llm_base_url.strip():
            raise LLMConfigError("LLM_BASE_URL is required for generic provider")
        return GenericProvider(
            base_url=settings.llm_base_url.strip(),
            api_key=settings.llm_api_key or settings.groq_api_key or settings.gemini_api_key,
            model=settings.llm_model.strip(),
            name=settings.llm_provider_name.strip() or "generic",
            **common,
        )
    raise LLMConfigError(f"unknown LLM_PROVIDER: {settings.llm_provider!r}")


def get_llm_provider_or_none() -> LLMProvider | None:
    """FastAPI dependency: the configured provider, or None if LLM is disabled."""
    try:
        return build_provider(get_settings())
    except LLMConfigError as exc:
        logger.warning("LLM disabled: %s", exc)
        return None
