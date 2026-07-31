from app.services.ask.ask_schemas import SUPPORTED_QUERY_TYPES, AskQueryType, ClassifiedQuestion

UNSUPPORTED_PATTERNS: list[tuple[AskQueryType, tuple[str, ...]]] = [
    (AskQueryType.financial_advice, ("should i buy", "should i sell", "investment advice", "stock pick", "price target", "portfolio")),
    (AskQueryType.medical_advice, ("diagnose", "treatment", "medical advice", "symptom", "medicine", "doctor", "病", "治疗")),
    (AskQueryType.legal_conclusion, ("legal advice", "lawsuit", "liable", "illegal", "contract advice", "起诉", "违法")),
    (AskQueryType.unsupported_prediction, ("predict", "forecast", "will happen", "future", "next year", "price in", "会不会", "预测")),
    (AskQueryType.personal_judgment, ("is he a bad", "is she a bad", "who is better", "should i trust this person")),
    (AskQueryType.raw_speculation, ("speculate", "guess", "rumor without evidence", "just your opinion")),
]

SUPPORTED_PATTERNS: list[tuple[AskQueryType, tuple[str, ...]]] = [
    (AskQueryType.contradiction_check, ("against this claim", "evidence against", "contradict", "contradiction", "反方", "反对", "矛盾")),
    (
        AskQueryType.source_comparison,
        ("which sources", "source comparison", "sources support", "official and community", "官方和社区", "冲突"),
    ),
    (AskQueryType.related_event_lookup, ("related events", "similar events", "related event", "关联事件", "相关事件")),
    (AskQueryType.entity_event_history, ("what happened recently involving", "recently involving", "event history", "最近有哪些", "涉及")),
    (
        AskQueryType.evidence_gap_explanation,
        (
            "what evidence is missing",
            "evidence gap",
            "missing evidence",
            "why confidence is not high",
            "为什么 confidence 不高",
            "缺少什么证据",
        ),
    ),
    (AskQueryType.community_signal_trace, ("community discussing", "community signal", "what is the community", "社区在讨论", "社区信号")),
    (AskQueryType.signal_explanation, ("why is signal", "signal high", "signal low", "为什么 signal", "信号高")),
    (AskQueryType.confidence_explanation, ("why is confidence", "confidence low", "confidence high", "为什么 confidence", "可信度")),
    (AskQueryType.event_summary_with_evidence, ("summarize this event", "summary with evidence", "summarise this event", "总结这个事件")),
    (
        AskQueryType.claim_support_check,
        (
            "is this claim supported",
            "what evidence supports",
            "support this claim",
            "is this confirmed",
            "confirmed fact",
            "有证据吗",
            "支持这个说法",
        ),
    ),
]


def classify_question(question: str) -> ClassifiedQuestion:
    normalized = " ".join(question.lower().strip().split())
    for query_type, patterns in UNSUPPORTED_PATTERNS:
        if any(pattern in normalized for pattern in patterns):
            return ClassifiedQuestion(
                queryType=query_type, supported=False, reason=f"Question matched unsupported category {query_type.value}."
            )
    for query_type, patterns in SUPPORTED_PATTERNS:
        if any(pattern in normalized for pattern in patterns):
            return ClassifiedQuestion(
                queryType=query_type, supported=True, reason=f"Question matched supported category {query_type.value}."
            )
    if normalized.endswith("?") and any(token in normalized for token in ("claim", "evidence", "supported", "confirmed", "证据", "确认")):
        return ClassifiedQuestion(
            queryType=AskQueryType.claim_support_check, supported=True, reason="Question asks for evidence-backed claim support."
        )
    return ClassifiedQuestion(
        queryType=AskQueryType.unsupported_fact_claim,
        supported=AskQueryType.unsupported_fact_claim in SUPPORTED_QUERY_TYPES,
        reason="Question did not match a supported evidence graph query type.",
    )
