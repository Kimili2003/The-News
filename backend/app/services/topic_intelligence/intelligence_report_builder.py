from datetime import date, datetime
from enum import Enum
from uuid import UUID

from app.api.serializers import evidence_gap_item, number, source_brief
from app.models import Claim, ClaimStatus, ClaimType, IntelligenceReport, SupportType, TopicRun
from app.services.data_origin_guard import claim_lineage_allowed, evidence_lineage_allowed

SUPPORT_TYPES = {SupportType.supports, SupportType.primary_evidence}


def build_report(topic_run: TopicRun) -> IntelligenceReport:
    citations = []
    confirmed_findings = []
    reported_claims = []
    community_signals = []
    disputed_points = []
    evidence_gaps = []
    sources = {}
    entities = {}
    confidence_scores = []

    for link in topic_run.claims:
        claim: Claim = link.claim
        if not claim_lineage_allowed(claim):
            continue
        claim_citations = [_citation(evidence) for evidence in claim.evidence_items if evidence_lineage_allowed(evidence)]
        citations.extend(claim_citations)
        if claim.evidence_gaps:
            evidence_gaps.extend(_jsonify(evidence_gap_item(gap)) for gap in claim.evidence_gaps)
        for entity_link in claim.claim_entities:
            entities[str(entity_link.entity_id)] = {
                "id": str(entity_link.entity_id),
                "name": entity_link.entity.name,
                "entityType": entity_link.entity.entity_type,
            }
        for evidence in claim.evidence_items:
            if evidence_lineage_allowed(evidence) and evidence.source:
                sources[str(evidence.source_id)] = _jsonify(source_brief(evidence.source))
        confidence_scores.append(number(claim.confidence_score))
        item = _claim_report_item(claim, claim_citations)
        if claim.claim_type == ClaimType.community_signal:
            item["warning"] = "Community signal only; not a confirmed fact."
            community_signals.append(item)
        elif claim.status in {ClaimStatus.disputed, ClaimStatus.contradicted, ClaimStatus.false} or claim.contradiction_count:
            disputed_points.append(item)
        elif claim.status == ClaimStatus.confirmed and any(
            citation["supportType"] in {"supports", "primary_evidence"} for citation in claim_citations
        ):
            confirmed_findings.append(item)
        else:
            reported_claims.append(item)

    limitations = [
        "Seed and fixture records are excluded from this user-facing topic report.",
        "Query expansion is used only for retrieval planning and is not evidence.",
    ]
    if not citations:
        limitations.append("Insufficient evidence: no topic-scoped Evidence records with valid citations were available.")
    if evidence_gaps:
        limitations.append("Open EvidenceGaps remain unresolved and must be considered before stronger conclusions.")

    report = topic_run.report or IntelligenceReport(topic_run_id=topic_run.id)
    report.title = f"Evidence-backed intelligence brief: {topic_run.topic}"
    report.executive_summary = _executive_summary(topic_run, confirmed_findings, reported_claims, community_signals, evidence_gaps)
    report.confirmed_findings = confirmed_findings
    report.reported_claims = reported_claims
    report.community_signals = community_signals
    report.disputed_points = disputed_points
    # Cap to a UI-friendly slice. Full set remains in DB and is queryable
    # via /api/topic-runs/:id/evidence-gaps. Without this the report can
    # carry thousands of gap entries and overwhelm the UI.
    report.evidence_gaps = evidence_gaps[:60]
    report.key_entities = list(entities.values())
    report.timeline_summary = _timeline(topic_run)
    report.graph_summary = {"nodes": topic_run.graph_nodes_count, "edges": topic_run.graph_edges_count}
    report.source_summary = list(sources.values())
    report.confidence_summary = _score_summary(confidence_scores)
    report.signal_summary = _score_summary([number(link.event.signal_score) for link in topic_run.events])
    report.limitations = limitations
    report.citations = list({citation["evidenceId"]: citation for citation in citations}.values())
    report.report_metadata = {"noUncitedFactualClaims": True, "seedFixtureExcluded": True}
    return report


def _citation(evidence) -> dict:
    return {
        "evidenceId": str(evidence.id),
        "claimId": str(evidence.claim_id),
        "sourceId": str(evidence.source_id),
        "sourceName": evidence.source.name,
        "url": evidence.url,
        "evidenceText": evidence.evidence_text,
        "supportType": evidence.support_type.value,
    }


def _claim_report_item(claim: Claim, citations: list[dict]) -> dict:
    return {
        "claimId": str(claim.id),
        "text": claim.text,
        "claimType": claim.claim_type.value,
        "status": claim.status.value,
        "confidenceScore": number(claim.confidence_score),
        "evidenceCount": len(citations),
        "contradictionCount": claim.contradiction_count,
        "citations": citations,
    }


def _executive_summary(topic_run, confirmed, reported, signals, gaps) -> str:
    if not confirmed and not reported and not signals:
        return f"No sufficiently evidenced topic intelligence is available yet for {topic_run.topic}."
    return (
        f"{topic_run.topic} has {len(confirmed)} confirmed finding(s), "
        f"{len(reported)} reported claim(s), {len(signals)} signal-only item(s), and {len(gaps)} visible evidence gap(s)."
    )


def _timeline(topic_run: TopicRun) -> list[dict]:
    items = []
    for link in topic_run.events:
        for item in link.event.timeline_items:
            items.append(
                {
                    "eventId": str(link.event_id),
                    "happenedAt": item.happened_at.isoformat() if item.happened_at else None,
                    "description": item.description,
                    "timelineType": item.timeline_type,
                }
            )
    return sorted(items, key=lambda item: item["happenedAt"] or "")


def _score_summary(scores: list[float]) -> dict:
    if not scores:
        return {"count": 0, "average": 0}
    return {"count": len(scores), "average": round(sum(scores) / len(scores), 2), "min": min(scores), "max": max(scores)}


def _jsonify(value):
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, list):
        return [_jsonify(item) for item in value]
    if isinstance(value, dict):
        return {key: _jsonify(item) for key, item in value.items()}
    return value
