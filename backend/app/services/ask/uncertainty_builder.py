from app.services.ask.ask_schemas import DirectAnswerMode


def build_uncertainties(context: dict, direct_answer: DirectAnswerMode, insufficiency_reasons: list[str]) -> list[str]:
    uncertainties = []
    uncertainties.extend(insufficiency_reasons)
    for gap in context.get("evidenceGaps", []):
        if gap["status"] == "open":
            uncertainties.append(gap["description"])
    if context.get("mentionsOnlyEvidence"):
        uncertainties.append("Mentions-only evidence was retrieved but is not support.")
    if context.get("contextEvidence"):
        uncertainties.append("Context evidence was retrieved but is not support.")
    if direct_answer == DirectAnswerMode.signal_only:
        uncertainties.append("Community or activity signal is not factual confirmation.")
    if context["confidence"]["score"] < 65:
        uncertainties.append(context["confidence"]["explanation"])
    return list(dict.fromkeys(item for item in uncertainties if item))
