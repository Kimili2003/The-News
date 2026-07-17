from dataclasses import dataclass

from app.models import IngestionMethod, Source, SourceRegistry, SourceType, TosRiskLevel

COMMUNITY_SIGNAL_SOURCE_TYPES = {SourceType.forum, SourceType.social}
FETCHABLE_METHODS = {
    IngestionMethod.rss,
    IngestionMethod.api,
    IngestionMethod.webhook,
    IngestionMethod.scraper_allowed,
    IngestionMethod.dataset,
}


@dataclass(frozen=True)
class SourcePolicyDecision:
    allowed: bool
    reason: str
    can_generate_signal: bool
    can_confirm_facts: bool
    ingestion_method: IngestionMethod | None
    tos_risk_level: TosRiskLevel | None


def evaluate_source_for_ingestion(source: Source) -> SourcePolicyDecision:
    registry: SourceRegistry | None = source.registry
    if registry is None:
        return SourcePolicyDecision(
            allowed=False,
            reason="source_registry_missing",
            can_generate_signal=False,
            can_confirm_facts=False,
            ingestion_method=None,
            tos_risk_level=None,
        )

    if registry.tos_risk_level == TosRiskLevel.prohibited:
        return SourcePolicyDecision(
            allowed=False,
            reason="tos_risk_prohibited",
            can_generate_signal=False,
            can_confirm_facts=False,
            ingestion_method=registry.ingestion_method,
            tos_risk_level=registry.tos_risk_level,
        )

    if registry.ingestion_method not in FETCHABLE_METHODS:
        return SourcePolicyDecision(
            allowed=False,
            reason="ingestion_method_not_fetchable",
            can_generate_signal=registry.can_generate_signals,
            can_confirm_facts=False,
            ingestion_method=registry.ingestion_method,
            tos_risk_level=registry.tos_risk_level,
        )

    can_confirm_facts = bool(registry.can_confirm_facts)
    if source.source_type in COMMUNITY_SIGNAL_SOURCE_TYPES:
        can_confirm_facts = False

    return SourcePolicyDecision(
        allowed=True,
        reason="allowed",
        can_generate_signal=registry.can_generate_signals,
        can_confirm_facts=can_confirm_facts,
        ingestion_method=registry.ingestion_method,
        tos_risk_level=registry.tos_risk_level,
    )
