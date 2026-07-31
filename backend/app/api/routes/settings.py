"""Read-only runtime capability information.

Provider credentials are configured through backend environment variables.
The API intentionally has no endpoint that accepts or replaces secrets.
"""

from fastapi import APIRouter

from app.core.config import get_settings
from app.services.extraction.llm_provider import (
    LLMProvider,
    LLMProviderUnavailable,
    get_default_provider,
)

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("/llm-provider")
def get_llm_provider_config() -> dict:
    settings = get_settings()
    provider: LLMProvider | None = None
    configuration_error: str | None = None
    try:
        provider = get_default_provider()
    except LLMProviderUnavailable:
        configuration_error = "The requested provider is not ready. Check backend configuration and logs."
    active_provider = getattr(provider, "provider_name", None)
    return {
        "requestedProvider": settings.llm_provider,
        "provider": active_provider or "unavailable",
        "model": getattr(provider, "model_name", None) or settings.llm_model,
        "ready": provider is not None,
        "configuredFromEnvironment": (settings.llm_provider in {"anthropic", "openai"} and active_provider == settings.llm_provider),
        "configurationError": configuration_error,
        "anthropicSdkAvailable": _anthropic_available(),
        "openaiSdkAvailable": _openai_available(),
    }


def _anthropic_available() -> bool:
    try:
        import anthropic  # noqa: F401

        return True
    except ImportError:
        return False


def _openai_available() -> bool:
    try:
        import openai  # noqa: F401

        return True
    except ImportError:
        return False
