from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db
from app.db.base import Base
from app.main import app
from app.models import (
    Claim,
    ClaimStatus,
    ClaimType,
    DataOrigin,
    Event,
    EventItem,
    EventStatus,
    Evidence,
    EvidenceGap,
    EvidenceGapSeverity,
    EvidenceGapStatus,
    EvidenceGapType,
    EvidenceLevel,
    IngestionMethod,
    RawItem,
    RawItemReviewStatus,
    Source,
    SourceRegistry,
    SourceType,
    SupportType,
    TosRiskLevel,
)


@pytest.fixture()
def client(monkeypatch):
    engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(engine)
    db = TestingSessionLocal()
    seed_topic_data(db)
    db.close()

    def override_get_db():
        test_db = TestingSessionLocal()
        try:
            yield test_db
        finally:
            test_db.close()

    monkeypatch.setattr(
        "app.services.topic_intelligence.topic_run_service.run_fetch_sources",
        lambda db, **kwargs: {"pipelineRun": type("Run", (), {"id": "dry-run"})()},
    )
    monkeypatch.setattr(
        "app.services.topic_intelligence.topic_run_service.run_extraction_for_raw_item",
        lambda db, raw_item_id: type("Run", (), {"id": "extract-run"})(),
    )
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)


def seed_topic_data(db):
    official = Source(name="Embodied AI Lab RSS", url="https://example.invalid/rss", source_type=SourceType.company, reliability_score=90)
    blocked = Source(name="Blocked Scraper", url="https://example.invalid/blocked", source_type=SourceType.news, reliability_score=20)
    seed_source = Source(
        name="[DEV SEED] Demo Source", url="https://example.invalid/seed", source_type=SourceType.news, reliability_score=10
    )
    db.add_all([official, blocked, seed_source])
    db.flush()
    db.add_all(
        [
            SourceRegistry(
                source_id=official.id,
                source_type=SourceType.company,
                evidence_level=EvidenceLevel.official_statement,
                reliability_prior=90,
                can_confirm_facts=True,
                can_generate_signals=False,
                requires_corroboration=False,
                ingestion_method=IngestionMethod.rss,
                tos_risk_level=TosRiskLevel.low,
            ),
            SourceRegistry(
                source_id=blocked.id,
                source_type=SourceType.news,
                evidence_level=EvidenceLevel.secondary_report,
                reliability_prior=20,
                can_confirm_facts=False,
                can_generate_signals=True,
                requires_corroboration=True,
                ingestion_method=IngestionMethod.scraper_restricted,
                tos_risk_level=TosRiskLevel.high,
            ),
            SourceRegistry(
                source_id=seed_source.id,
                source_type=SourceType.news,
                evidence_level=EvidenceLevel.secondary_report,
                reliability_prior=10,
                can_confirm_facts=False,
                can_generate_signals=True,
                requires_corroboration=True,
                ingestion_method=IngestionMethod.rss,
                tos_risk_level=TosRiskLevel.low,
            ),
        ]
    )
    raw = RawItem(
        source_id=official.id,
        url="https://example.invalid/embodied",
        title="具身智能 embodied AI robot learning update",
        snippet="Embodied intelligence system ships with robot learning evidence.",
        raw_text="Embodied intelligence system ships with robot learning evidence.",
        raw_hash="real-topic",
        source_type=SourceType.company,
        review_status=RawItemReviewStatus.reviewed,
        data_origin=DataOrigin.real_ingestion,
        published_at=datetime(2026, 6, 1),
    )
    seed_raw = RawItem(
        source_id=seed_source.id,
        url="https://example.invalid/seed",
        title="[DEV SEED] 具身智能",
        snippet="Seed should not leak.",
        raw_hash="seed-topic",
        source_type=SourceType.news,
        data_origin=DataOrigin.seed,
    )
    db.add_all([raw, seed_raw])
    db.flush()
    event = Event(
        title="Embodied AI robot learning update",
        summary="Real topic event.",
        category="robotics_ai",
        status=EventStatus.reported,
        data_origin=DataOrigin.real_extraction,
    )
    seed_event = Event(
        title="[DEV SEED] 具身智能 seed event",
        summary="Seed event.",
        category="robotics_ai",
        status=EventStatus.reported,
        data_origin=DataOrigin.seed,
    )
    db.add_all([event, seed_event])
    db.flush()
    db.add(EventItem(event_id=event.id, raw_item_id=raw.id, relevance_score=90))
    db.add(EventItem(event_id=event.id, raw_item_id=seed_raw.id, relevance_score=10))
    claim = Claim(
        event_id=event.id,
        text="Embodied intelligence system ships with robot learning evidence.",
        claim_type=ClaimType.reported_claim,
        status=ClaimStatus.supported,
        confidence_score=72,
        evidence_count=1,
        data_origin=DataOrigin.review_approved,
    )
    seed_claim = Claim(
        event_id=seed_event.id,
        text="[DEV SEED] Seed claim.",
        claim_type=ClaimType.reported_claim,
        status=ClaimStatus.supported,
        data_origin=DataOrigin.seed,
    )
    db.add_all([claim, seed_claim])
    db.flush()
    evidence = Evidence(
        claim_id=claim.id,
        source_id=official.id,
        raw_item_id=raw.id,
        url=raw.url,
        evidence_text="robot learning evidence",
        support_type=SupportType.supports,
        source_reliability_score=90,
        data_origin=DataOrigin.review_approved,
    )
    seed_evidence = Evidence(
        claim_id=seed_claim.id,
        source_id=seed_source.id,
        raw_item_id=seed_raw.id,
        evidence_text="seed evidence",
        support_type=SupportType.supports,
        source_reliability_score=10,
        data_origin=DataOrigin.seed,
    )
    db.add_all([evidence, seed_evidence])
    db.flush()
    db.add(
        EvidenceGap(
            claim_id=claim.id,
            gap_type=EvidenceGapType.missing_source_independence,
            description="Needs independent corroboration.",
            severity=EvidenceGapSeverity.medium,
            status=EvidenceGapStatus.open,
        )
    )
    db.commit()


def test_topic_run_workflow_excludes_seed_and_builds_report_graph(client):
    created = client.post(
        "/api/topic-runs",
        json={
            "topic": "具身智能",
            "sourceTypes": ["company"],
            "sourceCategories": [],
        },
    ).json()["topicRun"]
    started = client.post(f"/api/topic-runs/{created['id']}/start").json()["topicRun"]
    assert started["status"] in {"completed", "needs_review", "partial_success"}
    assert "embodied intelligence" in started["queryPlan"]["expandedQueries"]
    assert started["sourcePlan"]["allowedSourceIds"]
    assert started["sourcePlan"]["blockedSourceIds"]

    raw_items = client.get(f"/api/topic-runs/{created['id']}/raw-items").json()["items"]
    assert raw_items
    assert all(item["dataOrigin"] == "real_ingestion" for item in raw_items)
    assert "[DEV SEED]" not in str(raw_items)

    report = client.get(f"/api/topic-runs/{created['id']}/report").json()["report"]
    assert report["citations"]
    assert report["evidenceGaps"]
    assert "[DEV SEED]" not in str(report)

    graph = client.get(f"/api/topic-runs/{created['id']}/graph").json()["graph"]
    assert graph["nodes"]
    assert any(edge["type"] == "claim_supported_by_evidence" for edge in graph["edges"])
    assert "[DEV SEED]" not in str(graph)

    answer = client.post(f"/api/topic-runs/{created['id']}/graphrag", json={"question": "有什么证据？"}).json()
    assert answer["citations"]
    assert answer["graphPaths"]
