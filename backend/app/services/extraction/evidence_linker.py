from app.models import RawItem, SourceType, SupportType
from app.services.extraction.extraction_schemas import ClaimCandidate, EvidenceClassificationItem
from app.services.extraction.extraction_validator import ExtractionValidationError


def review_payload_for_evidence_link(raw_item: RawItem, claim: ClaimCandidate, classification: EvidenceClassificationItem) -> dict:
    if classification.supportType in {SupportType.mentions, SupportType.context}:
        support_note = "This is contextual or mention evidence and must not be treated as support."
    elif classification.supportType == SupportType.secondary_report:
        support_note = "Secondary report evidence requires corroboration before confirmation."
    else:
        support_note = "Candidate support classification requires human review."

    if raw_item.source_type in {SourceType.forum, SourceType.social} and classification.supportType in {
        SupportType.supports,
        SupportType.primary_evidence,
    }:
        raise ExtractionValidationError(
            "COMMUNITY_EVIDENCE_NOT_FACT_SUPPORT",
            "Community evidence may support signal/discussion only and cannot be direct fact support.",
            {"supportType": classification.supportType.value},
        )

    return {
        "claimText": claim.text,
        "claimType": claim.claimType.value,
        "claimStatus": claim.status.value,
        "evidenceSpan": classification.evidenceSpan,
        "supportType": classification.supportType.value,
        "sourceId": str(raw_item.source_id),
        "rawItemId": str(raw_item.id),
        "url": raw_item.url,
        "directness": classification.directness,
        "explanation": classification.explanation,
        "confidence": classification.confidence,
        "reviewNote": support_note,
    }
