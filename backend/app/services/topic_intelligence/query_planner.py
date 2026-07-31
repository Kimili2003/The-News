from app.models import QueryPlan, TopicRun

EMBODIED_INTELLIGENCE_EXPANSIONS = [
    "具身智能",
    "embodied intelligence",
    "embodied AI",
    "robotics foundation models",
    "vision-language-action models",
    "robot learning",
    "sim-to-real robotics",
    "humanoid robot AI",
]


def normalize_topic(topic: str) -> str:
    return " ".join(topic.strip().split())


def detect_language(topic: str) -> str:
    return "zh" if any("\u4e00" <= char <= "\u9fff" for char in topic) else "en"


def build_query_plan(topic_run: TopicRun) -> QueryPlan:
    normalized = normalize_topic(topic_run.topic)
    language = detect_language(normalized)
    lower = normalized.lower()
    embodied_markers = (
        "embodied intelligence",
        "embodied ai",
        "embodied robot",
        "vision-language-action",
        "vla model",
        "humanoid robot",
        "robotics foundation model",
        "具身智能",
        "人形机器人",
    )
    if any(marker in lower for marker in embodied_markers):
        expanded = list(dict.fromkeys([normalized, *EMBODIED_INTELLIGENCE_EXPANSIONS]))
        category = "robotics_ai"
        entity_hints = ["embodied intelligence", "robotics", "VLA models", "humanoid robots"]
    else:
        expanded = list(dict.fromkeys([normalized, lower]))
        category = "general_ai_tech_policy"
        entity_hints = [normalized]
    return QueryPlan(
        topic_run_id=topic_run.id,
        original_query=topic_run.topic,
        normalized_query=normalized,
        expanded_queries=expanded,
        language_variants=expanded,
        entity_hints=entity_hints,
        topic_category=category,
        plan_metadata={
            "language": language,
            "expansionIsEvidence": False,
            "boundary": "Expanded queries are retrieval hints only, not factual claims.",
        },
    )
