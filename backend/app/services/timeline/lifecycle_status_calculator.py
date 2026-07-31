from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy.orm import Session
from sqlalchemy.orm.session import object_session

from app.models import (
    ClaimStatus,
    ClaimType,
    Event,
    EventStatus,
    EvidenceGapStatus,
    EvidenceLevel,
    SourceType,
    SupportType,
)
from app.services.timeline.event_lifecycle_audit_logger import log_lifecycle_transition

POLICY_VALID_EVIDENCE_LEVELS = {
    EvidenceLevel.primary,
    EvidenceLevel.official_statement,
    EvidenceLevel.primary_record,
    EvidenceLevel.independent_report,
}
CONFIRMING_SOURCE_TYPES = {SourceType.official, SourceType.company, SourceType.government, SourceType.academic, SourceType.github}


@dataclass(slots=True)
class LifecycleResult:
    status: EventStatus
    reasons: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)


def calculate_lifecycle_status(event: Event) -> LifecycleResult:
    session = object_session(event)
    claims = list(event.claims)
    if session is not None:
        from app.models import Claim

        claims = session.query(Claim).filter(Claim.event_id == event.id).all()
    if not claims:
        if float(event.signal_score or 0) >= 65:
            return LifecycleResult(
                EventStatus.weak_signal, ["High signal exists without reviewed claims."], ["Signal alone never confirms an event."]
            )
        return LifecycleResult(EventStatus.developing, [], ["No reviewed claims are attached to this event."])

    support_claims = [claim for claim in claims if claim.status in {ClaimStatus.supported, ClaimStatus.confirmed}]
    confirmed_claims = [claim for claim in claims if claim.status == ClaimStatus.confirmed and _has_policy_valid_support(claim)]
    contradicted_claims = [claim for claim in claims if claim.status in {ClaimStatus.disputed, ClaimStatus.contradicted, ClaimStatus.false}]
    official_contradictions = [claim for claim in claims if _has_official_contradiction(claim)]
    community_claims = [claim for claim in claims if claim.claim_type == ClaimType.community_signal]
    open_gaps = [gap for claim in claims for gap in claim.evidence_gaps if gap.status == EvidenceGapStatus.open]
    resolved_gaps = [gap for claim in claims for gap in claim.evidence_gaps if gap.status == EvidenceGapStatus.resolved]

    reasons: list[str] = []
    limitations: list[str] = []
    if official_contradictions and not confirmed_claims:
        reasons.append("Official contradiction invalidates the core claim.")
        return LifecycleResult(EventStatus.debunked, reasons, limitations)
    if contradicted_claims or official_contradictions:
        reasons.append("Meaningful support and contradiction are both present.")
        return LifecycleResult(EventStatus.disputed, reasons, limitations)
    if confirmed_claims:
        reasons.append("At least one core claim has policy-valid confirming evidence.")
        if resolved_gaps and not open_gaps and event.status == EventStatus.resolved:
            reasons.append("Prior evidence gaps are resolved and the event is marked resolved.")
            return LifecycleResult(EventStatus.resolved, reasons, limitations)
        return LifecycleResult(EventStatus.confirmed, reasons, limitations)
    if support_claims:
        reasons.append("Reviewed support exists, but policy-valid confirmation is missing.")
        return LifecycleResult(EventStatus.reported, reasons, limitations)
    if len(community_claims) == len(claims) or (float(event.signal_score or 0) >= 65 and float(event.confidence_score or 0) < 45):
        reasons.append("Community signal is prominent, but confidence remains limited.")
        limitations.append("Signal alone never confirms an event.")
        return LifecycleResult(EventStatus.weak_signal, reasons, limitations)
    if open_gaps:
        reasons.append("Open EvidenceGaps keep the event developing.")
        return LifecycleResult(EventStatus.developing, reasons, limitations)
    return LifecycleResult(EventStatus.developing, reasons, limitations)


def recompute_lifecycle(db: Session, event: Event) -> LifecycleResult:
    previous = event.status
    result = calculate_lifecycle_status(event)
    event.status = result.status
    if event.confidence_score is None:
        event.confidence_score = Decimal("0")
    if event.signal_score is None:
        event.signal_score = Decimal("0")
    db.flush()
    if previous != result.status:
        log_lifecycle_transition(db, event, previous, result)
    return result


def _has_policy_valid_support(claim) -> bool:
    for evidence in claim.evidence_items:
        if evidence.support_type not in {SupportType.primary_evidence, SupportType.supports}:
            continue
        source = evidence.source
        if not source or source.source_type not in CONFIRMING_SOURCE_TYPES:
            continue
        registry = source.registry
        if registry:
            if not registry.can_confirm_facts:
                continue
            if registry.evidence_level not in POLICY_VALID_EVIDENCE_LEVELS:
                continue
        if claim.claim_type in {ClaimType.community_signal, ClaimType.opinion, ClaimType.prediction}:
            continue
        return True
    return False


def _has_official_contradiction(claim) -> bool:
    for evidence in claim.evidence_items:
        if evidence.support_type != SupportType.contradicts or not evidence.source:
            continue
        registry = evidence.source.registry
        if evidence.source.source_type in CONFIRMING_SOURCE_TYPES and (registry is None or registry.can_confirm_facts):
            return True
    return False
