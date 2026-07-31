from datetime import datetime
from uuid import uuid4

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
    Event,
    EventEntity,
    EventItem,
    EventStatus,
    Evidence,
    EvidenceLevel,
    IngestionMethod,
    RawItem,
    Source,
    SourceRegistry,
    SourceType,
    SupportType,
    TosRiskLevel,
)
from app.models.entity import Entity


def test_goal_intelligence_graph_returns_evidence_relationships():
    engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(engine)
    db = TestingSessionLocal()

    source = Source(
        name="Official AI Lab",
        url="https://example.test/model-z",
        source_type=SourceType.official,
        reliability_score=91,
        domain_expertise=["AI"],
    )
    db.add(source)
    db.flush()
    db.add(
        SourceRegistry(
            source_id=source.id,
            source_type=SourceType.official,
            evidence_level=EvidenceLevel.official_statement,
            reliability_prior=91,
            can_confirm_facts=True,
            can_generate_signals=False,
            requires_corroboration=False,
            max_claim_status_allowed=ClaimStatus.confirmed,
            confirmation_scope="own_statements",
            ingestion_method=IngestionMethod.rss,
            tos_risk_level=TosRiskLevel.low,
        )
    )
    entity = Entity(name="Model Z", entity_type="product")
    event = Event(
        title="Official AI Lab releases Model Z",
        summary="Model Z launch evidence is available.",
        status=EventStatus.confirmed,
        confidence_score=88,
        signal_score=35,
    )
    db.add_all([entity, event])
    db.flush()
    db.add(EventEntity(event_id=event.id, entity_id=entity.id, role="product"))
    claim = Claim(
        event_id=event.id,
        text="Official AI Lab released Model Z.",
        claim_type=ClaimType.verified_fact,
        status=ClaimStatus.confirmed,
        confidence_score=88,
        evidence_count=1,
    )
    db.add(claim)
    db.flush()
    raw = RawItem(
        source_id=source.id,
        source_type=SourceType.official,
        url="https://example.test/model-z/raw",
        title="Model Z release notes",
        snippet="Official AI Lab released Model Z.",
        raw_hash=str(uuid4()),
        published_at=datetime(2026, 6, 1),
    )
    db.add(raw)
    db.flush()
    db.add(EventItem(event_id=event.id, raw_item_id=raw.id, relevance_score=95))
    evidence = Evidence(
        claim_id=claim.id,
        source_id=source.id,
        raw_item_id=raw.id,
        url=raw.url,
        evidence_text="Official release notes say Model Z is released.",
        support_type=SupportType.primary_evidence,
        source_reliability_score=91,
    )
    db.add(evidence)
    db.commit()

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            response = client.get("/api/intelligence/graph", params={"goal": "Model Z"})
    finally:
        app.dependency_overrides.clear()
        db.close()
        Base.metadata.drop_all(engine)

    assert response.status_code == 200
    payload = response.json()
    assert payload["goal"] == "Model Z"
    assert payload["summary"]["matchedEvents"] >= 1
    assert payload["summary"]["relationshipCount"] >= 5
    node_types = {node["nodeType"] for node in payload["nodes"]}
    assert {"goal", "event", "claim", "evidence", "source", "raw_item", "entity"} <= node_types
    edge_types = {edge["edgeType"] for edge in payload["edges"]}
    assert {"goal_matches_event", "event_has_claim", "claim_evidence", "evidence_from_source", "evidence_from_raw_item"} <= edge_types
    source_node = next(node for node in payload["nodes"] if node["nodeType"] == "source")
    assert source_node["metadata"]["canConfirmFacts"] is True
