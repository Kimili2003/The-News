from app.models import RawItem
from app.services.extraction.extraction_schemas import ClaimExtractionResult, ContradictionDetectionResult
from app.services.extraction.extraction_validator import validate_contradiction_result
from app.services.extraction.llm_provider import LLMProvider


def detect_contradictions(
    raw_item: RawItem,
    provider: LLMProvider,
    claims: ClaimExtractionResult,
    evidence_items: list,
    event_context: dict | None = None,
) -> ContradictionDetectionResult:
    return validate_contradiction_result(raw_item, provider.detect_contradictions(claims, evidence_items, event_context))


def contradiction_review_payload(raw_item: RawItem, claim_text: str, evidence_span: str, rationale: str | None = None) -> dict:
    return {
        "claimText": claim_text,
        "evidenceSpan": evidence_span,
        "sourceId": str(raw_item.source_id),
        "rawItemId": str(raw_item.id),
        "url": raw_item.url,
        "rationale": rationale,
        "reviewNote": "Contradiction candidates are review-only and must not automatically mark a claim false.",
    }
