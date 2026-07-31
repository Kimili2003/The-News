from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import Claim, ClaimEntity, Entity, Event, Evidence, SupportType
from app.models.enums import ClaimStatus, ClaimType, EvidenceLevel, SourceType
from app.services.ask.ask_schemas import AskFilters
from app.services.data_origin_guard import evidence_lineage_allowed, query_without_dev_origins

PRIMARY_LEVELS = {EvidenceLevel.primary, EvidenceLevel.official_statement, EvidenceLevel.primary_record}
COMMUNITY_SOURCE_TYPES = {SourceType.forum, SourceType.social}
DISPUTED_STATUSES = {ClaimStatus.disputed, ClaimStatus.contradicted, ClaimStatus.false}


@dataclass(frozen=True)
class RetrievalFilters:
    source_types: tuple[SourceType, ...]
    evidence_levels: tuple[EvidenceLevel, ...]
    claim_status: tuple[ClaimStatus, ...]
    claim_types: tuple[ClaimType, ...]
    entity: str | None
    event_id: UUID | None
    claim_id: UUID | None
    source_id: UUID | None
    watchlist_id: UUID | None
    watchlist_event_ids: tuple[UUID, ...]
    watchlist_claim_ids: tuple[UUID, ...]
    date_from: object | None
    date_to: object | None
    min_confidence: float | None
    min_signal: float | None
    include_community_signals: bool
    include_disputed: bool
    require_primary_evidence: bool
    require_independent_sources: bool


def build_filters(filters: AskFilters | None) -> RetrievalFilters:
    filters = filters or AskFilters()
    return RetrievalFilters(
        source_types=tuple(filters.sourceTypes),
        evidence_levels=tuple(filters.evidenceLevels),
        claim_status=tuple(filters.claimStatus),
        claim_types=tuple(filters.claimTypes),
        entity=filters.entity,
        event_id=filters.eventId,
        claim_id=filters.claimId,
        source_id=filters.sourceId,
        watchlist_id=filters.watchlistId,
        watchlist_event_ids=(),
        watchlist_claim_ids=(),
        date_from=filters.dateFrom,
        date_to=filters.dateTo,
        min_confidence=filters.minConfidence,
        min_signal=filters.minSignal,
        include_community_signals=filters.includeCommunitySignals,
        include_disputed=filters.includeDisputed,
        require_primary_evidence=filters.requirePrimaryEvidence,
        require_independent_sources=filters.requireIndependentSources,
    )


def claim_ids_for_filters(db: Session, filters: RetrievalFilters) -> list[UUID]:
    query = db.query(Claim.id).join(Event, Event.id == Claim.event_id)
    query = query_without_dev_origins(query, Claim)
    query = query_without_dev_origins(query, Event)
    if filters.claim_id:
        query = query.filter(Claim.id == filters.claim_id)
    if filters.event_id:
        query = query.filter(Claim.event_id == filters.event_id)
    if filters.watchlist_claim_ids:
        query = query.filter(Claim.id.in_(filters.watchlist_claim_ids))
    if filters.watchlist_event_ids:
        query = query.filter(Claim.event_id.in_(filters.watchlist_event_ids))
    if filters.watchlist_id and not filters.watchlist_claim_ids and not filters.watchlist_event_ids:
        query = query.filter(Claim.id.in_([]))
    if filters.claim_status:
        query = query.filter(Claim.status.in_(filters.claim_status))
    if filters.claim_types:
        query = query.filter(Claim.claim_type.in_(filters.claim_types))
    if filters.min_confidence is not None:
        query = query.filter(Claim.confidence_score >= filters.min_confidence)
    if filters.min_signal is not None:
        query = query.filter(Event.signal_score >= filters.min_signal)
    if not filters.include_community_signals:
        query = query.filter(Claim.claim_type != ClaimType.community_signal)
    if not filters.include_disputed:
        query = query.filter(~Claim.status.in_(DISPUTED_STATUSES))
    if filters.entity:
        needle = f"%{filters.entity.lower()}%"
        query = query.join(ClaimEntity, ClaimEntity.claim_id == Claim.id).join(Entity, Entity.id == ClaimEntity.entity_id)
        query = query.filter(func.lower(Entity.name).like(needle))
    return [row[0] for row in query.distinct().all()]


def evidence_passes_filters(db: Session, evidence: Evidence, filters: RetrievalFilters) -> bool:
    claim = evidence.claim
    source = evidence.source
    registry = source.registry
    event = claim.event
    if not evidence_lineage_allowed(evidence):
        return False
    if filters.claim_id and claim.id != filters.claim_id:
        return False
    if filters.event_id and claim.event_id != filters.event_id:
        return False
    if filters.source_id and source.id != filters.source_id:
        return False
    if filters.watchlist_claim_ids and claim.id not in filters.watchlist_claim_ids:
        return False
    if filters.watchlist_event_ids and claim.event_id not in filters.watchlist_event_ids:
        return False
    if filters.watchlist_id and not filters.watchlist_claim_ids and not filters.watchlist_event_ids:
        return False
    if filters.source_types and source.source_type not in filters.source_types:
        return False
    if filters.evidence_levels and (registry is None or registry.evidence_level not in filters.evidence_levels):
        return False
    if filters.claim_status and claim.status not in filters.claim_status:
        return False
    if filters.claim_types and claim.claim_type not in filters.claim_types:
        return False
    if filters.min_confidence is not None and float(claim.confidence_score) < filters.min_confidence:
        return False
    if filters.min_signal is not None and float(event.signal_score) < filters.min_signal:
        return False
    if filters.date_from and evidence.extracted_at < filters.date_from:
        return False
    if filters.date_to and evidence.extracted_at > filters.date_to:
        return False
    if not filters.include_community_signals and (
        claim.claim_type == ClaimType.community_signal or source.source_type in COMMUNITY_SOURCE_TYPES
    ):
        return False
    if not filters.include_disputed and claim.status in DISPUTED_STATUSES:
        return False
    if filters.require_primary_evidence and not is_primary_evidence(evidence):
        return False
    if filters.entity and not claim_matches_entity(claim, filters.entity):
        return False
    if filters.require_independent_sources and independent_source_count(db, claim.id) < 2:
        return False
    return True


def is_primary_evidence(evidence: Evidence) -> bool:
    registry = evidence.source.registry
    return evidence.support_type == SupportType.primary_evidence or bool(registry and registry.evidence_level in PRIMARY_LEVELS)


def source_policy_allows_support(
    db: Session,
    evidence: Evidence,
) -> tuple[bool, str | None]:
    registry = evidence.source.registry
    if registry is None:
        return False, "Source has no registry policy."
    if evidence.support_type == SupportType.primary_evidence:
        return (registry.can_confirm_facts, None if registry.can_confirm_facts else "Source policy cannot confirm facts.")
    if evidence.support_type == SupportType.supports and registry.can_confirm_facts and not registry.requires_corroboration:
        return True, None
    if evidence.support_type == SupportType.supports and registry.can_confirm_facts:
        if independent_source_count(db, evidence.claim_id) >= 2:
            return True, "Source policy requires corroboration; the independent-source threshold was met."
        return False, "Source policy requires corroboration, but fewer than two independent sources are available."
    return False, "Source policy does not allow this evidence to confirm facts."


def claim_matches_entity(claim: Claim, entity_name: str) -> bool:
    needle = entity_name.lower()
    return any(needle in link.entity.name.lower() for link in claim.claim_entities)


def independent_source_count(db: Session, claim_id: UUID) -> int:
    """Count independent roots from current source relationships.

    Stored independence groups remain useful reporting snapshots, but access
    control and citation validation must not trust a stale snapshot after a
    source relationship changes.
    """
    from app.services.source_intelligence_service import _root_for_source

    source_ids = {source_id for (source_id,) in (db.query(Evidence.source_id).filter(Evidence.claim_id == claim_id).distinct().all())}
    roots_with_independent_support: set[UUID] = set()
    for source_id in source_ids:
        root_id, independent, _ = _root_for_source(db, source_id)
        if independent:
            roots_with_independent_support.add(root_id)
    return len(roots_with_independent_support)
