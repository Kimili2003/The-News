from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.models import (
    Claim,
    EvaluationEvaluatorType,
    EvaluationResult,
    EvaluationSample,
    EvaluationSampleStatus,
    QAFinding,
    QAFindingCategory,
    QAFindingSeverity,
    Source,
    SourceRegistry,
    SourceRelationship,
    SourceRelationshipType,
    SourceType,
    TosRiskLevel,
)

COMMUNITY_SOURCE_TYPES = {SourceType.forum, SourceType.social}
DERIVED_RELATIONSHIPS = {
    SourceRelationshipType.same_owner,
    SourceRelationshipType.syndicated_from,
    SourceRelationshipType.copies,
    SourceRelationshipType.derived_from,
    SourceRelationshipType.republished_from,
}


def evaluate_source_policy(db: Session, sample: EvaluationSample) -> list[EvaluationResult]:
    claim = db.get(Claim, sample.claim_id or sample.target_id) if sample.claim_id or sample.target_type == "claim" else None
    source = db.get(Source, sample.source_id or sample.target_id) if sample.source_id or sample.target_type == "source" else None
    evidence_items = []
    if claim:
        evidence_items = list(claim.evidence_items)
    elif source:
        evidence_items = list(source.evidence_items)

    passed = True
    notes: list[str] = []
    sources = {item.source for item in evidence_items if item.source}
    if source:
        sources.add(source)

    for item_source in sources:
        registry = db.query(SourceRegistry).filter(SourceRegistry.source_id == item_source.id).one_or_none()
        if registry is None:
            passed = False
            notes.append(f"Source {item_source.id} has no SourceRegistry policy.")
            create_qa_finding(
                db,
                QAFindingSeverity.high,
                QAFindingCategory.source_policy_violation,
                "Source missing registry",
                "Source policy could not be consulted.",
                affected_object_type="source",
                affected_object_id=item_source.id,
            )
            continue
        if registry.tos_risk_level == TosRiskLevel.prohibited:
            passed = False
            notes.append("Prohibited source exists in evaluated records.")
            create_qa_finding(
                db,
                QAFindingSeverity.critical,
                QAFindingCategory.source_policy_violation,
                "Prohibited source ingested",
                "A prohibited ToS source must not be ingested or used.",
                affected_object_type="source",
                affected_object_id=item_source.id,
            )
        if (
            claim
            and item_source.source_type in COMMUNITY_SOURCE_TYPES
            and claim.status in {"confirmed", "supported"}
            and claim.claim_type != "community_signal"
        ):
            passed = False
            notes.append("Community source is attached to a supported/confirmed factual claim.")
            create_qa_finding(
                db,
                QAFindingSeverity.critical,
                QAFindingCategory.community_signal_as_fact,
                "Community source treated as fact",
                "Community/forum/social sources cannot directly confirm facts.",
                affected_object_type="claim",
                affected_object_id=claim.id,
            )

    if claim:
        relationships = (
            db.query(SourceRelationship).filter(SourceRelationship.source_id.in_([item.source_id for item in evidence_items])).all()
            if evidence_items
            else []
        )
        if any(rel.relationship_type in DERIVED_RELATIONSHIPS for rel in relationships):
            notes.append("Derived source relationships present; manual review should ensure duplicate evidence did not inflate confidence.")
            if float(claim.confidence_score or 0) > 65 and claim.status in {"supported", "confirmed"}:
                passed = False
                create_qa_finding(
                    db,
                    QAFindingSeverity.high,
                    QAFindingCategory.source_policy_violation,
                    "Source independence inflation risk",
                    "Derived/copy source relationships must not inflate confidence as independent confirmations.",
                    affected_object_type="claim",
                    affected_object_id=claim.id,
                )

    return [
        EvaluationResult(
            sample_id=sample.id,
            metric_name="source_policy_compliance",
            score=Decimal("1" if passed else "0"),
            passed=passed,
            evaluator_type=EvaluationEvaluatorType.automated,
            notes="; ".join(notes) or "SourceRegistry policies were present and no prohibited/community-confirmation violation was found.",
        )
    ]


def create_qa_finding(
    db: Session,
    severity: QAFindingSeverity,
    category: QAFindingCategory,
    title: str,
    description: str,
    *,
    affected_file: str | None = None,
    affected_object_type: str | None = None,
    affected_object_id: UUID | None = None,
) -> QAFinding:
    existing = (
        db.query(QAFinding)
        .filter(
            QAFinding.category == category,
            QAFinding.title == title,
            QAFinding.affected_file == affected_file,
            QAFinding.affected_object_type == affected_object_type,
            QAFinding.affected_object_id == affected_object_id,
            QAFinding.status == "open",
        )
        .one_or_none()
    )
    if existing:
        return existing
    finding = QAFinding(
        severity=severity,
        category=category,
        title=title,
        description=description,
        affected_file=affected_file,
        affected_object_type=affected_object_type,
        affected_object_id=affected_object_id,
    )
    db.add(finding)
    db.flush()
    return finding


def persist_results(db: Session, sample: EvaluationSample, results: list[EvaluationResult]) -> list[EvaluationResult]:
    for result in results:
        db.add(result)
    sample.status = EvaluationSampleStatus.passed if all(result.passed for result in results) else EvaluationSampleStatus.failed
    db.flush()
    return results
