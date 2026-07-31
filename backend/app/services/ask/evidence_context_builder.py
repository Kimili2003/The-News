from statistics import mean
from uuid import UUID

from sqlalchemy.orm import Session

from app.api.serializers import claim_item, evidence_gap_item, evidence_item, number, source_brief, timeline_item
from app.models import Event
from app.services.ask.ask_schemas import AskQueryType, DirectAnswerMode


def build_evidence_context(db: Session, question: str, query_type: AskQueryType, retrieval: dict) -> dict:
    supporting = [item["evidence"] for item in retrieval["supportingEvidence"]]
    contradicting = [item["evidence"] for item in retrieval["contradictingEvidence"]]
    mentions = [item["evidence"] for item in retrieval["mentionsOnlyEvidence"]]
    context = [item["evidence"] for item in retrieval["contextEvidence"]]
    claims = retrieval["claims"]
    gaps = retrieval["evidenceGaps"]
    sources = _sources(supporting + contradicting + mentions + context)
    confidence, signal = _confidence_signal(db, retrieval, claims)
    limitations = _limitations(retrieval, gaps)
    direct_answer_mode = _initial_direct_answer_mode(query_type, supporting, contradicting, mentions, context, gaps, limitations)

    return {
        "question": question,
        "queryType": query_type.value,
        "directAnswerMode": direct_answer_mode.value,
        "claims": [claim_item(claim) for claim in claims],
        "supportingEvidence": [evidence_item(item) for item in supporting],
        "contradictingEvidence": [evidence_item(item) for item in contradicting],
        "mentionsOnlyEvidence": [evidence_item(item) for item in mentions],
        "contextEvidence": [evidence_item(item) for item in context],
        "sources": [source_brief(source) for source in sources],
        "sourceIndependenceNotes": [note for note in retrieval["sourceLimitations"] if "independent" in note.lower()],
        "evidenceGaps": [evidence_gap_item(gap) for gap in gaps],
        "confidence": confidence,
        "signal": signal,
        "timeline": [timeline_item(item) for item in retrieval["timeline"]],
        "graphPaths": retrieval["graphPaths"],
        "limitations": limitations,
        "traceId": retrieval["traceId"],
        "scoreExplanations": [_score_explanation_payload(item) for item in retrieval["scoreExplanations"]],
        "retrievedEvidenceObjects": {
            "supporting": retrieval["supportingEvidence"],
            "contradicting": retrieval["contradictingEvidence"],
            "mentions_only": retrieval["mentionsOnlyEvidence"],
            "context": retrieval["contextEvidence"],
        },
    }


def _sources(evidence_items) -> list:
    source_map = {item.source.id: item.source for item in evidence_items}
    return list(source_map.values())


def _confidence_signal(db: Session, retrieval: dict, claims: list) -> tuple[dict, dict]:
    latest = retrieval["scoreExplanations"][0] if retrieval["scoreExplanations"] else None
    event_id = retrieval["payload"].get("eventId")
    event = db.get(Event, event_id if isinstance(event_id, UUID) else UUID(str(event_id))) if event_id else None
    if latest:
        confidence_score = number(latest.confidence_score)
        signal_score = number(latest.signal_score)
        confidence_explanation = "; ".join(latest.reasons_json or latest.limitations_json or ["Stored score explanation retrieved."])
        signal_explanation = "; ".join(
            (latest.components_json or {}).get("signal_reasons", [])
            or latest.reasons_json
            or ["Stored signal score explanation retrieved."]
        )
    else:
        confidence_score = (
            mean([number(claim.confidence_score) for claim in claims]) if claims else (number(event.confidence_score) if event else 0.0)
        )
        signal_score = number(event.signal_score) if event else 0.0
        confidence_explanation = "Derived from retrieved claim/event confidence scores."
        signal_explanation = "Derived from retrieved event signal score; signal is not confidence."
    return (
        {"score": confidence_score, "band": _score_band(confidence_score), "explanation": confidence_explanation},
        {"score": signal_score, "band": _score_band(signal_score), "explanation": signal_explanation},
    )


def _initial_direct_answer_mode(
    query_type: AskQueryType, supporting: list, contradicting: list, mentions: list, context: list, gaps: list, limitations: list[str]
) -> DirectAnswerMode:
    if query_type == AskQueryType.community_signal_trace:
        return DirectAnswerMode.signal_only
    if not supporting and (mentions or context):
        return DirectAnswerMode.insufficient_evidence
    if not supporting and not contradicting:
        return DirectAnswerMode.insufficient_evidence
    if supporting and contradicting:
        return DirectAnswerMode.disputed
    if contradicting and not supporting:
        return DirectAnswerMode.disputed
    if any(gap.get("severity") == "blocking" and gap.get("status") == "open" for gap in [_gap_dict(gap) for gap in gaps]):
        return DirectAnswerMode.insufficient_evidence
    if any("not enough independent" in item.lower() or "required independent" in item.lower() for item in limitations):
        return DirectAnswerMode.insufficient_evidence
    return DirectAnswerMode.supported


def _gap_dict(gap) -> dict:
    return {"severity": getattr(gap.severity, "value", gap.severity), "status": getattr(gap.status, "value", gap.status)}


def _limitations(retrieval: dict, gaps: list) -> list[str]:
    limitations = list(retrieval["limitations"])
    for gap in gaps:
        if getattr(gap.status, "value", gap.status) == "open":
            limitations.append(f"Evidence gap: {gap.description}")
    return list(dict.fromkeys(limitations))


def _score_band(score: float) -> str:
    if score >= 85:
        return "high"
    if score >= 65:
        return "medium_high"
    if score >= 45:
        return "medium"
    if score >= 25:
        return "low"
    return "very_low"


def _score_explanation_payload(explanation) -> dict:
    return {
        "id": explanation.id,
        "targetType": explanation.target_type,
        "targetId": explanation.target_id,
        "confidenceScore": number(explanation.confidence_score),
        "signalScore": number(explanation.signal_score),
        "status": explanation.status,
        "components": explanation.components_json,
        "reasons": explanation.reasons_json,
        "limitations": explanation.limitations_json,
        "evidenceGaps": explanation.evidence_gaps_json,
    }
