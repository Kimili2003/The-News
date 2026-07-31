"""Query-driven discovery dispatcher.

The traditional pipeline iterates over `Source` rows in the registry and
fetches each one. That works when the universe of sources is known in
advance, but the user's topic may be anything from "具身智能" to "加拿大移民
政策" to "NVIDIA earnings". For those we need to *search* multiple universal
endpoints with the user's query.

This module:
  * Maps a user-selectable **category** (news / encyclopedia / forum / academic
    / github) to a connector function plus a per-category `Source` row that we
    auto-create on first use.
  * For each requested (category, query) pair, executes the connector live,
    normalizes results into RawItems, and stores them with
    ``data_origin=real_ingestion``.
  * Stores bounded query/provider observations on the TopicRunRawItem binding,
    keeping run-specific search history out of the global RawItem record.

The category sources we create are flagged as ``[DISCOVERY]`` and live in the
SourceRegistry with conservative evidence policy. Aggregators, encyclopedias,
and community sources provide context or signals and cannot confirm facts on
their own. Ephemeral/run ownership is recorded on TopicRunRawItem bindings,
never on the globally reusable RawItem.
"""

from __future__ import annotations

import logging
import threading
import time
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
from typing import Callable

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    ClaimStatus,
    DataOrigin,
    EvidenceLevel,
    IngestionMethod,
    Source,
    SourceRegistry,
    SourceType,
    TopicRun,
    TopicRunRawItem,
    TosRiskLevel,
)
from app.services.ingestion import (
    arxiv_connector,
    github_issues_connector,
    github_search_connector,
    google_news_connector,
    hackernews_search_connector,
    huggingface_connector,
    normalizer,
    reddit_search_connector,
    sanitizer,
    semantic_scholar_connector,
    wikipedia_connector,
)
from app.services.ingestion.evidence_role import derive_role
from app.services.ingestion.types import ConnectorResult, FetchedItem

logger = logging.getLogger(__name__)

DISCOVERY_MAX_WORKERS = 6
DISCOVERY_MAX_QUERIES_PER_CATEGORY = 3
DISCOVERY_MAX_TASKS = 24
DISCOVERY_MAX_ITEMS = 32
DISCOVERY_TIME_BUDGET_SECONDS = 30.0
DISCOVERY_GLOBAL_NETWORK_SLOTS = 12
DISCOVERY_MAX_OBSERVATIONS_PER_BINDING = 8
DISCOVERY_MAX_ITEM_ERROR_DETAILS = 20
DISCOVERY_MAX_QUERY_CHARS = 240
DISCOVERY_MAX_PROVIDER_CHARS = 80
_DISCOVERY_EXECUTOR: ThreadPoolExecutor | None = None
_DISCOVERY_EXECUTOR_LOCK = threading.Lock()


def startup_discovery_executor() -> None:
    global _DISCOVERY_EXECUTOR
    with _DISCOVERY_EXECUTOR_LOCK:
        if _DISCOVERY_EXECUTOR is None:
            _DISCOVERY_EXECUTOR = ThreadPoolExecutor(
                max_workers=DISCOVERY_GLOBAL_NETWORK_SLOTS,
                thread_name_prefix="topic-discovery",
            )


def shutdown_discovery_executor() -> None:
    global _DISCOVERY_EXECUTOR
    with _DISCOVERY_EXECUTOR_LOCK:
        executor, _DISCOVERY_EXECUTOR = _DISCOVERY_EXECUTOR, None
    if executor is not None:
        executor.shutdown(wait=True, cancel_futures=True)


def _discovery_executor() -> ThreadPoolExecutor:
    startup_discovery_executor()
    with _DISCOVERY_EXECUTOR_LOCK:
        if _DISCOVERY_EXECUTOR is None:  # pragma: no cover - startup guard
            raise RuntimeError("Discovery worker pool is unavailable.")
        return _DISCOVERY_EXECUTOR


@dataclass(frozen=True)
class CategorySpec:
    label: str
    source_name: str
    source_type: SourceType
    ingestion_method: IngestionMethod
    evidence_level: EvidenceLevel
    can_confirm_facts: bool
    max_claim_status_allowed: ClaimStatus
    confirmation_scope: str
    domain_expertise: tuple[str, ...]
    tos_risk: TosRiskLevel
    max_queries: int
    fetch: Callable[..., ConnectorResult]
    is_ready: Callable[[], bool] | None = None
    configuration_hint: str | None = None


@dataclass(frozen=True)
class PersistOutcome:
    raw_created: bool
    binding_created: bool


CATEGORIES: dict[str, CategorySpec] = {
    "news": CategorySpec(
        label="News (Google News)",
        source_name="[DISCOVERY] Google News",
        source_type=SourceType.news,
        ingestion_method=IngestionMethod.rss,
        evidence_level=EvidenceLevel.independent_report,
        # An aggregator result is a report, not primary confirmation. The
        # publisher URL remains available for citation and corroboration.
        can_confirm_facts=False,
        max_claim_status_allowed=ClaimStatus.supported,
        confirmation_scope="reported_claims_only",
        domain_expertise=("news", "current_events", "reported_claims"),
        tos_risk=TosRiskLevel.unknown,
        max_queries=2,
        fetch=google_news_connector.fetch,
    ),
    "encyclopedia": CategorySpec(
        label="Encyclopedia (Wikipedia)",
        source_name="[DISCOVERY] Wikipedia",
        source_type=SourceType.academic,
        ingestion_method=IngestionMethod.api,
        evidence_level=EvidenceLevel.expert_analysis,
        can_confirm_facts=False,
        max_claim_status_allowed=ClaimStatus.supported,
        confirmation_scope="none",
        domain_expertise=("encyclopedia", "background_context"),
        tos_risk=TosRiskLevel.low,
        max_queries=1,
        fetch=wikipedia_connector.fetch,
    ),
    "forum": CategorySpec(
        label="Forum (Reddit OAuth)",
        source_name="[DISCOVERY] Reddit search",
        source_type=SourceType.forum,
        ingestion_method=IngestionMethod.api,
        evidence_level=EvidenceLevel.community_signal,
        can_confirm_facts=False,
        max_claim_status_allowed=ClaimStatus.unverified,
        confirmation_scope="signal_only",
        domain_expertise=("community_discussion", "social_signal"),
        tos_risk=TosRiskLevel.low,
        max_queries=1,
        fetch=reddit_search_connector.fetch,
        is_ready=reddit_search_connector.credentials_configured,
        configuration_hint=("Set REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET in the backend environment."),
    ),
    "hackernews": CategorySpec(
        label="Tech forum (Hacker News)",
        source_name="[DISCOVERY] Hacker News",
        source_type=SourceType.forum,
        ingestion_method=IngestionMethod.api,
        evidence_level=EvidenceLevel.community_signal,
        can_confirm_facts=False,
        max_claim_status_allowed=ClaimStatus.unverified,
        confirmation_scope="signal_only",
        domain_expertise=("technology_discussion", "community_signal"),
        tos_risk=TosRiskLevel.low,
        max_queries=2,
        fetch=hackernews_search_connector.fetch,
    ),
    "academic": CategorySpec(
        label="Academic (arXiv)",
        source_name="[DISCOVERY] arXiv",
        source_type=SourceType.academic,
        ingestion_method=IngestionMethod.api,
        evidence_level=EvidenceLevel.primary_record,
        can_confirm_facts=True,
        max_claim_status_allowed=ClaimStatus.confirmed,
        confirmation_scope="academic_claims_only",
        domain_expertise=(
            "academic",
            "paper",
            "research",
            "benchmark",
            "technical_benchmark",
        ),
        tos_risk=TosRiskLevel.low,
        # The arXiv legacy API permits one connection and one request every
        # three seconds. One focused query keeps the topic crawl both compliant
        # and responsive; the connector also enforces a process-wide limiter.
        max_queries=1,
        fetch=arxiv_connector.search,
    ),
    "github": CategorySpec(
        label="GitHub repositories",
        source_name="[DISCOVERY] GitHub",
        source_type=SourceType.github,
        ingestion_method=IngestionMethod.api,
        evidence_level=EvidenceLevel.primary_record,
        can_confirm_facts=True,
        max_claim_status_allowed=ClaimStatus.confirmed,
        confirmation_scope="repository_activity_only",
        domain_expertise=(
            "repository",
            "release",
            "repository_activity",
            "github",
        ),
        tos_risk=TosRiskLevel.low,
        max_queries=2,
        fetch=github_search_connector.fetch,
    ),
    "semantic_scholar": CategorySpec(
        label="Academic index (Semantic Scholar + OpenAlex)",
        # Retain the established row name so upgrades tighten the existing
        # Semantic Scholar registry policy instead of leaving a permissive
        # orphan row and creating a second source.
        source_name="[DISCOVERY] Semantic Scholar",
        source_type=SourceType.academic,
        ingestion_method=IngestionMethod.api,
        evidence_level=EvidenceLevel.expert_analysis,
        can_confirm_facts=False,
        max_claim_status_allowed=ClaimStatus.supported,
        confirmation_scope="none",
        domain_expertise=("academic", "paper", "research", "bibliographic_index"),
        tos_risk=TosRiskLevel.low,
        max_queries=1,
        fetch=semantic_scholar_connector.fetch,
    ),
    "huggingface": CategorySpec(
        label="Models (Hugging Face)",
        source_name="[DISCOVERY] Hugging Face",
        source_type=SourceType.github,
        ingestion_method=IngestionMethod.api,
        evidence_level=EvidenceLevel.primary_record,
        can_confirm_facts=True,
        max_claim_status_allowed=ClaimStatus.confirmed,
        confirmation_scope="repository_activity_only",
        domain_expertise=(
            "model",
            "model_artifact",
            "repository_activity",
            "github",
        ),
        tos_risk=TosRiskLevel.low,
        max_queries=1,
        fetch=huggingface_connector.fetch,
    ),
    "github_issues": CategorySpec(
        label="GitHub Issues (engineering signal)",
        source_name="[DISCOVERY] GitHub Issues",
        source_type=SourceType.github,
        ingestion_method=IngestionMethod.api,
        evidence_level=EvidenceLevel.community_signal,
        can_confirm_facts=False,
        max_claim_status_allowed=ClaimStatus.unverified,
        confirmation_scope="signal_only",
        domain_expertise=(
            "repository_issue",
            "engineering_signal",
            "community_signal",
        ),
        tos_risk=TosRiskLevel.low,
        max_queries=1,
        fetch=github_issues_connector.fetch,
    ),
}


def list_categories() -> list[dict]:
    return [
        {
            "key": k,
            "label": s.label,
            "sourceType": s.source_type.value,
            "evidenceLevel": s.evidence_level.value,
            "canConfirmFacts": s.can_confirm_facts,
            "maxClaimStatusAllowed": s.max_claim_status_allowed.value,
            "confirmationScope": s.confirmation_scope,
            "domainExpertise": list(s.domain_expertise),
            "maxQueries": s.max_queries,
            "ready": s.is_ready() if s.is_ready is not None else True,
            "configurationHint": s.configuration_hint,
        }
        for k, s in CATEGORIES.items()
    ]


def _ensure_source(db: Session, spec: CategorySpec) -> Source:
    """Get or create the discovery source and keep its policy current.

    Discovery registry rows are application-owned records. Synchronizing them
    here prevents an upgraded database from retaining an older, more
    permissive policy after the code has tightened a category.
    """
    source = db.query(Source).filter(Source.name == spec.source_name).one_or_none()
    if source is None:
        source = Source(
            name=spec.source_name,
            url=f"https://discovery.local/{spec.source_type.value}",
            source_type=spec.source_type,
            reliability_score=70 if spec.can_confirm_facts else 40,
            domain_expertise=list(spec.domain_expertise),
        )
        db.add(source)
        db.flush()
    source.source_type = spec.source_type
    source.reliability_score = 70 if spec.can_confirm_facts else 40
    source.domain_expertise = list(spec.domain_expertise)
    registry = source.registry
    if registry is None:
        registry = SourceRegistry(
            source_id=source.id,
            source_type=spec.source_type,
            evidence_level=spec.evidence_level,
            reliability_prior=70 if spec.can_confirm_facts else 40,
            can_confirm_facts=spec.can_confirm_facts,
            can_generate_signals=True,
            requires_corroboration=not spec.can_confirm_facts,
            max_claim_status_allowed=spec.max_claim_status_allowed,
            confirmation_scope=spec.confirmation_scope,
            domain_expertise=list(spec.domain_expertise),
            ingestion_method=spec.ingestion_method,
            tos_risk_level=spec.tos_risk,
        )
        db.add(registry)
        db.flush()
        db.refresh(source)
    else:
        registry.source_type = spec.source_type
        registry.evidence_level = spec.evidence_level
        registry.reliability_prior = 70 if spec.can_confirm_facts else 40
        registry.can_confirm_facts = spec.can_confirm_facts
        registry.can_generate_signals = True
        registry.requires_corroboration = not spec.can_confirm_facts
        registry.max_claim_status_allowed = spec.max_claim_status_allowed
        registry.confirmation_scope = spec.confirmation_scope
        registry.domain_expertise = list(spec.domain_expertise)
        registry.ingestion_method = spec.ingestion_method
        registry.tos_risk_level = spec.tos_risk
        db.flush()
    return source


def discover_for_topic_run(
    db: Session,
    *,
    topic_run: TopicRun,
    categories: list[str],
    queries: list[str],
    per_query_limit: int = 8,
    time_budget_seconds: float = DISCOVERY_TIME_BUDGET_SECONDS,
    on_progress: Callable[[dict], None] | None = None,
) -> dict:
    """Run discovery for the chosen categories against the topic's queries.

    Returns a summary dict consumable by the audit logger and the SSE stream.
    """
    if not categories:
        return {
            "requested": [],
            "items_created": 0,
            "skipped": [],
            "errors": [],
            "duration_seconds": 0.0,
        }

    if not get_settings().real_ingestion_enabled:
        reason = "REAL_INGESTION_ENABLED is false; query discovery was skipped without network or database writes."
        return {
            "requested": categories,
            "items_created": 0,
            "skipped": [{"source": category, "query": None, "reason": reason} for category in categories],
            "errors": [],
            "write_blocked": True,
            "duration_seconds": 0.0,
        }

    unique_queries = [q for q in dict.fromkeys(queries) if q.strip()]
    if not unique_queries:
        return {
            "requested": categories,
            "items_created": 0,
            "skipped": [],
            "errors": ["empty query list"],
            "duration_seconds": 0.0,
        }

    items_created = 0
    raw_items_created = 0
    reused_items_bound = 0
    item_error_count = 0
    item_error_details: list[dict] = []
    skipped: list[dict] = []
    errors = [f"unknown discovery category: {category}" for category in categories if category not in CATEGORIES]
    chosen_pairs: list[tuple[str, CategorySpec]] = []
    for category in dict.fromkeys(categories):
        spec = CATEGORIES.get(category)
        if spec is None:
            continue
        readiness = getattr(spec, "is_ready", None)
        if readiness is not None and not readiness():
            skipped.append(
                {
                    "source": spec.source_name,
                    "query": None,
                    "reason": (getattr(spec, "configuration_hint", None) or "source is not configured"),
                }
            )
            continue
        chosen_pairs.append((category, spec))
    selected_queries = unique_queries[:DISCOVERY_MAX_QUERIES_PER_CATEGORY]
    sources = {category: _ensure_source(db, spec) for category, spec in chosen_pairs}
    queries_by_category = {
        category: selected_queries[
            : max(
                0,
                min(
                    int(
                        getattr(
                            spec,
                            "max_queries",
                            DISCOVERY_MAX_QUERIES_PER_CATEGORY,
                        )
                    ),
                    DISCOVERY_MAX_QUERIES_PER_CATEGORY,
                ),
            )
        ]
        for category, spec in chosen_pairs
    }
    all_tasks = [
        (category, spec, query)
        for query_index, query in enumerate(selected_queries)
        for category, spec in chosen_pairs
        if query_index < len(queries_by_category[category])
    ]
    tasks = all_tasks[:DISCOVERY_MAX_TASKS]
    for category, spec, query in all_tasks[DISCOVERY_MAX_TASKS:]:
        skipped.append(
            {
                "source": spec.source_name,
                "query": query,
                "reason": f"discovery task cap reached ({DISCOVERY_MAX_TASKS})",
            }
        )
    total_tasks = len(tasks)
    completed_tasks = 0
    started = time.monotonic()
    deadline = started + max(0.1, time_budget_seconds)
    category_counts = {category: 0 for category, _ in chosen_pairs}
    category_limits: dict[str, int] = {}
    if chosen_pairs:
        base_limit, extra_slots = divmod(DISCOVERY_MAX_ITEMS, len(chosen_pairs))
        category_limits = {category: base_limit + (1 if index < extra_slots else 0) for index, (category, _) in enumerate(chosen_pairs)}
    capped_categories: set[str] = set()

    def _safe_fetch(spec: CategorySpec, query: str) -> ConnectorResult:
        if time.monotonic() >= deadline:
            return ConnectorResult(
                items=[],
                skipped=True,
                message="discovery time budget expired before fetch",
            )
        try:
            return spec.fetch(query, limit=per_query_limit)
        except Exception as exc:  # noqa: BLE001 - one remote source must not fail the run.
            return ConnectorResult(
                items=[],
                skipped=True,
                message=sanitizer.exception_category(
                    exc,
                    operation="connector_failed",
                ),
            )

    pending: set[Future] = set()
    future_context: dict[Future, tuple[str, CategorySpec, str]] = {}
    task_iterator = iter(tasks)

    def _submit_available() -> None:
        while len(pending) < DISCOVERY_MAX_WORKERS:
            try:
                category, spec, query = next(task_iterator)
            except StopIteration:
                return
            future = _discovery_executor().submit(_safe_fetch, spec, query)
            pending.add(future)
            future_context[future] = (category, spec, query)

    try:
        _submit_available()

        while pending:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            done, still_pending = wait(
                pending,
                timeout=min(0.5, remaining),
                return_when=FIRST_COMPLETED,
            )
            pending = still_pending
            for future in done:
                category, spec, query = future_context[future]
                completed_tasks += 1
                result = future.result()
                if result.skipped or not result.items:
                    skipped.append(
                        {
                            "source": spec.source_name,
                            "query": query,
                            "reason": (sanitizer.sanitize_diagnostic_message(result.message) or "no items"),
                        }
                    )
                else:
                    source = sources[category]
                    for item in result.items:
                        if category_counts[category] >= category_limits[category]:
                            if category not in capped_categories:
                                skipped.append(
                                    {
                                        "source": spec.source_name,
                                        "query": query,
                                        "reason": (f"per-category item cap reached ({category_limits[category]})"),
                                    }
                                )
                                capped_categories.add(category)
                            break
                        try:
                            with db.begin_nested():
                                outcome = _persist_item(
                                    db,
                                    topic_run=topic_run,
                                    source=source,
                                    category=category,
                                    query=query,
                                    item=item,
                                )
                        except Exception as exc:  # noqa: BLE001
                            # A malformed remote result or a concurrent
                            # uniqueness conflict must not invalidate the
                            # caller's Session or discard other source results.
                            item_error_count += 1
                            if len(item_error_details) < DISCOVERY_MAX_ITEM_ERROR_DETAILS:
                                item_error_details.append(
                                    {
                                        "source": spec.source_name,
                                        "query": query[:DISCOVERY_MAX_QUERY_CHARS],
                                        "errorType": type(exc).__name__,
                                    }
                                )
                            logger.warning(
                                "Discovery item persistence failed for %s (%s)",
                                category,
                                type(exc).__name__,
                                exc_info=True,
                            )
                            continue
                        if outcome.binding_created:
                            items_created += 1
                            category_counts[category] += 1
                            if outcome.raw_created:
                                raw_items_created += 1
                            else:
                                reused_items_bound += 1
                    db.flush()
                if on_progress is not None:
                    on_progress(
                        {
                            "completedTasks": completed_tasks,
                            "totalTasks": total_tasks,
                            "itemsCreated": items_created,
                            "source": spec.source_name,
                            "query": query,
                        }
                    )
            _submit_available()
    finally:
        if pending:
            for future in pending:
                category, spec, query = future_context[future]
                future.cancel()
                skipped.append(
                    {
                        "source": spec.source_name,
                        "query": query,
                        "reason": f"discovery time budget exceeded ({time_budget_seconds:g}s)",
                    }
                )
        for category, spec, query in tasks[len(future_context) :]:
            skipped.append(
                {
                    "source": spec.source_name,
                    "query": query,
                    "reason": (f"discovery time budget exceeded before scheduling ({time_budget_seconds:g}s)"),
                }
            )
    duration = round(time.monotonic() - started, 3)
    if items_created >= DISCOVERY_MAX_ITEMS:
        skipped.append(
            {
                "source": "discovery",
                "query": None,
                "reason": f"topic item cap reached ({DISCOVERY_MAX_ITEMS})",
            }
        )
    db.flush()
    return {
        "requested": categories,
        "queries": selected_queries,
        "queries_by_category": queries_by_category,
        "tasks_available": len(all_tasks),
        "tasks_total": total_tasks,
        "tasks_submitted": len(future_context),
        "tasks_completed": completed_tasks,
        "tasks_omitted": max(0, len(all_tasks) - total_tasks),
        "items_created": items_created,
        "raw_items_created": raw_items_created,
        "reused_items_bound": reused_items_bound,
        "item_error_count": item_error_count,
        "item_error_details": item_error_details,
        "item_error_details_truncated": (item_error_count > len(item_error_details)),
        "items_by_category": category_counts,
        "skipped": skipped,
        "errors": errors,
        "duration_seconds": duration,
        "time_budget_seconds": time_budget_seconds,
    }


def _persist_item(
    db: Session,
    *,
    topic_run: TopicRun,
    source: Source,
    category: str,
    query: str,
    item: FetchedItem,
) -> PersistOutcome:
    """Normalize one result and bind it to this run at most once.

    Query discovery and registered-source ingestion share the same canonical
    URL, content hash, field limits, and safe-link validation.
    """
    if not get_settings().real_ingestion_enabled:
        logger.warning(
            "Blocked discovery RawItem write while REAL_INGESTION_ENABLED=false",
            extra={"topic_run_id": str(topic_run.id)},
        )
        return PersistOutcome(False, False)
    raw, raw_created, _ = normalizer.normalize_and_store(
        db,
        source=source,
        item=item,
        data_origin=DataOrigin.real_ingestion,
    )

    already = (
        db.query(TopicRunRawItem)
        .filter(
            TopicRunRawItem.topic_run_id == topic_run.id,
            TopicRunRawItem.raw_item_id == raw.id,
        )
        .one_or_none()
    )
    role = derive_role(raw.source, raw.source.registry)
    metadata = dict(raw.ingestion_metadata or {})
    item_metadata = item.metadata if isinstance(item.metadata, dict) else {}
    for run_specific_key in (
        "discoveryCategory",
        "discoveryQuery",
        "discoveryObservations",
        "ephemeral",
    ):
        metadata.pop(run_specific_key, None)
    metadata.update(
        {
            "publisher": metadata.get("publisher") or item_metadata.get("publisher"),
            "evidenceRole": role.as_dict(),
            "evidenceLevel": (raw.source.registry.evidence_level.value if raw.source.registry else None),
        }
    )
    raw.ingestion_metadata = metadata
    observation = _discovery_observation(
        category=category,
        query=query,
        source=source,
        item_metadata=item_metadata,
    )

    if already is not None:
        binding_metadata = _merge_discovery_metadata(
            already.discovery_metadata,
            observation,
        )
        binding_metadata["ephemeral"] = True
        already.discovery_metadata = binding_metadata
        if not already.discovery_query:
            already.discovery_query = observation["query"]
        db.flush()
        return PersistOutcome(raw_created, False)

    binding_metadata = _merge_discovery_metadata(None, observation)
    binding_metadata["ephemeral"] = True
    db.add(
        TopicRunRawItem(
            topic_run_id=topic_run.id,
            raw_item_id=raw.id,
            relevance_score=70,
            discovery_query=observation["query"],
            discovery_metadata=binding_metadata,
            source_id=raw.source_id,
        )
    )
    db.flush()
    return PersistOutcome(raw_created, True)


def _discovery_observation(
    *,
    category: str,
    query: str,
    source: Source,
    item_metadata: dict,
) -> dict:
    provider_value = item_metadata.get("discovery") or item_metadata.get("connector")
    provider = str(provider_value).strip()[:DISCOVERY_MAX_PROVIDER_CHARS] if isinstance(provider_value, (str, int, float, bool)) else None
    observation = {
        "category": category.strip()[:64],
        "query": query.strip()[:DISCOVERY_MAX_QUERY_CHARS],
        "connectorSourceId": str(source.id),
    }
    if provider:
        observation["provider"] = provider
    return observation


def _merge_discovery_metadata(
    existing: dict | None,
    observation: dict,
) -> dict:
    """Append one bounded, run-scoped discovery observation."""
    metadata = dict(existing) if isinstance(existing, dict) else {}
    raw_observations = metadata.get("observations")
    observations = (
        [value for value in raw_observations if isinstance(value, dict)][:DISCOVERY_MAX_OBSERVATIONS_PER_BINDING]
        if isinstance(raw_observations, list)
        else []
    )
    try:
        observation_count = max(
            int(metadata.get("observationCount") or 0),
            len(observations),
        )
    except (TypeError, ValueError):
        observation_count = len(observations)

    is_new = observation not in observations
    truncated = bool(metadata.get("observationsTruncated"))
    if is_new:
        observation_count += 1
        if len(observations) < DISCOVERY_MAX_OBSERVATIONS_PER_BINDING:
            observations.append(observation)
        else:
            truncated = True

    metadata.update(
        {
            "observations": observations,
            "observationCount": observation_count,
            "observationsTruncated": truncated,
        }
    )
    return metadata
