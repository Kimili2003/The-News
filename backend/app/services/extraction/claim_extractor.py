from app.models import ClaimStatus, ClaimType, RawItem, SourceType
from app.services import source_intelligence_service
from app.services.extraction.extraction_schemas import ClaimCandidate, ClaimExtractionResult, EntityExtractionResult, SourceContext
from app.services.extraction.extraction_validator import validate_claim_result
from app.services.extraction.llm_provider import LLMProvider


def _claim_context(candidate: ClaimCandidate) -> dict:
    return {"domain": candidate.domain, "subject": candidate.subject}


def _apply_source_policy(raw_item: RawItem, candidate: ClaimCandidate) -> ClaimCandidate:
    source = raw_item.source
    claim_type = candidate.claimType
    status = candidate.status

    if raw_item.source_type in {SourceType.forum, SourceType.social}:
        if claim_type == ClaimType.verified_fact or status == ClaimStatus.confirmed:
            claim_type = ClaimType.community_signal
            status = ClaimStatus.unverified

    if raw_item.source_type == SourceType.news and claim_type == ClaimType.verified_fact:
        claim_type = ClaimType.reported_claim
        status = ClaimStatus.unverified if status == ClaimStatus.confirmed else status

    if claim_type in {ClaimType.opinion, ClaimType.prediction, ClaimType.inference} and status == ClaimStatus.confirmed:
        status = ClaimStatus.unverified

    max_status = source_intelligence_service.get_max_claim_status_allowed(source, _claim_context(candidate))
    status = source_intelligence_service.min_claim_status(status, max_status)
    if claim_type == ClaimType.verified_fact and status != ClaimStatus.confirmed:
        claim_type = ClaimType.reported_claim

    entity_names = candidate.entityNames or candidate.entities
    return candidate.model_copy(update={"claimType": claim_type, "status": status, "entityNames": entity_names, "entities": entity_names})


def extract_claims(
    raw_item: RawItem, provider: LLMProvider, source_context: SourceContext, entities: EntityExtractionResult
) -> ClaimExtractionResult:
    result = validate_claim_result(raw_item, provider.extract_claims(raw_item, source_context, entities))
    constrained = [_apply_source_policy(raw_item, claim) for claim in result.claims]
    return ClaimExtractionResult(claims=constrained)
