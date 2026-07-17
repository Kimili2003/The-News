from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models import Claim, Evidence, EvidenceGap, EvidenceGapSeverity, EvidenceGapStatus, EvidenceLevel, SourceRegistry, SourceReliabilityLedger
from app.models.enums import ClaimType, SourceType, SupportType
from app.services.scoring.scoring_schemas import ConfidenceResult, clamp, score_band

COMMUNITY_SOURCE_TYPES = {SourceType.forum, SourceType.social}
PRIMARY_SOURCE_TYPES = {SourceType.official, SourceType.company, SourceType.government, SourceType.academic, SourceType.github}
DIRECT_SUPPORT_TYPES = {SupportType.supports, SupportType.primary_evidence}
NON_SUPPORT_TYPES = {SupportType.mentions, SupportType.context}


def _registry_for(evidence: Evidence) -> SourceRegistry | None:
    return evidence.source.registry if evidence.source else None


def _source_can_confirm(evidence: Evidence) -> bool:
    registry = _registry_for(evidence)
    if registry:
        return bool(registry.can_confirm_facts)
    return evidence.source.source_type in PRIMARY_SOURCE_TYPES if evidence.source else False


def _policy_valid_primary(evidence: Evidence) -> bool:
    registry = _registry_for(evidence)
    if evidence.support_type != SupportType.primary_evidence:
        return False
    if not evidence.source or evidence.source.source_type not in PRIMARY_SOURCE_TYPES:
        return False
    if registry and not registry.can_confirm_facts:
        return False
    if registry and registry.evidence_level not in {
        EvidenceLevel.primary,
        EvidenceLevel.official_statement,
        EvidenceLevel.primary_record,
        EvidenceLevel.independent_report,
    }:
        return False
    return True


def _ledger_score(db: Session, evidence: Evidence) -> float:
    if not evidence.source_id:
        return 0
    entries = db.query(SourceReliabilityLedger).filter(SourceReliabilityLedger.source_id == evidence.source_id).all()
    if not entries:
        registry = _registry_for(evidence)
        if registry:
            return float(registry.reliability_prior)
        return float(evidence.source_reliability_score or evidence.source.reliability_score or 35)
    values = []
    for entry in entries:
        values.append(
            (
                float(entry.historical_accuracy or 0) * 0.50
                + float(entry.primary_source_citation_rate or 0) * 0.30
                + (100 - float(entry.contradiction_rate or 0)) * 0.20
            )
        )
    return sum(values) / len(values)


def _root_source_id(evidence: Evidence):
    if not evidence.source:
        return evidence.source_id
    for relationship in evidence.source.source_relationships:
        if relationship.root_source_id:
            return relationship.root_source_id
    return evidence.source_id


def _independent_source_count(claim: Claim, support_items: list[Evidence]) -> int:
    if claim.independence_groups:
        return sum(1 for group in claim.independence_groups if group.independent_source_count > 0)
    return len({_root_source_id(evidence) for evidence in support_items})


def _gap_payload(gap: EvidenceGap) -> dict:
    return {
        "id": str(gap.id),
        "gapType": gap.gap_type.value,
        "description": gap.description,
        "severity": gap.severity.value,
        "status": gap.status.value,
    }


def score_claim_confidence(db: Session, claim: Claim) -> ConfidenceResult:
    evidence_items = list(claim.evidence_items)
    support_items = [item for item in evidence_items if item.support_type in DIRECT_SUPPORT_TYPES]
    secondary_items = [item for item in evidence_items if item.support_type == SupportType.secondary_report]
    contradiction_items = [item for item in evidence_items if item.support_type == SupportType.contradicts]
    non_support_items = [item for item in evidence_items if item.support_type in NON_SUPPORT_TYPES]
    open_gaps = [
        gap for gap in claim.evidence_gaps
        if gap.status == EvidenceGapStatus.open
    ]
    blocking_gaps = [gap for gap in open_gaps if gap.severity in {EvidenceGapSeverity.blocking, EvidenceGapSeverity.high}]

    reasons: list[str] = []
    limitations: list[str] = []
    evidence_gap_payloads = [_gap_payload(gap) for gap in open_gaps]

    policy_valid_primary_items = [item for item in support_items if _policy_valid_primary(item)]
    community_only = bool(evidence_items) and all(item.source and item.source.source_type in COMMUNITY_SOURCE_TYPES for item in evidence_items)
    only_mentions_or_context = bool(evidence_items) and all(item.support_type in NON_SUPPORT_TYPES for item in evidence_items)
    only_secondary_reports = bool(secondary_items) and not support_items and not contradiction_items

    if policy_valid_primary_items:
        primary_source_score = 100
        reasons.append("Policy-valid primary evidence is present.")
    elif secondary_items:
        primary_source_score = 35
        limitations.append("Secondary reports are capped unless corroborated by primary or direct independent evidence.")
    elif support_items:
        primary_source_score = 55
    else:
        primary_source_score = 0

    independent_count = _independent_source_count(claim, support_items + secondary_items)
    if policy_valid_primary_items:
        independent_source_score = 100
        reasons.append("Authoritative primary records satisfy the independence requirement for own-scope confirmation.")
    elif independent_count >= 3:
        independent_source_score = 100
    elif independent_count == 2:
        independent_source_score = 75
    elif independent_count == 1:
        independent_source_score = 45
        if len(support_items + secondary_items) > 1:
            limitations.append("Multiple reports trace to one root source, so source independence is limited.")
    else:
        independent_source_score = 0

    scored_evidence = support_items + secondary_items + contradiction_items
    source_reliability_score = (
        sum(_ledger_score(db, item) for item in scored_evidence) / len(scored_evidence)
        if scored_evidence
        else 0
    )

    if support_items:
        directness_values = []
        for item in support_items:
            directness_values.append(100 if item.support_type == SupportType.primary_evidence else 75)
        evidence_directness_score = sum(directness_values) / len(directness_values)
    elif secondary_items:
        evidence_directness_score = 35
    else:
        evidence_directness_score = 0
        if non_support_items:
            limitations.append("Mentions/context were excluded from supporting evidence.")

    dates = [item.extracted_at for item in evidence_items if item.extracted_at]
    if dates:
        newest = max(dates)
        if newest.tzinfo is None:
            newest = newest.replace(tzinfo=timezone.utc)
        days_old = max((datetime.now(timezone.utc) - newest).days, 0)
        recency_score = 100 if days_old <= 30 else 70 if days_old <= 180 else 40
    else:
        recency_score = 50
        limitations.append("Recency signal was limited because evidence timestamps are missing.")

    official_contradictions = [item for item in contradiction_items if _source_can_confirm(item)]
    contradiction_penalty = min(100, len(contradiction_items) * 35 + len(official_contradictions) * 45)
    if contradiction_items:
        reasons.append("Contradictory evidence is present and reduces confidence.")

    evidence_gap_penalty = min(100, len(open_gaps) * 20 + len(blocking_gaps) * 35)
    if open_gaps:
        limitations.append("Open EvidenceGaps reduce confidence.")
    if blocking_gaps:
        limitations.append("Open blocking EvidenceGaps cap confidence.")

    components = {
        "primarySourceScore": clamp(primary_source_score),
        "independentSourceScore": clamp(independent_source_score),
        "sourceReliabilityScore": clamp(source_reliability_score),
        "evidenceDirectnessScore": clamp(evidence_directness_score),
        "recencyScore": clamp(recency_score),
        "contradictionPenalty": clamp(contradiction_penalty),
        "evidenceGapPenalty": clamp(evidence_gap_penalty),
    }
    raw_score = (
        components["primarySourceScore"] * 0.30
        + components["independentSourceScore"] * 0.20
        + components["sourceReliabilityScore"] * 0.15
        + components["evidenceDirectnessScore"] * 0.15
        + components["recencyScore"] * 0.05
        - components["contradictionPenalty"] * 0.15
        - components["evidenceGapPenalty"] * 0.10
    )
    score = clamp(raw_score)

    if community_only:
        score = min(score, 44)
        limitations.append("Community-only evidence limits confidence; community signal is not confirmation.")
    if only_mentions_or_context:
        score = min(score, 24)
        limitations.append("Mentions and context do not count as supporting evidence.")
    if only_secondary_reports:
        score = min(score, 60)
        limitations.append("Secondary-report-only support cannot reach high confidence.")
    if blocking_gaps:
        score = min(score, 64)
    if claim.claim_type in {ClaimType.prediction, ClaimType.opinion}:
        score = min(score, 64)
        limitations.append("Prediction/opinion claims cannot become confirmed facts through scoring.")
    if official_contradictions:
        score = min(score, 49)
        limitations.append("Official contradiction prevents confirmed status.")

    return ConfidenceResult(
        score=score,
        band=score_band(score),
        components=components,
        reasons=reasons,
        limitations=list(dict.fromkeys(limitations)),
        evidence_gaps=evidence_gap_payloads,
        support_count=len(support_items) + len(secondary_items),
        contradiction_count=len(contradiction_items),
        independent_source_count=independent_count,
        has_policy_valid_primary=bool(policy_valid_primary_items),
        has_major_contradiction=bool(official_contradictions),
        only_mentions_or_context=only_mentions_or_context,
        only_secondary_reports=only_secondary_reports,
        community_only=community_only,
        has_open_blocking_gap=bool(blocking_gaps),
    )
