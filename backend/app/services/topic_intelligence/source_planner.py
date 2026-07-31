from app.models import Source, SourcePlan, TopicRun
from app.models.enums import SourceType
from app.services.ingestion.source_policy_guard import evaluate_source_for_ingestion


def build_source_plan(topic_run: TopicRun, *, requested_source_types: list[SourceType] | None = None) -> SourcePlan:
    # ``None`` preserves the administrative "all registered sources" use
    # case. An explicit empty list means the topic run selected only query
    # discovery categories and must not crawl every Source row in the
    # database.
    requested = None if requested_source_types is None else set(requested_source_types)
    if requested == set():
        return SourcePlan(
            topic_run_id=topic_run.id,
            allowed_source_ids=[],
            blocked_source_ids=[],
            source_types=[],
            policy_reasons={},
            plan_metadata={
                "usesSourceRegistry": True,
                "usesSourceUsagePolicy": True,
                "blockedSourcesDocumented": True,
                "registeredSourcesSkipped": True,
                "reason": "no_registered_source_types_requested",
            },
        )
    allowed: list[str] = []
    blocked: list[str] = []
    source_types: set[str] = set()
    reasons: dict[str, dict] = {}
    for source in topic_run_session_sources(topic_run):
        if source.name.startswith("[DEV SEED]"):
            blocked.append(str(source.id))
            reasons[str(source.id)] = {"sourceName": source.name, "decision": "blocked", "reason": "seed_source_excluded"}
            continue
        if source.name.startswith("[DISCOVERY]"):
            blocked.append(str(source.id))
            reasons[str(source.id)] = {
                "sourceName": source.name,
                "decision": "blocked",
                "reason": "discovery_source_managed_by_dispatcher",
            }
            continue
        if requested is not None and source.source_type not in requested:
            blocked.append(str(source.id))
            reasons[str(source.id)] = {"sourceName": source.name, "decision": "blocked", "reason": "source_type_not_requested"}
            continue
        decision = evaluate_source_for_ingestion(source)
        source_types.add(source.source_type.value)
        if decision.allowed:
            allowed.append(str(source.id))
        else:
            blocked.append(str(source.id))
        reasons[str(source.id)] = {
            "sourceName": source.name,
            "decision": "allowed" if decision.allowed else "blocked",
            "reason": decision.reason,
            "canConfirmFacts": decision.can_confirm_facts,
            "canGenerateSignals": decision.can_generate_signal,
            "ingestionMethod": decision.ingestion_method.value if decision.ingestion_method else None,
            "tosRiskLevel": decision.tos_risk_level.value if decision.tos_risk_level else None,
        }
    return SourcePlan(
        topic_run_id=topic_run.id,
        allowed_source_ids=allowed,
        blocked_source_ids=blocked,
        source_types=sorted(source_types),
        policy_reasons=reasons,
        plan_metadata={
            "usesSourceRegistry": True,
            "usesSourceUsagePolicy": True,
            "blockedSourcesDocumented": True,
        },
    )


def topic_run_session_sources(topic_run: TopicRun) -> list[Source]:
    # SQLAlchemy relationship-less helper; the TopicRun object is attached to the active session.
    session = getattr(topic_run, "_sa_instance_state").session
    return session.query(Source).order_by(Source.created_at.asc()).all()
