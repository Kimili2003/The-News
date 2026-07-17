"""Runtime settings — currently focused on swapping the active LLM provider.

The API key is held in memory only. It is never written to disk and never
echoed back to the client. A simple GET endpoint reveals the active provider
name and whether a key is configured.

POST body::

    {"provider": "anthropic" | "openai" | "heuristic", "apiKey": "...", "model": "optional model id"}

If ``provider`` is ``heuristic`` the key/model fields are ignored.
"""
from __future__ import annotations

import logging
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.services.extraction.llm_provider import (
    LLMProvider,
    get_default_provider,
    reset_default_provider,
    set_default_provider,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/settings", tags=["settings"])


class LLMProviderConfig(BaseModel):
    provider: Literal["anthropic", "openai", "heuristic"]
    apiKey: str | None = Field(default=None, min_length=8)
    model: str | None = None


@router.get("/llm-provider")
def get_llm_provider_config() -> dict:
    provider: LLMProvider = get_default_provider()
    return {
        "provider": getattr(provider, "provider_name", "unknown"),
        "model": getattr(provider, "model_name", None),
        "anthropicSdkAvailable": _anthropic_available(),
        "openaiSdkAvailable": _openai_available(),
    }


@router.post("/llm-provider")
def set_llm_provider_config(payload: LLMProviderConfig) -> dict:
    if payload.provider == "heuristic":
        reset_default_provider()
        return {"provider": "heuristic_quote_only", "model": None, "message": "Provider reset to heuristic fallback."}

    if not payload.apiKey:
        return _err("API key required for this provider.", 400)

    if payload.provider == "anthropic":
        if not _anthropic_available():
            return _err("anthropic SDK is not installed in this backend.", 503)
        from app.services.extraction.api_llm_provider import AnthropicLLMProvider
        try:
            provider = AnthropicLLMProvider(api_key=payload.apiKey, model=payload.model)
        except Exception as exc:  # noqa: BLE001
            logger.warning("AnthropicLLMProvider init failed: %s", exc)
            return _err(f"Anthropic init failed: {exc}", 502)
        set_default_provider(provider)
        return {"provider": provider.provider_name, "model": provider.model_name, "message": "Anthropic provider active."}

    if payload.provider == "openai":
        if not _openai_available():
            return _err("openai SDK is not installed in this backend.", 503)
        from app.services.extraction.api_llm_provider import OpenAILLMProvider
        try:
            provider = OpenAILLMProvider(api_key=payload.apiKey, model=payload.model)
        except Exception as exc:  # noqa: BLE001
            logger.warning("OpenAILLMProvider init failed: %s", exc)
            return _err(f"OpenAI init failed: {exc}", 502)
        set_default_provider(provider)
        return {"provider": provider.provider_name, "model": provider.model_name, "message": "OpenAI provider active."}

    return _err(f"unknown provider {payload.provider}", 400)


def _err(message: str, status: int) -> dict:
    from fastapi import HTTPException
    raise HTTPException(status_code=status, detail={"error": {"code": "LLM_PROVIDER_ERROR", "message": message, "details": {}}})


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
