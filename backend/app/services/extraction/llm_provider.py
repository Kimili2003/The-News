import logging
from typing import Protocol

from app.core.config import get_settings
from app.models import RawItem
from app.services.extraction.extraction_schemas import (
    ClaimExtractionResult,
    ContradictionDetectionResult,
    EntityExtractionResult,
    EvidenceClassificationResult,
    EvidenceSpanExtractionResult,
    SourceContext,
)


class LLMProviderUnavailable(RuntimeError):
    pass


logger = logging.getLogger(__name__)


class LLMProvider(Protocol):
    provider_name: str
    model_name: str | None

    def extract_entities(self, raw_item: RawItem, source_context: SourceContext) -> EntityExtractionResult | dict: ...

    def extract_claims(
        self,
        raw_item: RawItem,
        source_context: SourceContext,
        extracted_entities: EntityExtractionResult,
    ) -> ClaimExtractionResult | dict: ...

    def extract_evidence_spans(self, raw_item: RawItem, claims: ClaimExtractionResult) -> EvidenceSpanExtractionResult | dict: ...

    def classify_evidence_support(
        self, claim, evidence_span: str, source_context: SourceContext
    ) -> EvidenceClassificationResult | dict: ...

    def detect_contradictions(
        self,
        claims: ClaimExtractionResult,
        evidence_items: list,
        event_context: dict | None = None,
    ) -> ContradictionDetectionResult | dict: ...


class UnconfiguredLLMProvider:
    provider_name = "unconfigured"
    model_name = None

    def _raise(self) -> None:
        raise LLMProviderUnavailable("No LLMProvider is configured. Step 6 tests must inject a mocked provider.")

    def extract_entities(self, raw_item: RawItem, source_context: SourceContext) -> EntityExtractionResult:
        self._raise()

    def extract_claims(
        self, raw_item: RawItem, source_context: SourceContext, extracted_entities: EntityExtractionResult
    ) -> ClaimExtractionResult:
        self._raise()

    def extract_evidence_spans(self, raw_item: RawItem, claims: ClaimExtractionResult) -> EvidenceSpanExtractionResult:
        self._raise()

    def classify_evidence_support(self, claim, evidence_span: str, source_context: SourceContext) -> EvidenceClassificationResult:
        self._raise()

    def detect_contradictions(
        self, claims: ClaimExtractionResult, evidence_items: list, event_context: dict | None = None
    ) -> ContradictionDetectionResult:
        self._raise()


_default_provider: LLMProvider | None = None


def get_default_provider() -> LLMProvider:
    global _default_provider
    if _default_provider is None:
        from app.services.extraction.heuristic_llm_provider import HeuristicLLMProvider

        settings = get_settings()
        try:
            if settings.llm_provider == "heuristic":
                _default_provider = HeuristicLLMProvider()
            elif settings.llm_provider == "anthropic":
                if not settings.anthropic_api_key:
                    raise LLMProviderUnavailable("LLM_PROVIDER=anthropic requires ANTHROPIC_API_KEY.")
                from app.services.extraction.api_llm_provider import AnthropicLLMProvider

                _default_provider = AnthropicLLMProvider(
                    api_key=settings.anthropic_api_key,
                    model=settings.llm_model,
                    timeout_seconds=settings.llm_request_timeout_seconds,
                    max_retries=settings.llm_max_retries,
                )
            elif settings.llm_provider == "openai":
                if not settings.openai_api_key:
                    raise LLMProviderUnavailable("LLM_PROVIDER=openai requires OPENAI_API_KEY.")
                from app.services.extraction.api_llm_provider import OpenAILLMProvider

                _default_provider = OpenAILLMProvider(
                    api_key=settings.openai_api_key,
                    model=settings.llm_model,
                    timeout_seconds=settings.llm_request_timeout_seconds,
                    max_retries=settings.llm_max_retries,
                )
            else:
                raise LLMProviderUnavailable(f"Unsupported LLM_PROVIDER: {settings.llm_provider}")
        except LLMProviderUnavailable:
            raise
        except (ImportError, RuntimeError, ValueError) as exc:
            logger.error(
                "Configured LLM provider %s is unavailable: %s",
                settings.llm_provider,
                exc,
            )
            raise LLMProviderUnavailable(f"Configured {settings.llm_provider} provider is unavailable.") from exc
    return _default_provider


def set_default_provider(provider: LLMProvider) -> None:
    global _default_provider
    _default_provider = provider


def reset_default_provider() -> None:
    """Clear the cached provider so configuration is resolved again."""
    global _default_provider
    _default_provider = None
