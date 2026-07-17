from app.models import RawItem
from app.services.extraction.extraction_schemas import ClaimExtractionResult, EvidenceSpanExtractionResult
from app.services.extraction.extraction_validator import validate_evidence_span_result
from app.services.extraction.llm_provider import LLMProvider


def extract_evidence_spans(raw_item: RawItem, provider: LLMProvider, claims: ClaimExtractionResult) -> EvidenceSpanExtractionResult:
    return validate_evidence_span_result(raw_item, provider.extract_evidence_spans(raw_item, claims))
