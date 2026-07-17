from typing import Protocol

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

    def classify_evidence_support(self, claim, evidence_span: str, source_context: SourceContext) -> EvidenceClassificationResult | dict: ...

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

    def extract_claims(self, raw_item: RawItem, source_context: SourceContext, extracted_entities: EntityExtractionResult) -> ClaimExtractionResult:
        self._raise()

    def extract_evidence_spans(self, raw_item: RawItem, claims: ClaimExtractionResult) -> EvidenceSpanExtractionResult:
        self._raise()

    def classify_evidence_support(self, claim, evidence_span: str, source_context: SourceContext) -> EvidenceClassificationResult:
        self._raise()

    def detect_contradictions(self, claims: ClaimExtractionResult, evidence_items: list, event_context: dict | None = None) -> ContradictionDetectionResult:
        self._raise()


_default_provider: LLMProvider | None = None


def get_default_provider() -> LLMProvider:
    global _default_provider
    if _default_provider is None:
        # Lazy import to avoid a circular dependency at module load.
        from app.services.extraction.heuristic_llm_provider import HeuristicLLMProvider
        _default_provider = HeuristicLLMProvider()
    return _default_provider


def set_default_provider(provider: LLMProvider) -> None:
    global _default_provider
    _default_provider = provider


def reset_default_provider() -> None:
    """Reset to the heuristic fallback. Used by tests."""
    global _default_provider
    _default_provider = None
