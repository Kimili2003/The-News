from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.api.errors import api_error
from app.api.serializers import extraction_review_item, extraction_run_item
from app.core.time import utc_now
from app.models import (
    Claim,
    ClaimEntity,
    ClaimStatus,
    ClaimType,
    DataOrigin,
    Entity,
    EventEntity,
    Evidence,
    EvidenceGap,
    EvidenceGapSeverity,
    EvidenceGapStatus,
    EvidenceGapType,
    ExtractionReviewItem,
    ExtractionReviewStatus,
    ExtractionReviewType,
    ExtractionRun,
    RawItem,
    SupportType,
)
from app.services.data_origin_guard import ensure_real_review_item_for_approval
from app.services.extraction import entity_resolver
from app.services.extraction.extraction_schemas import EntityCandidate


def _run_or_404(db: Session, run_id: UUID) -> ExtractionRun:
    run = db.get(ExtractionRun, run_id)
    if run is None:
        raise api_error(404, "EXTRACTION_RUN_NOT_FOUND", "Extraction run was not found.", {"runId": str(run_id)})
    return run


def _review_item_or_404(db: Session, review_item_id: UUID) -> ExtractionReviewItem:
    item = db.get(ExtractionReviewItem, review_item_id)
    if item is None:
        raise api_error(
            404, "EXTRACTION_REVIEW_ITEM_NOT_FOUND", "Extraction review item was not found.", {"reviewItemId": str(review_item_id)}
        )
    return item


def _raw_item(item: ExtractionReviewItem) -> RawItem:
    return item.raw_item


def _event_id_from_payload(item: ExtractionReviewItem) -> UUID | None:
    event_id = item.payload.get("eventId")
    return UUID(event_id) if event_id else None


def list_runs(db: Session, *, limit: int, offset: int) -> dict:
    query = db.query(ExtractionRun).options(joinedload(ExtractionRun.steps), joinedload(ExtractionRun.review_items))
    total = query.count()
    runs = query.order_by(ExtractionRun.created_at.desc()).offset(offset).limit(limit).all()
    return {"items": [extraction_run_item(run) for run in runs], "limit": limit, "offset": offset, "total": total}


def get_run(db: Session, run_id: UUID) -> dict:
    return {"extractionRun": extraction_run_item(_run_or_404(db, run_id))}


def get_run_results(db: Session, run_id: UUID) -> dict:
    _run_or_404(db, run_id)
    items = (
        db.query(ExtractionReviewItem).filter(ExtractionReviewItem.run_id == run_id).order_by(ExtractionReviewItem.created_at.asc()).all()
    )
    return {"extractionRunId": run_id, "items": [extraction_review_item(item) for item in items]}


def list_review_items(
    db: Session,
    *,
    limit: int,
    offset: int,
    status: ExtractionReviewStatus | None = None,
    review_type: ExtractionReviewType | None = None,
) -> dict:
    query = db.query(ExtractionReviewItem)
    if status is not None:
        query = query.filter(ExtractionReviewItem.status == status)
    if review_type is not None:
        query = query.filter(ExtractionReviewItem.review_type == review_type)
    total = query.count()
    items = query.order_by(ExtractionReviewItem.created_at.desc()).offset(offset).limit(limit).all()
    return {"items": [extraction_review_item(item) for item in items], "limit": limit, "offset": offset, "total": total}


def get_review_item(db: Session, review_item_id: UUID) -> dict:
    return {"reviewItem": extraction_review_item(_review_item_or_404(db, review_item_id))}


def _find_approved_claim(db: Session, item: ExtractionReviewItem) -> Claim | None:
    claim_id = item.payload.get("claimId")
    if claim_id:
        return db.get(Claim, UUID(claim_id))
    claim_text = str(item.payload.get("claimText") or item.payload.get("text") or "")
    claim_review = (
        db.query(ExtractionReviewItem)
        .filter(
            ExtractionReviewItem.run_id == item.run_id,
            ExtractionReviewItem.review_type == ExtractionReviewType.claim,
            ExtractionReviewItem.claim_id.isnot(None),
        )
        .all()
    )
    for review in claim_review:
        if str(review.payload.get("text", "")).lower() == claim_text.lower():
            return db.get(Claim, review.claim_id)
    return None


def _approve_entity(db: Session, item: ExtractionReviewItem) -> None:
    payload = item.payload
    _raw_item(item)
    entity = entity_resolver.resolve_entity(
        db,
        EntityCandidate(
            name=payload["name"],
            entityType=payload["entityType"],
            evidenceSpan=payload["evidenceSpan"],
            confidence=payload.get("confidence", 0),
            aliases=payload.get("aliases") or [],
            role=payload.get("role"),
        ),
        data_origin=DataOrigin.review_approved,
    )
    item.entity_id = entity.id
    event_id = _event_id_from_payload(item)
    if event_id and db.get(EventEntity, {"event_id": event_id, "entity_id": entity.id}) is None:
        db.add(EventEntity(event_id=event_id, entity_id=entity.id, role=payload.get("role")))


def _resolve_claim_entities(db: Session, claim: Claim, names: list[str]) -> None:
    for name in names:
        entity = db.query(Entity).filter(func.lower(Entity.name) == name.lower()).first()
        if entity is not None and db.get(ClaimEntity, {"claim_id": claim.id, "entity_id": entity.id}) is None:
            db.add(ClaimEntity(claim_id=claim.id, entity_id=entity.id, role="mentioned"))


def _approve_claim(db: Session, item: ExtractionReviewItem) -> None:
    payload = item.payload
    event_id = _event_id_from_payload(item)
    if event_id is None:
        raise api_error(
            409, "CLAIM_REQUIRES_EVENT", "A claim review item needs an associated event before approval.", {"reviewItemId": str(item.id)}
        )
    existing = db.query(Claim).filter(Claim.event_id == event_id, func.lower(Claim.text) == payload["text"].lower()).first()
    if existing is None:
        existing = Claim(
            event_id=event_id,
            text=payload["text"],
            claim_type=ClaimType(payload["claimType"]),
            status=ClaimStatus(payload["status"]),
            confidence_score=0,
            evidence_count=0,
            contradiction_count=0,
            data_origin=DataOrigin.review_approved,
        )
        db.add(existing)
        db.flush()
    else:
        existing.claim_type = ClaimType(payload["claimType"])
        existing.status = ClaimStatus(payload["status"])
    item.claim_id = existing.id
    _resolve_claim_entities(db, existing, payload.get("entityNames") or [])


def _approve_evidence_link(db: Session, item: ExtractionReviewItem) -> None:
    claim = _find_approved_claim(db, item)
    if claim is None:
        raise api_error(
            409,
            "EVIDENCE_LINK_REQUIRES_APPROVED_CLAIM",
            "Approve the matching claim candidate before approving evidence.",
            {"reviewItemId": str(item.id)},
        )
    payload = item.payload
    raw_item = _raw_item(item)
    evidence = Evidence(
        claim_id=claim.id,
        source_id=raw_item.source_id,
        raw_item_id=raw_item.id,
        url=payload.get("url") or raw_item.url,
        evidence_text=payload["evidenceSpan"],
        support_type=SupportType(payload["supportType"]),
        source_reliability_score=raw_item.source.reliability_score,
        data_origin=DataOrigin.review_approved,
    )
    db.add(evidence)
    db.flush()
    item.claim_id = claim.id
    item.evidence_id = evidence.id
    claim.evidence_count = len(claim.evidence_items) + 1
    if evidence.support_type == SupportType.contradicts:
        claim.contradiction_count += 1


def _approve_gap(db: Session, item: ExtractionReviewItem) -> None:
    claim = _find_approved_claim(db, item)
    if claim is None:
        item.extraction_metadata = {"approvedWithoutClaimPersistence": True, "reason": "Matching claim has not been approved yet."}
        return
    payload = item.payload
    gap = EvidenceGap(
        claim_id=claim.id,
        gap_type=EvidenceGapType(payload["gapType"]),
        description=payload["description"],
        severity=EvidenceGapSeverity(payload["severity"]),
        status=EvidenceGapStatus.open,
    )
    db.add(gap)
    db.flush()
    item.claim_id = claim.id
    item.evidence_gap_id = gap.id


def _approve_contradiction(db: Session, item: ExtractionReviewItem) -> None:
    claim = _find_approved_claim(db, item)
    if claim is None:
        item.extraction_metadata = {
            "approvedWithoutClaimPersistence": True,
            "reviewNote": "Contradiction is visible but no matching approved claim exists yet.",
        }
        return
    gap = EvidenceGap(
        claim_id=claim.id,
        gap_type=EvidenceGapType.missing_contradiction_check,
        description="Approved contradiction candidate requires human adjudication before any claim status change.",
        severity=EvidenceGapSeverity.high,
        status=EvidenceGapStatus.open,
    )
    db.add(gap)
    db.flush()
    item.claim_id = claim.id
    item.evidence_gap_id = gap.id
    claim.contradiction_count += 1


def approve_review_item(db: Session, review_item_id: UUID, reviewer_notes: str | None = None) -> dict:
    item = _review_item_or_404(db, review_item_id)
    ensure_real_review_item_for_approval(item.raw_item)
    if item.status not in {ExtractionReviewStatus.pending, ExtractionReviewStatus.needs_revision}:
        raise api_error(409, "EXTRACTION_REVIEW_ALREADY_FINAL", "Review item is already final.", {"status": item.status.value})

    if item.review_type == ExtractionReviewType.entity:
        _approve_entity(db, item)
    elif item.review_type == ExtractionReviewType.claim:
        _approve_claim(db, item)
    elif item.review_type == ExtractionReviewType.evidence_link:
        _approve_evidence_link(db, item)
    elif item.review_type == ExtractionReviewType.evidence_gap:
        _approve_gap(db, item)
    elif item.review_type == ExtractionReviewType.contradiction:
        _approve_contradiction(db, item)

    item.status = ExtractionReviewStatus.approved
    item.reviewer_notes = reviewer_notes
    item.approved_at = utc_now()
    db.commit()
    db.refresh(item)
    return {"reviewItem": extraction_review_item(item)}


def reject_review_item(db: Session, review_item_id: UUID, reviewer_notes: str | None = None) -> dict:
    item = _review_item_or_404(db, review_item_id)
    item.status = ExtractionReviewStatus.rejected
    item.reviewer_notes = reviewer_notes
    item.rejected_at = utc_now()
    db.commit()
    db.refresh(item)
    return {"reviewItem": extraction_review_item(item)}


def request_revision(db: Session, review_item_id: UUID, reviewer_notes: str | None = None) -> dict:
    item = _review_item_or_404(db, review_item_id)
    item.status = ExtractionReviewStatus.needs_revision
    item.reviewer_notes = reviewer_notes
    item.revised_at = utc_now()
    db.commit()
    db.refresh(item)
    return {"reviewItem": extraction_review_item(item)}
