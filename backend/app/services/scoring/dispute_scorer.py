from app.models import Claim
from app.models.enums import ClaimStatus, ClaimType
from app.services.scoring.scoring_schemas import ConfidenceResult, DisputeResult


def calculate_claim_status(claim: Claim, confidence: ConfidenceResult) -> DisputeResult:
    reasons: list[str] = []
    limitations: list[str] = []

    if confidence.support_count > 0 and confidence.contradiction_count > 0:
        if confidence.has_major_contradiction and confidence.score < 35 and confidence.support_count <= 1:
            reasons.append("Strong policy-valid contradiction exists while support is weak.")
            return DisputeResult(status=ClaimStatus.false, reasons=reasons, limitations=limitations)
        reasons.append("Meaningful support and contradiction both exist.")
        return DisputeResult(status=ClaimStatus.disputed, reasons=reasons, limitations=limitations)

    if confidence.contradiction_count > 0:
        if confidence.has_major_contradiction:
            reasons.append("Strong policy-valid contradiction exists.")
            return DisputeResult(status=ClaimStatus.contradicted, reasons=reasons, limitations=limitations)
        reasons.append("Contradictory evidence exists without enough support.")
        return DisputeResult(status=ClaimStatus.unclear, reasons=reasons, limitations=limitations)

    if claim.claim_type in {ClaimType.prediction, ClaimType.opinion}:
        limitations.append("Prediction/opinion claims cannot be confirmed facts.")
        return DisputeResult(
            status=ClaimStatus.supported if confidence.support_count and confidence.score >= 45 else ClaimStatus.unverified,
            reasons=reasons,
            limitations=limitations,
        )

    if confidence.community_only:
        limitations.append("Community-only evidence cannot confirm a fact.")
        return DisputeResult(status=ClaimStatus.unverified, reasons=reasons, limitations=limitations)

    if confidence.only_mentions_or_context:
        limitations.append("Mentions/context do not count as support.")
        return DisputeResult(status=ClaimStatus.unverified, reasons=reasons, limitations=limitations)

    if confidence.score >= 85 and confidence.has_policy_valid_primary and not confidence.has_open_blocking_gap:
        reasons.append("Confirmed requires policy-valid primary support and no major contradiction.")
        return DisputeResult(status=ClaimStatus.confirmed, reasons=reasons, limitations=limitations)

    if confidence.support_count > 0 and confidence.score >= 45:
        reasons.append("Evidence supports the claim but confirmation threshold is not met.")
        return DisputeResult(status=ClaimStatus.supported, reasons=reasons, limitations=limitations)

    if confidence.support_count == 0 and confidence.contradiction_count == 0 and claim.evidence_items:
        limitations.append("Stored evidence is mentions/context only or otherwise ambiguous.")
        return DisputeResult(status=ClaimStatus.unclear, reasons=reasons, limitations=limitations)

    return DisputeResult(status=ClaimStatus.unverified, reasons=reasons, limitations=limitations)
