from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.api.errors import api_error
from app.models import (
    Claim,
    ClusteringRun,
    ClusteringRunStep,
    DataOrigin,
    Entity,
    Event,
    EventCandidate,
    EventCandidateItem,
    EventCandidateReviewStatus,
    EventEntity,
    EventItem,
    EventStatus,
    Evidence,
    EvidenceLevel,
    PipelineRunStatus,
    PipelineStepStatus,
    RawItem,
    RawItemReviewStatus,
    SourceType,
    SupportType,
)
from app.services.clustering.claim_clusterer import cluster_claim_similarity
from app.services.clustering.entity_overlap_matcher import BROAD_ENTITY_TYPES
from app.services.clustering.event_merge_guard import evaluate_candidate_merge_into_event, evaluate_candidate_subjects
from app.services.clustering.raw_item_clusterer import (
    COMMUNITY_SOURCE_TYPES,
    ClusterSubject,
    cluster_window,
    decimal_score,
    group_subjects,
    pair_scores,
    root_source_id,
    source_diversity_score,
    source_independence_score,
)
from app.services.timeline.lifecycle_status_calculator import recompute_lifecycle
from app.services.timeline.timeline_builder import rebuild_event_timeline


def candidate_or_404(db: Session, candidate_id: UUID) -> EventCandidate:
    candidate = db.get(EventCandidate, candidate_id)
    if candidate is None:
        raise api_error(404, "EVENT_CANDIDATE_NOT_FOUND", "Event candidate was not found.", {"eventCandidateId": str(candidate_id)})
    return candidate


def create_clustering_run(db: Session, metadata: dict | None = None) -> ClusteringRun:
    now = datetime.utcnow()
    run = ClusteringRun(status=PipelineRunStatus.running, started_at=now, clustering_metadata=metadata or {})
    db.add(run)
    db.flush()
    return run


def add_run_step(
    db: Session,
    run: ClusteringRun,
    *,
    step_name: str,
    status: PipelineStepStatus = PipelineStepStatus.succeeded,
    items_processed: int = 0,
    error_message: str | None = None,
    metadata: dict | None = None,
) -> ClusteringRunStep:
    now = datetime.utcnow()
    step = ClusteringRunStep(
        clustering_run_id=run.id,
        step_name=step_name,
        status=status,
        started_at=now,
        finished_at=now,
        items_processed=items_processed,
        error_message=error_message,
        step_metadata=metadata or {},
    )
    db.add(step)
    db.flush()
    return step


def finish_run(
    db: Session,
    run: ClusteringRun,
    *,
    status: PipelineRunStatus,
    raw_items_processed: int = 0,
    claims_processed: int = 0,
    candidates_created: int = 0,
    error_message: str | None = None,
) -> ClusteringRun:
    run.status = status
    run.finished_at = datetime.utcnow()
    run.raw_items_processed = raw_items_processed
    run.claims_processed = claims_processed
    run.candidates_created = candidates_created
    run.error_message = error_message
    db.flush()
    return run


def run_clustering(db: Session, *, limit: int = 200) -> ClusteringRun:
    run = create_clustering_run(db, {"scope": "reviewed_raw_items", "limit": limit})
    try:
        subjects = build_cluster_subjects(db, limit=limit)
        add_run_step(db, run, step_name="load_reviewed_inputs", items_processed=len(subjects))
        candidates = generate_event_candidates(db, subjects=subjects)
        add_run_step(db, run, step_name="generate_event_candidates", items_processed=len(candidates))
        finish_run(
            db,
            run,
            status=PipelineRunStatus.succeeded,
            raw_items_processed=len(subjects),
            claims_processed=sum(len(subject.claims) for subject in subjects),
            candidates_created=len(candidates),
        )
        db.commit()
    except Exception as exc:
        add_run_step(db, run, step_name="generate_event_candidates", status=PipelineStepStatus.failed, error_message=str(exc))
        finish_run(db, run, status=PipelineRunStatus.failed, error_message=str(exc))
        db.commit()
        raise
    db.refresh(run)
    return run


def build_cluster_subjects(db: Session, *, limit: int = 200) -> list[ClusterSubject]:
    raw_items = (
        db.query(RawItem)
        .filter(RawItem.review_status.in_([RawItemReviewStatus.reviewed, RawItemReviewStatus.event_candidate_created]))
        .filter(~RawItem.event_items.any())
        .order_by(RawItem.published_at.asc().nullslast(), RawItem.created_at.asc())
        .limit(limit)
        .all()
    )
    subjects: list[ClusterSubject] = []
    for raw_item in raw_items:
        claims = (
            db.query(Claim)
            .join(Evidence)
            .filter(Evidence.raw_item_id == raw_item.id)
            .distinct()
            .all()
        )
        entity_ids = {link.entity_id for claim in claims for link in claim.claim_entities}
        broad_entity_ids = {
            link.entity_id
            for claim in claims
            for link in claim.claim_entities
            if link.entity and link.entity.entity_type in BROAD_ENTITY_TYPES
        }
        category = _raw_category(raw_item) or _claim_category(claims)
        roots = {root_source_id(raw_item)}
        for claim in claims:
            roots.update(group.root_source_id for group in claim.independence_groups)
        subjects.append(
            ClusterSubject(
                raw_item=raw_item,
                claims=claims,
                entity_ids=entity_ids,
                broad_entity_ids=broad_entity_ids,
                category=category,
                independent_root_source_ids=roots,
            )
        )
    return subjects


def generate_event_candidates(db: Session, *, subjects: list[ClusterSubject] | None = None, limit: int = 200) -> list[EventCandidate]:
    subjects = subjects if subjects is not None else build_cluster_subjects(db, limit=limit)
    clusters = group_subjects(subjects)
    candidates: list[EventCandidate] = []
    for cluster in clusters:
        if not cluster:
            continue
        if _cluster_already_has_pending_candidate(db, cluster):
            continue
        guard = evaluate_candidate_subjects(cluster)
        if len(cluster) > 1 and not guard.allowed:
            continue
        candidate = _candidate_from_cluster(cluster, guard.warnings)
        db.add(candidate)
        db.flush()
        for subject in cluster:
            linked_claims = subject.claims or [None]
            for claim in linked_claims:
                db.add(
                    EventCandidateItem(
                        event_candidate_id=candidate.id,
                        raw_item_id=subject.raw_item.id,
                        claim_id=claim.id if claim else None,
                        relevance_score=_item_relevance(subject, claim),
                        reason=", ".join(_subject_reasons(subject, cluster)),
                    )
                )
            subject.raw_item.review_status = RawItemReviewStatus.event_candidate_created
        candidates.append(candidate)
    db.flush()
    return candidates


def approve_candidate(db: Session, candidate_id: UUID) -> Event:
    candidate = candidate_or_404(db, candidate_id)
    if candidate.review_status == EventCandidateReviewStatus.rejected:
        raise api_error(409, "EVENT_CANDIDATE_REJECTED", "Rejected candidates cannot be approved.", {"eventCandidateId": str(candidate_id)})
    event = Event(
        title=candidate.title,
        summary=candidate.summary,
        category=(candidate.candidate_metadata or {}).get("category"),
        status=candidate.status,
        importance_score=Decimal("0"),
        confidence_score=Decimal("0"),
        signal_score=Decimal("0"),
        first_seen_at=candidate.time_window_start,
        last_updated_at=candidate.time_window_end,
        data_origin=_candidate_data_origin(candidate),
    )
    db.add(event)
    db.flush()
    _attach_candidate_to_event(db, candidate, event)
    candidate.review_status = EventCandidateReviewStatus.approved
    recompute_lifecycle(db, event)
    rebuild_event_timeline(db, event)
    db.commit()
    db.refresh(event)
    return event


def reject_candidate(db: Session, candidate_id: UUID) -> EventCandidate:
    candidate = candidate_or_404(db, candidate_id)
    candidate.review_status = EventCandidateReviewStatus.rejected
    db.commit()
    db.refresh(candidate)
    return candidate


def merge_candidate_into_event(db: Session, candidate_id: UUID, event_id: UUID) -> Event:
    candidate = candidate_or_404(db, candidate_id)
    event = db.get(Event, event_id)
    if event is None:
        raise api_error(404, "EVENT_NOT_FOUND", "Target event was not found.", {"eventId": str(event_id)})
    guard = evaluate_candidate_merge_into_event(db, candidate, event)
    if not guard.allowed:
        raise api_error(409, "UNSAFE_EVENT_MERGE", "Event merge guard blocked this candidate merge.", {"errors": guard.errors, "warnings": guard.warnings})
    _attach_candidate_to_event(db, candidate, event)
    candidate.review_status = EventCandidateReviewStatus.merged
    recompute_lifecycle(db, event)
    rebuild_event_timeline(db, event)
    db.commit()
    db.refresh(event)
    return event


def _attach_candidate_to_event(db: Session, candidate: EventCandidate, event: Event) -> None:
    seen_items = {link.raw_item_id for link in event.event_items}
    seen_claims = set()
    for item in candidate.items:
        if item.raw_item_id not in seen_items:
            db.add(EventItem(event_id=event.id, raw_item_id=item.raw_item_id, relevance_score=item.relevance_score))
            seen_items.add(item.raw_item_id)
        if item.raw_item:
            item.raw_item.review_status = RawItemReviewStatus.attached_to_event
        if item.claim and item.claim.id not in seen_claims:
            item.claim.event_id = event.id
            seen_claims.add(item.claim.id)
            for link in item.claim.claim_entities:
                exists = db.get(EventEntity, {"event_id": event.id, "entity_id": link.entity_id})
                if exists is None:
                    db.add(EventEntity(event_id=event.id, entity_id=link.entity_id, role=link.role))
    dates = [item.raw_item.published_at or item.raw_item.fetched_at or item.raw_item.created_at for item in candidate.items if item.raw_item]
    if dates:
        event.first_seen_at = min(dates) if event.first_seen_at is None else min(event.first_seen_at, min(dates))
        event.last_updated_at = max(dates) if event.last_updated_at is None else max(event.last_updated_at, max(dates))
    db.flush()


def _candidate_data_origin(candidate: EventCandidate) -> DataOrigin:
    origins = [item.raw_item.data_origin for item in candidate.items if item.raw_item]
    if any(origin == DataOrigin.fixture for origin in origins):
        return DataOrigin.fixture
    if any(origin == DataOrigin.seed for origin in origins):
        return DataOrigin.seed
    if any(origin == DataOrigin.real_ingestion for origin in origins):
        return DataOrigin.real_extraction
    if any(origin == DataOrigin.imported for origin in origins):
        return DataOrigin.imported
    if any(origin == DataOrigin.review_approved for origin in origins):
        return DataOrigin.review_approved
    if not origins:
        return DataOrigin.manual
    return DataOrigin.manual


def _candidate_from_cluster(subjects: list[ClusterSubject], warnings: list[str]) -> EventCandidate:
    start, end = cluster_window(subjects)
    claims = [claim for subject in subjects for claim in subject.claims]
    pair_metrics = [pair_scores(left, right) for index, left in enumerate(subjects) for right in subjects[index + 1 :]]
    claim_overlap = cluster_claim_similarity(claims)
    entity_overlap = max([pair.entity_overlap for pair in pair_metrics] or [0])
    diversity = source_diversity_score(subjects)
    independence = source_independence_score(subjects)
    confidence = _cluster_confidence(subjects, claim_overlap, entity_overlap, diversity, independence, pair_metrics)
    status = _candidate_status(subjects, claims)
    title = _candidate_title(subjects, claims)
    summary = _candidate_summary(subjects, claims)
    reasons = _candidate_reasons(subjects, pair_metrics, warnings)
    category = next((subject.category for subject in subjects if subject.category), None)
    return EventCandidate(
        title=title,
        summary=summary,
        status=status,
        cluster_confidence=decimal_score(confidence),
        candidate_reason="; ".join(reasons),
        source_diversity_score=decimal_score(diversity),
        entity_overlap_score=decimal_score(entity_overlap),
        claim_overlap_score=decimal_score(claim_overlap),
        time_window_start=start,
        time_window_end=end,
        review_status=EventCandidateReviewStatus.pending,
        candidate_metadata={
            "category": category,
            "sourceIndependenceScore": round(independence, 2),
            "itemCount": len(subjects),
            "claimCount": len(claims),
            "sourceTypes": sorted({subject.source_type.value for subject in subjects}),
            "limitations": warnings,
        },
    )


def _cluster_confidence(subjects, claim_overlap, entity_overlap, diversity, independence, pair_metrics) -> float:
    if len(subjects) == 1:
        subject = subjects[0]
        base = 40 if subject.claims else 30
        if subject.has_official_source:
            base += 15
        if subject.is_community_source:
            base = min(base + 10, 44)
        return base
    average_pair = sum(metric.combined for metric in pair_metrics) / len(pair_metrics) if pair_metrics else 0
    return min(100, average_pair * 0.45 + claim_overlap * 0.20 + entity_overlap * 0.15 + diversity * 0.10 + independence * 0.10)


def _candidate_status(subjects: list[ClusterSubject], claims: list[Claim]) -> EventStatus:
    if all(subject.is_community_source for subject in subjects):
        return EventStatus.weak_signal
    if claims and all(claim.claim_type.value == "community_signal" for claim in claims):
        return EventStatus.weak_signal
    if any(evidence.support_type == SupportType.contradicts for claim in claims for evidence in claim.evidence_items):
        return EventStatus.disputed
    if any(subject.source_type in {SourceType.news, SourceType.official, SourceType.company, SourceType.government, SourceType.academic} for subject in subjects):
        return EventStatus.reported
    return EventStatus.developing


def _candidate_title(subjects: list[ClusterSubject], claims: list[Claim]) -> str:
    if claims:
        return claims[0].text[:180]
    return subjects[0].raw_item.title[:180]


def _candidate_summary(subjects: list[ClusterSubject], claims: list[Claim]) -> str:
    source_count = len({subject.source_id for subject in subjects})
    if claims:
        return f"Candidate built from {len(subjects)} reviewed raw item(s), {len(claims)} reviewed claim link(s), and {source_count} source(s)."
    return f"Candidate built from {len(subjects)} reviewed raw item(s) and {source_count} source(s)."


def _candidate_reasons(subjects, pair_metrics, warnings) -> list[str]:
    reasons = []
    if len(subjects) == 1:
        reasons.append("single_reviewed_item_candidate")
    for metric in pair_metrics:
        reasons.extend(metric.reasons)
    if all(subject.is_community_source for subject in subjects):
        reasons.append("community_only_candidate_limited_to_weak_signal")
    if any(subject.has_official_source for subject in subjects):
        reasons.append("official_source_present_for_admin_review")
    reasons.extend(warnings)
    return list(dict.fromkeys(reasons))


def _subject_reasons(subject: ClusterSubject, cluster: list[ClusterSubject]) -> list[str]:
    if len(cluster) == 1:
        return ["reviewed_raw_item"]
    reasons = []
    for other in cluster:
        if other.raw_item.id == subject.raw_item.id:
            continue
        reasons.extend(pair_scores(subject, other).reasons)
    return list(dict.fromkeys(reasons)) or ["cluster_member"]


def _item_relevance(subject: ClusterSubject, claim: Claim | None) -> Decimal:
    if claim is None:
        return Decimal("50")
    score = max(50, float(claim.confidence_score or 0))
    if subject.has_official_source:
        score += 10
    return decimal_score(score)


def _raw_category(raw_item: RawItem) -> str | None:
    metadata = raw_item.ingestion_metadata or {}
    category = metadata.get("category") or metadata.get("topic")
    return str(category) if category else None


def _claim_category(claims: list[Claim]) -> str | None:
    for claim in claims:
        if claim.event and claim.event.category:
            return claim.event.category
    return None


def _cluster_already_has_pending_candidate(db: Session, subjects: list[ClusterSubject]) -> bool:
    raw_item_ids = {subject.raw_item.id for subject in subjects}
    existing = (
        db.query(EventCandidateItem)
        .join(EventCandidate)
        .filter(
            EventCandidate.review_status == EventCandidateReviewStatus.pending,
            EventCandidateItem.raw_item_id.in_(raw_item_ids),
        )
        .first()
    )
    return existing is not None
