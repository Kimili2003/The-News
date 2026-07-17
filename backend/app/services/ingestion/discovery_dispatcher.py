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
  * Tags each RawItem with ``ingestion_metadata.discoveryCategory`` so the UI
    can show where it came from.

The category sources we create are flagged as ``[DISCOVERY]`` so a future
"clear ephemeral data" job can find them, and they live in the SourceRegistry
with ``can_confirm_facts=False`` by default (encyclopedia is set True since
Wikipedia is a primary record of sorts).
"""
from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy.orm import Session

from app.models import (
    DataOrigin,
    EvidenceLevel,
    IngestionMethod,
    RawItem,
    RawItemReviewStatus,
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
    github_releases_connector,
    google_news_connector,
    hackernews_search_connector,
    huggingface_connector,
    reddit_search_connector,
    semantic_scholar_connector,
    wikipedia_connector,
)
from app.services.ingestion.evidence_role import derive_role
from app.services.ingestion.types import ConnectorResult, FetchedItem

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CategorySpec:
    label: str
    source_name: str
    source_type: SourceType
    ingestion_method: IngestionMethod
    evidence_level: EvidenceLevel
    can_confirm_facts: bool
    tos_risk: TosRiskLevel
    fetch: callable  # type: ignore[type-arg]


CATEGORIES: dict[str, CategorySpec] = {
    "news": CategorySpec(
        label="News (Google News)",
        source_name="[DISCOVERY] Google News",
        source_type=SourceType.news,
        ingestion_method=IngestionMethod.rss,
        evidence_level=EvidenceLevel.independent_report,
        can_confirm_facts=True,
        tos_risk=TosRiskLevel.low,
        fetch=google_news_connector.fetch,
    ),
    "encyclopedia": CategorySpec(
        label="Encyclopedia (Wikipedia)",
        source_name="[DISCOVERY] Wikipedia",
        source_type=SourceType.academic,
        ingestion_method=IngestionMethod.api,
        evidence_level=EvidenceLevel.expert_analysis,
        can_confirm_facts=True,
        tos_risk=TosRiskLevel.low,
        fetch=wikipedia_connector.fetch,
    ),
    "forum": CategorySpec(
        label="Forum (Reddit)",
        source_name="[DISCOVERY] Reddit search",
        source_type=SourceType.forum,
        ingestion_method=IngestionMethod.api,
        evidence_level=EvidenceLevel.community_signal,
        can_confirm_facts=False,
        tos_risk=TosRiskLevel.low,
        fetch=reddit_search_connector.fetch,
    ),
    "hackernews": CategorySpec(
        label="Tech forum (Hacker News)",
        source_name="[DISCOVERY] Hacker News",
        source_type=SourceType.forum,
        ingestion_method=IngestionMethod.api,
        evidence_level=EvidenceLevel.community_signal,
        can_confirm_facts=False,
        tos_risk=TosRiskLevel.low,
        fetch=hackernews_search_connector.fetch,
    ),
    "academic": CategorySpec(
        label="Academic (arXiv)",
        source_name="[DISCOVERY] arXiv",
        source_type=SourceType.academic,
        ingestion_method=IngestionMethod.api,
        evidence_level=EvidenceLevel.primary_record,
        can_confirm_facts=True,
        tos_risk=TosRiskLevel.low,
        fetch=arxiv_connector.fetch,
    ),
    "github": CategorySpec(
        label="GitHub releases",
        source_name="[DISCOVERY] GitHub",
        source_type=SourceType.github,
        ingestion_method=IngestionMethod.api,
        evidence_level=EvidenceLevel.primary_record,
        can_confirm_facts=True,
        tos_risk=TosRiskLevel.low,
        fetch=github_releases_connector.fetch,
    ),
    "semantic_scholar": CategorySpec(
        label="Academic (Semantic Scholar)",
        source_name="[DISCOVERY] Semantic Scholar",
        source_type=SourceType.academic,
        ingestion_method=IngestionMethod.api,
        evidence_level=EvidenceLevel.primary_record,
        can_confirm_facts=True,
        tos_risk=TosRiskLevel.low,
        fetch=semantic_scholar_connector.fetch,
    ),
    "huggingface": CategorySpec(
        label="Models (Hugging Face)",
        source_name="[DISCOVERY] Hugging Face",
        source_type=SourceType.github,
        ingestion_method=IngestionMethod.api,
        evidence_level=EvidenceLevel.primary_record,
        can_confirm_facts=True,
        tos_risk=TosRiskLevel.low,
        fetch=huggingface_connector.fetch,
    ),
    "github_issues": CategorySpec(
        label="GitHub Issues (engineering signal)",
        source_name="[DISCOVERY] GitHub Issues",
        source_type=SourceType.github,
        ingestion_method=IngestionMethod.api,
        evidence_level=EvidenceLevel.community_signal,
        can_confirm_facts=False,
        tos_risk=TosRiskLevel.low,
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
        }
        for k, s in CATEGORIES.items()
    ]


def _ensure_source(db: Session, spec: CategorySpec) -> Source:
    """Get or create the discovery Source + SourceRegistry row."""
    source = db.query(Source).filter(Source.name == spec.source_name).one_or_none()
    if source is None:
        source = Source(
            name=spec.source_name,
            url=f"https://discovery.local/{spec.source_type.value}",
            source_type=spec.source_type,
            reliability_score=70 if spec.can_confirm_facts else 40,
        )
        db.add(source)
        db.flush()
    if source.registry is None:
        db.add(
            SourceRegistry(
                source_id=source.id,
                source_type=spec.source_type,
                evidence_level=spec.evidence_level,
                reliability_prior=70 if spec.can_confirm_facts else 40,
                can_confirm_facts=spec.can_confirm_facts,
                can_generate_signals=True,
                requires_corroboration=not spec.can_confirm_facts,
                ingestion_method=spec.ingestion_method,
                tos_risk_level=spec.tos_risk,
            )
        )
        db.flush()
        # Refresh so source.registry sees the newly-created row.
        db.refresh(source)
    return source


def _hash(*parts: str) -> str:
    h = hashlib.sha256()
    for p in parts:
        h.update(p.encode("utf-8"))
    return h.hexdigest()


def discover_for_topic_run(
    db: Session,
    *,
    topic_run: TopicRun,
    categories: list[str],
    queries: list[str],
    per_query_limit: int = 8,
) -> dict:
    """Run discovery for the chosen categories against the topic's queries.

    Returns a summary dict consumable by the audit logger and the SSE stream.
    """
    if not categories:
        return {"requested": [], "items_created": 0, "skipped": [], "errors": []}

    # Reset the per-run in-flight guard so re-runs of the same TopicRun start
    # fresh (e.g. an "Analyze again" flow could re-crawl).
    _BIND_IN_FLIGHT[str(topic_run.id)] = set()

    unique_queries = [q for q in dict.fromkeys(queries) if q.strip()]
    if not unique_queries:
        return {"requested": categories, "items_created": 0, "skipped": [], "errors": ["empty query list"]}

    chosen = [CATEGORIES[c] for c in categories if c in CATEGORIES]
    items_created = 0
    skipped: list[dict] = []
    errors: list[str] = []

    import concurrent.futures

    def _safe_fetch(spec_local, query_local, limit_local):
        """Run a connector with a hard wall-clock timeout.

        A flaky / blocked source (e.g. Reddit Cloudflare 403 + slow retries)
        must not stall the whole pipeline. 12s per call is plenty for the
        APIs we actually use.
        """
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
            future = ex.submit(spec_local.fetch, query_local, limit=limit_local)
            try:
                return future.result(timeout=12)
            except concurrent.futures.TimeoutError:
                return ConnectorResult(items=[], skipped=True, message="connector timed out (>12s)")
            except Exception as exc:  # noqa: BLE001
                return ConnectorResult(items=[], skipped=True, message=str(exc))

    for spec in chosen:
        source = _ensure_source(db, spec)
        for query in unique_queries[:4]:  # limit per category to keep load reasonable
            result: ConnectorResult = _safe_fetch(spec, query, per_query_limit)
            if result.skipped or not result.items:
                skipped.append({"source": spec.source_name, "query": query, "reason": result.message or "no items"})
                continue
            for item in result.items:
                created = _persist_item(db, topic_run=topic_run, source=source, query=query, item=item)
                if created:
                    items_created += 1
    db.flush()
    return {
        "requested": categories,
        "queries": unique_queries[:4],
        "items_created": items_created,
        "skipped": skipped,
        "errors": errors,
    }


_BIND_IN_FLIGHT: dict[str, set[str]] = {}


def _persist_item(
    db: Session,
    *,
    topic_run: TopicRun,
    source: Source,
    query: str,
    item: FetchedItem,
) -> bool:
    """Insert a RawItem + binding row. Skip duplicates by content hash.

    Uses an in-process per-topic-run guard so two queries finding the same
    RawItem in the same dispatcher invocation don't both try to insert a
    binding row (which would violate ``uq_topic_run_raw_item``).
    """
    if not item.url or not item.title:
        return False
    raw_hash = _hash(item.url, item.title)
    seen = _BIND_IN_FLIGHT.setdefault(str(topic_run.id), set())
    if raw_hash in seen:
        return False
    existing = db.query(RawItem).filter(RawItem.raw_hash == raw_hash).one_or_none()
    if existing is not None:
        seen.add(raw_hash)
        already = (
            db.query(TopicRunRawItem)
            .filter(
                TopicRunRawItem.topic_run_id == topic_run.id,
                TopicRunRawItem.raw_item_id == existing.id,
            )
            .one_or_none()
        )
        if already is None:
            db.add(
                TopicRunRawItem(
                    topic_run_id=topic_run.id,
                    raw_item_id=existing.id,
                    relevance_score=70,
                    discovery_query=query,
                    source_id=source.id,
                )
            )
            db.flush()
        return False

    seen.add(raw_hash)
    role = derive_role(source, source.registry)
    raw = RawItem(
        source_id=source.id,
        url=item.url[:2000],
        title=item.title[:300],
        snippet=item.snippet,
        raw_text=item.snippet,
        raw_hash=raw_hash,
        source_type=source.source_type,
        review_status=RawItemReviewStatus.pending,
        data_origin=DataOrigin.real_ingestion,
        published_at=item.published_at,
        author=item.author,
        ingestion_metadata={
            "discoveryCategory": next(
                (k for k, s in CATEGORIES.items() if s.source_name == source.name),
                "unknown",
            ),
            "discoveryQuery": query,
            "publisher": (item.metadata or {}).get("publisher"),
            "ephemeral": True,
            # Real policy data — what this source can confirm vs only signal.
            "evidenceRole": role.as_dict(),
            "evidenceLevel": source.registry.evidence_level.value if source.registry else None,
        },
    )
    db.add(raw)
    db.flush()
    db.add(
        TopicRunRawItem(
            topic_run_id=topic_run.id,
            raw_item_id=raw.id,
            relevance_score=70,
            discovery_query=query,
            source_id=source.id,
        )
    )
    return True
