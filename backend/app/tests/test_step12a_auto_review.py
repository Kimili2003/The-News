"""Tests for the safe auto-review rule (Step 12A).

Verifies that:
  * RawItems from trusted SourceRegistry entries auto-approve.
  * RawItems from untrusted/community sources remain pending.
  * Seed/fixture RawItems never auto-approve.
  * Already-reviewed RawItems are not overridden.
  * RawItems without a SourceRegistry row stay pending (fail-safe).
"""
from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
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
    TopicRunStatus,
    TosRiskLevel,
)
from app.services.topic_intelligence.auto_review_policy import (
    TRUSTED_EVIDENCE_LEVELS,
    auto_review_topic_raw_items,
)


@pytest.fixture()
def db():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(engine)
    session = Session()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)


def _make_source(
    db,
    *,
    name: str,
    source_type: SourceType,
    evidence_level: EvidenceLevel,
    can_confirm_facts: bool,
    tos_risk: TosRiskLevel = TosRiskLevel.low,
    register: bool = True,
) -> Source:
    source = Source(
        name=name,
        url=f"https://example.invalid/{name.lower().replace(' ', '-')}",
        source_type=source_type,
        reliability_score=80,
    )
    db.add(source)
    db.flush()
    if register:
        db.add(
            SourceRegistry(
                source_id=source.id,
                source_type=source_type,
                evidence_level=evidence_level,
                reliability_prior=80,
                can_confirm_facts=can_confirm_facts,
                can_generate_signals=True,
                requires_corroboration=False,
                ingestion_method=IngestionMethod.rss,
                tos_risk_level=tos_risk,
            )
        )
        db.flush()
    return source


def _make_topic_run_with_raw(
    db,
    source: Source,
    *,
    review_status: RawItemReviewStatus = RawItemReviewStatus.pending,
    data_origin: DataOrigin = DataOrigin.real_ingestion,
) -> tuple[TopicRun, RawItem]:
    raw = RawItem(
        source_id=source.id,
        url=f"{source.url}/article-{source.id.int % 10000}",
        title=f"Test article from {source.name}",
        raw_hash=f"hash-{source.id.int % 10000}",
        source_type=source.source_type,
        review_status=review_status,
        data_origin=data_origin,
    )
    db.add(raw)
    db.flush()
    run = TopicRun(topic="具身智能", normalized_topic="具身智能", language="zh", status=TopicRunStatus.ingesting)
    db.add(run)
    db.flush()
    db.add(
        TopicRunRawItem(topic_run_id=run.id, raw_item_id=raw.id, relevance_score=80, source_id=source.id)
    )
    db.flush()
    db.refresh(run)
    return run, raw


# ── Trusted sources auto-approve ──────────────────────────────────────────────


@pytest.mark.parametrize("evidence_level", sorted(TRUSTED_EVIDENCE_LEVELS, key=lambda e: e.value))
def test_trusted_source_auto_approves(db, evidence_level):
    source = _make_source(
        db,
        name=f"Trusted {evidence_level.value}",
        source_type=SourceType.company,
        evidence_level=evidence_level,
        can_confirm_facts=True,
    )
    run, raw = _make_topic_run_with_raw(db, source)

    summary = auto_review_topic_raw_items(db, run)
    db.refresh(raw)

    assert str(raw.id) in summary["approved"]
    assert summary["skipped_untrusted"] == []
    assert raw.review_status == RawItemReviewStatus.reviewed
    assert raw.reviewed_at is not None
    assert raw.review_notes and "auto_approved" in raw.review_notes


# ── Untrusted sources stay pending ────────────────────────────────────────────


def test_untrusted_evidence_level_does_not_auto_approve(db):
    source = _make_source(
        db,
        name="Community Source",
        source_type=SourceType.forum,
        evidence_level=EvidenceLevel.community_signal,
        can_confirm_facts=False,
    )
    run, raw = _make_topic_run_with_raw(db, source)

    summary = auto_review_topic_raw_items(db, run)
    db.refresh(raw)

    assert str(raw.id) in summary["skipped_untrusted"]
    assert summary["approved"] == []
    assert raw.review_status == RawItemReviewStatus.pending


def test_cannot_confirm_facts_does_not_auto_approve(db):
    source = _make_source(
        db,
        name="News Without Confirmation",
        source_type=SourceType.news,
        evidence_level=EvidenceLevel.independent_report,
        can_confirm_facts=False,  # ← key
    )
    run, raw = _make_topic_run_with_raw(db, source)

    summary = auto_review_topic_raw_items(db, run)
    db.refresh(raw)

    assert str(raw.id) in summary["skipped_untrusted"]
    assert raw.review_status == RawItemReviewStatus.pending


def test_unregistered_source_stays_pending(db):
    source = _make_source(
        db,
        name="No Registry Entry",
        source_type=SourceType.news,
        evidence_level=EvidenceLevel.independent_report,
        can_confirm_facts=True,
        register=False,  # ← no SourceRegistry row
    )
    run, raw = _make_topic_run_with_raw(db, source)

    summary = auto_review_topic_raw_items(db, run)
    db.refresh(raw)

    assert str(raw.id) in summary["skipped_untrusted"]
    assert raw.review_status == RawItemReviewStatus.pending


# ── Seed / fixture protection ─────────────────────────────────────────────────


def test_seed_raw_item_never_auto_approves(db):
    source = _make_source(
        db,
        name="Trusted Source",
        source_type=SourceType.company,
        evidence_level=EvidenceLevel.official_statement,
        can_confirm_facts=True,
    )
    run, raw = _make_topic_run_with_raw(db, source, data_origin=DataOrigin.seed)

    summary = auto_review_topic_raw_items(db, run)
    db.refresh(raw)

    assert str(raw.id) in summary["skipped_non_real"]
    assert summary["approved"] == []
    assert raw.review_status == RawItemReviewStatus.pending


# ── Already-reviewed protection ───────────────────────────────────────────────


def test_already_reviewed_raw_item_is_not_overridden(db):
    source = _make_source(
        db,
        name="Trusted Source",
        source_type=SourceType.company,
        evidence_level=EvidenceLevel.official_statement,
        can_confirm_facts=True,
    )
    run, raw = _make_topic_run_with_raw(
        db, source, review_status=RawItemReviewStatus.event_candidate_created
    )

    summary = auto_review_topic_raw_items(db, run)
    db.refresh(raw)

    assert str(raw.id) in summary["skipped_already_reviewed"]
    assert summary["approved"] == []
    # status must NOT be overwritten
    assert raw.review_status == RawItemReviewStatus.event_candidate_created


def test_ignored_raw_item_is_not_revived(db):
    source = _make_source(
        db,
        name="Trusted Source",
        source_type=SourceType.company,
        evidence_level=EvidenceLevel.official_statement,
        can_confirm_facts=True,
    )
    run, raw = _make_topic_run_with_raw(
        db, source, review_status=RawItemReviewStatus.ignored
    )

    summary = auto_review_topic_raw_items(db, run)
    db.refresh(raw)

    assert str(raw.id) in summary["skipped_already_reviewed"]
    assert raw.review_status == RawItemReviewStatus.ignored


# ── Mixed batch ───────────────────────────────────────────────────────────────


def test_mixed_batch_only_approves_trusted_pending_real(db):
    trusted = _make_source(
        db, name="Trusted Co", source_type=SourceType.company,
        evidence_level=EvidenceLevel.official_statement, can_confirm_facts=True,
    )
    untrusted = _make_source(
        db, name="Forum Co", source_type=SourceType.forum,
        evidence_level=EvidenceLevel.community_signal, can_confirm_facts=False,
    )

    run = TopicRun(topic="t", normalized_topic="t", language="en", status=TopicRunStatus.ingesting)
    db.add(run)
    db.flush()

    raws = []
    for src, origin, status in [
        (trusted, DataOrigin.real_ingestion, RawItemReviewStatus.pending),   # → approved
        (trusted, DataOrigin.seed, RawItemReviewStatus.pending),             # → skipped_non_real
        (trusted, DataOrigin.real_ingestion, RawItemReviewStatus.reviewed),  # → skipped_already_reviewed
        (untrusted, DataOrigin.real_ingestion, RawItemReviewStatus.pending), # → skipped_untrusted
    ]:
        raw = RawItem(
            source_id=src.id,
            url=f"{src.url}/{len(raws)}",
            title=f"item {len(raws)}",
            raw_hash=f"h-{len(raws)}",
            source_type=src.source_type,
            review_status=status,
            data_origin=origin,
        )
        db.add(raw)
        db.flush()
        db.add(TopicRunRawItem(topic_run_id=run.id, raw_item_id=raw.id, relevance_score=70, source_id=src.id))
        raws.append(raw)
    db.flush()
    db.refresh(run)

    summary = auto_review_topic_raw_items(db, run)

    assert len(summary["approved"]) == 1
    assert len(summary["skipped_non_real"]) == 1
    assert len(summary["skipped_already_reviewed"]) == 1
    assert len(summary["skipped_untrusted"]) == 1
