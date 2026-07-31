from app.models.enums import ClaimType, EvidenceGapSeverity, EvidenceGapStatus, SourceType
from app.services.ask.ask_schemas import AskQueryType, DirectAnswerMode
from app.services.ask.citation_validator import CitationValidation


def detect_insufficiency(
    query_type: AskQueryType, context: dict, validations: list[CitationValidation]
) -> tuple[DirectAnswerMode, list[str]]:
    reasons = list(context.get("limitations", []))
    valid_support = [item for item in validations if item.usage_type == "supporting" and item.valid]
    valid_contradictions = [item for item in validations if item.usage_type == "contradicting" and item.valid]
    mentions_or_context = context["mentionsOnlyEvidence"] or context["contextEvidence"]
    has_community_only = _community_only(context)

    if query_type == AskQueryType.community_signal_trace:
        reasons.append("Community signal is signal-only and cannot confirm facts.")
        return DirectAnswerMode.signal_only, _dedupe(reasons)
    if query_type == AskQueryType.signal_explanation and has_community_only:
        reasons.append("Signal explanation is not a factual confirmation.")
        return DirectAnswerMode.signal_only, _dedupe(reasons)
    if not context["graphPaths"] and query_type not in {AskQueryType.related_event_lookup, AskQueryType.entity_event_history}:
        reasons.append("Graph retrieval returned no valid evidence path.")
        return DirectAnswerMode.insufficient_evidence, _dedupe(reasons)
    if _has_blocking_gap(context):
        reasons.append("A blocking evidence gap prevents a supported answer.")
        return DirectAnswerMode.insufficient_evidence, _dedupe(reasons)
    if any("not enough independent" in note.lower() or "required independent" in note.lower() for note in reasons):
        reasons.append("Required independent source evidence is insufficient.")
        return DirectAnswerMode.insufficient_evidence, _dedupe(reasons)
    if query_type == AskQueryType.contradiction_check and valid_contradictions:
        return DirectAnswerMode.disputed, _dedupe(reasons)
    if not valid_support and mentions_or_context:
        reasons.append("Only mentions/context evidence was retrieved; mentions and context are not support.")
        return DirectAnswerMode.insufficient_evidence, _dedupe(reasons)
    if not valid_support and has_community_only:
        reasons.append("Only community signal evidence was retrieved for a confirmation-style question.")
        return DirectAnswerMode.signal_only, _dedupe(reasons)
    if not valid_support and query_type in {
        AskQueryType.claim_support_check,
        AskQueryType.event_summary_with_evidence,
        AskQueryType.confidence_explanation,
    }:
        reasons.append("No valid supporting citation remains after validation.")
        return DirectAnswerMode.insufficient_evidence, _dedupe(reasons)
    if valid_support and valid_contradictions:
        reasons.append("Contradicting evidence exists; support must be described as disputed or mixed.")
        return DirectAnswerMode.disputed, _dedupe(reasons)
    if valid_support:
        return DirectAnswerMode.supported, _dedupe(reasons)
    if valid_contradictions:
        return DirectAnswerMode.disputed, _dedupe(reasons)
    return DirectAnswerMode.insufficient_evidence, _dedupe(reasons)


def _has_blocking_gap(context: dict) -> bool:
    for gap in context["evidenceGaps"]:
        if gap["severity"] == EvidenceGapSeverity.blocking and gap["status"] == EvidenceGapStatus.open:
            return True
    return False


def _community_only(context: dict) -> bool:
    evidence = (
        context["supportingEvidence"] + context["contradictingEvidence"] + context["mentionsOnlyEvidence"] + context["contextEvidence"]
    )
    if not evidence:
        return False
    return all(item["source"]["sourceType"] in {SourceType.forum, SourceType.social} for item in evidence) or all(
        claim["claimType"] == ClaimType.community_signal for claim in context["claims"]
    )


def _dedupe(values: list[str]) -> list[str]:
    return list(dict.fromkeys(value for value in values if value))
