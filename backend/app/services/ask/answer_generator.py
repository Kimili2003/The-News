from app.services.ask.ask_schemas import AskAnswer, Citation, DirectAnswerMode
from app.services.ask.citation_validator import CitationValidation


def generate_answer(
    context: dict, direct_answer: DirectAnswerMode, validations: list[CitationValidation], uncertainties: list[str]
) -> AskAnswer:
    valid_support = [item for item in validations if item.usage_type == "supporting" and item.valid and item.citation]
    valid_contradictions = [item for item in validations if item.usage_type == "contradicting" and item.valid and item.citation]
    citations = [item.citation for item in valid_support + valid_contradictions if item.citation]
    source_limitations = [
        item for item in context["limitations"] if "source" in item.lower() or "independent" in item.lower() or "policy" in item.lower()
    ]
    sections = [
        _direct_answer_section(direct_answer),
        _supported_claims_section(context, valid_support),
        _contradictions_section(context, valid_contradictions),
    ]
    community_section = _community_section(context, direct_answer)
    if community_section:
        sections.append(community_section)
    sections.extend(
        [
            _uncertainty_section(context, uncertainties),
            _confidence_signal_section(context),
            _sources_section(citations),
        ]
    )
    return AskAnswer(
        answer="\n\n".join(sections),
        directAnswer=direct_answer,
        confidenceScore=context["confidence"]["score"],
        confidenceBand=context["confidence"]["band"],
        signalScore=context["signal"]["score"],
        signalBand=context["signal"]["band"],
        claims=context["claims"],
        supportingEvidence=[
            item
            for item in context["supportingEvidence"]
            if str(item["id"]) in {str(validation.evidence.id) for validation in valid_support}
        ],
        contradictingEvidence=context["contradictingEvidence"],
        evidenceGaps=context["evidenceGaps"],
        sourceLimitations=source_limitations,
        uncertainties=uncertainties,
        citations=citations,
        graphTraceId=context["traceId"],
        retrievalTraceId=context["traceId"],
    )


def _direct_answer_section(direct_answer: DirectAnswerMode) -> str:
    if direct_answer == DirectAnswerMode.supported:
        body = "The retrieved graph evidence supports the claim."
    elif direct_answer == DirectAnswerMode.disputed:
        body = "The retrieved graph evidence is disputed or contradicted."
    elif direct_answer == DirectAnswerMode.signal_only:
        body = "The retrieved context is signal-only and does not confirm the fact."
    elif direct_answer == DirectAnswerMode.unsupported:
        body = "This question is outside the supported Ask AI scope."
    elif direct_answer == DirectAnswerMode.mixed:
        body = "The retrieved graph evidence is mixed."
    else:
        body = "Insufficient evidence in the retrieved graph context."
    return f"Direct Answer\n{body}"


def _supported_claims_section(context: dict, valid_support: list[CitationValidation]) -> str:
    if not valid_support:
        return "Evidence Supported Claims\nNo retrieved supporting claim has a valid supporting citation."
    claim_ids = {item.evidence.claim_id for item in valid_support}
    claims = [claim["text"] for claim in context["claims"] if claim["id"] in claim_ids]
    lines = [f"- {claim}" for claim in claims]
    return "Evidence Supported Claims\n" + "\n".join(lines)


def _contradictions_section(context: dict, valid_contradictions: list[CitationValidation]) -> str:
    if not context["contradictingEvidence"]:
        return "Contradicting or Limiting Evidence\nNo contradicting evidence was retrieved."
    lines = []
    for item in context["contradictingEvidence"]:
        prefix = (
            "valid contradiction"
            if any(str(validation.evidence.id) == str(item["id"]) for validation in valid_contradictions)
            else "limiting evidence"
        )
        lines.append(f"- {prefix}: {item['evidenceText']}")
    return "Contradicting or Limiting Evidence\n" + "\n".join(lines)


def _community_section(context: dict, direct_answer: DirectAnswerMode) -> str | None:
    community_evidence = [
        item
        for item in context["supportingEvidence"]
        + context["contradictingEvidence"]
        + context["mentionsOnlyEvidence"]
        + context["contextEvidence"]
        if item["source"]["sourceType"] in {"forum", "social"} or item["supportType"] in {"mentions", "context"}
    ]
    if not community_evidence and direct_answer != DirectAnswerMode.signal_only:
        return None
    lines = ["Community signal is not factual confirmation."]
    lines.extend(f"- {item['evidenceText']}" for item in community_evidence)
    return "Community Signals\n" + "\n".join(lines)


def _uncertainty_section(context: dict, uncertainties: list[str]) -> str:
    lines = list(uncertainties)
    if not lines:
        lines = ["No additional uncertainty was retrieved beyond normal source/citation limits."]
    return "Evidence Gaps / Uncertainty\n" + "\n".join(f"- {item}" for item in lines)


def _confidence_signal_section(context: dict) -> str:
    confidence = context["confidence"]
    signal = context["signal"]
    return (
        "Confidence / Signal Note\n"
        f"Confidence: {confidence['score']:.1f} ({confidence['band']}) - {confidence['explanation']}\n"
        f"Signal: {signal['score']:.1f} ({signal['band']}) - {signal['explanation']}"
    )


def _sources_section(citations: list[Citation]) -> str:
    if not citations:
        return "Sources\nNo valid supporting source citation is available."
    lines = [f"- {citation.sourceName}: evidence {citation.evidenceId}" for citation in citations]
    return "Sources\n" + "\n".join(lines)
