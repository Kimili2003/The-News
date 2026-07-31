from app.models import RawItem
from app.services.extraction.extraction_schemas import ClaimCandidate, EvidenceClassificationItem, SourceContext
from app.services.extraction.extraction_validator import validate_evidence_classification
from app.services.extraction.llm_provider import LLMProvider


def classify_support(
    raw_item: RawItem, provider: LLMProvider, claim: ClaimCandidate, evidence_span: str, source_context: SourceContext
) -> EvidenceClassificationItem:
    result = validate_evidence_classification(raw_item, provider.classify_evidence_support(claim, evidence_span, source_context))
    for item in result.items:
        if item.claimText == claim.text and item.evidenceSpan == evidence_span:
            return item
    return result.items[0]
