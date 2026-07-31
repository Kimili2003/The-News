from datetime import datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db
from app.db.base import Base
from app.main import app
from app.models import (
    Claim,
    ClaimEntity,
    ClaimStatus,
    ClaimType,
    CommunityPlatform,
    CommunitySignal,
    Entity,
    Event,
    EventEntity,
    EventStatus,
    Evidence,
    EvidenceGap,
    EvidenceGapSeverity,
    EvidenceGapStatus,
    EvidenceGapType,
    EvidenceLevel,
    GraphBuildRun,
    GraphEdge,
    GraphEdgeType,
    GraphNode,
    GraphNodeType,
    GraphRetrievalQueryType,
    GraphRetrievalTrace,
    IngestionMethod,
    RawItem,
    Sentiment,
    Source,
    SourceRegistry,
    SourceRelationship,
    SourceRelationshipType,
    SourceType,
    SupportType,
    TimelineItem,
    TosRiskLevel,
)
from app.services.graph.graph_builder import build_graph
from app.services.graph.graph_context_builder import build_context
from app.services.graph.graph_retrieval import retrieve


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(engine)


@pytest.fixture()
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def make_source(db: Session, name: str, source_type: SourceType, *, can_confirm: bool, level: EvidenceLevel) -> Source:
    source = Source(
        name=name,
        url=f"https://example.invalid/{uuid4()}",
        source_type=source_type,
        reliability_score=92 if can_confirm else 45,
        domain_expertise=["ai"],
    )
    db.add(source)
    db.flush()
    db.add(
        SourceRegistry(
            source_id=source.id,
            source_type=source_type,
            evidence_level=level,
            reliability_prior=source.reliability_score,
            can_confirm_facts=can_confirm,
            can_generate_signals=source_type in {SourceType.forum, SourceType.social},
            requires_corroboration=not can_confirm,
            max_claim_status_allowed=ClaimStatus.confirmed if can_confirm else ClaimStatus.unverified,
            confirmation_scope="own_scope" if can_confirm else "none",
            ingestion_method=IngestionMethod.rss,
            tos_risk_level=TosRiskLevel.low,
        )
    )
    db.flush()
    return source


def make_raw(db: Session, source: Source, title: str) -> RawItem:
    item = RawItem(
        source_id=source.id,
        source_type=source.source_type,
        url=f"https://example.invalid/raw/{uuid4()}",
        title=title,
        snippet=title,
        raw_hash=str(uuid4()),
        published_at=datetime(2026, 6, 1),
    )
    db.add(item)
    db.flush()
    return item


def make_claim(
    db: Session, event: Event, entity: Entity, text: str, *, status=ClaimStatus.supported, claim_type=ClaimType.reported_claim
) -> Claim:
    claim = Claim(event_id=event.id, text=text, claim_type=claim_type, status=status, confidence_score=80, evidence_count=1)
    db.add(claim)
    db.flush()
    db.add(ClaimEntity(claim_id=claim.id, entity_id=entity.id, role="subject"))
    db.flush()
    return claim


def make_evidence(db: Session, claim: Claim, raw_item: RawItem, support_type: SupportType) -> Evidence:
    evidence = Evidence(
        claim_id=claim.id,
        source_id=raw_item.source_id,
        raw_item_id=raw_item.id,
        url=raw_item.url,
        evidence_text=f"{support_type.value} evidence for {claim.text}",
        support_type=support_type,
        source_reliability_score=raw_item.source.reliability_score,
    )
    db.add(evidence)
    db.flush()
    return evidence


def seed_graph_fixture(db: Session) -> dict:
    official = make_source(db, "Official AI Lab", SourceType.official, can_confirm=True, level=EvidenceLevel.official_statement)
    official_denial = make_source(
        db, "Official AI Lab Status", SourceType.official, can_confirm=True, level=EvidenceLevel.official_statement
    )
    forum = make_source(db, "Developer Forum", SourceType.forum, can_confirm=False, level=EvidenceLevel.community_signal)
    wire = make_source(db, "Wire Mirror", SourceType.news, can_confirm=False, level=EvidenceLevel.secondary_report)
    db.add(
        SourceRelationship(
            source_id=wire.id,
            related_source_id=official.id,
            root_source_id=official.id,
            relationship_type=SourceRelationshipType.derived_from,
            confidence_score=90,
            notes="Wire report cites the official statement.",
        )
    )
    db.add(
        SourceRelationship(
            source_id=official.id,
            related_source_id=official_denial.id,
            relationship_type=SourceRelationshipType.independent,
            confidence_score=95,
        )
    )

    lab = Entity(name="Official AI Lab", entity_type="company")
    db.add(lab)
    db.flush()
    event = Event(
        title="Official AI Lab releases Model Z", status=EventStatus.confirmed, category="ai", confidence_score=90, signal_score=30
    )
    related = Event(
        title="Official AI Lab publishes Model Z policy",
        status=EventStatus.reported,
        category="policy",
        confidence_score=60,
        signal_score=20,
    )
    db.add_all([event, related])
    db.flush()
    db.add_all(
        [
            EventEntity(event_id=event.id, entity_id=lab.id, role="issuer"),
            EventEntity(event_id=related.id, entity_id=lab.id, role="subject"),
        ]
    )

    support_claim = make_claim(
        db, event, lab, "Official AI Lab released Model Z.", status=ClaimStatus.confirmed, claim_type=ClaimType.verified_fact
    )
    contradiction_claim = make_claim(
        db, event, lab, "Official AI Lab delayed Model Z.", status=ClaimStatus.contradicted, claim_type=ClaimType.disputed_claim
    )
    mention_claim = make_claim(
        db, event, lab, "Developers are discussing Model Z rollout.", status=ClaimStatus.unverified, claim_type=ClaimType.community_signal
    )
    related_claim = make_claim(db, related, lab, "Official AI Lab released Model Z policy.", status=ClaimStatus.supported)

    official_raw = make_raw(db, official, "Official release confirms Model Z")
    denial_raw = make_raw(db, official_denial, "Official status contradicts delay rumor")
    forum_raw = make_raw(db, forum, "Forum mentions Model Z rollout")
    related_raw = make_raw(db, wire, "Wire reports Model Z policy")
    support_evidence = make_evidence(db, support_claim, official_raw, SupportType.primary_evidence)
    contradiction_evidence = make_evidence(db, contradiction_claim, denial_raw, SupportType.contradicts)
    mention_evidence = make_evidence(db, mention_claim, forum_raw, SupportType.mentions)
    make_evidence(db, related_claim, related_raw, SupportType.supports)

    db.add(
        CommunitySignal(
            event_id=event.id,
            source_id=forum.id,
            platform=CommunityPlatform.forum,
            topic="Model Z rollout",
            volume_score=80,
            sentiment=Sentiment.mixed,
            credibility_score=20,
        )
    )
    db.add(
        EvidenceGap(
            claim_id=mention_claim.id,
            gap_type=EvidenceGapType.only_community_signal,
            description="Only community discussion is present.",
            severity=EvidenceGapSeverity.blocking,
            status=EvidenceGapStatus.open,
        )
    )
    db.add(
        TimelineItem(
            event_id=event.id,
            happened_at=datetime(2026, 6, 1),
            description="Official release was published.",
            source_id=official.id,
            raw_item_id=official_raw.id,
            claim_id=support_claim.id,
            evidence_id=support_evidence.id,
            confidence_score=90,
            timeline_type="official_statement",
        )
    )
    db.commit()
    return {
        "event": event.id,
        "related": related.id,
        "entity": lab.id,
        "support_claim": support_claim.id,
        "contradiction_claim": contradiction_claim.id,
        "mention_claim": mention_claim.id,
        "support_evidence": support_evidence.id,
        "contradiction_evidence": contradiction_evidence.id,
        "mention_evidence": mention_evidence.id,
        "official_source": official.id,
        "wire_source": wire.id,
    }


def edge_exists(db: Session, edge_type: GraphEdgeType) -> bool:
    return db.query(GraphEdge).filter(GraphEdge.edge_type == edge_type).count() > 0


def test_graph_build_creates_real_nodes_edges_and_is_idempotent(db_session):
    ids = seed_graph_fixture(db_session)
    first_run = build_graph(db_session)
    first_node_count = db_session.query(GraphNode).count()
    first_edge_count = db_session.query(GraphEdge).count()
    second_run = build_graph(db_session)

    assert first_run.status == "succeeded"
    assert first_run.nodes_created > 0
    assert first_run.edges_created > 0
    assert second_run.nodes_created == 0
    assert second_run.edges_created == 0
    assert db_session.query(GraphNode).count() == first_node_count
    assert db_session.query(GraphEdge).count() == first_edge_count
    assert db_session.query(GraphBuildRun).count() == 2
    assert db_session.query(GraphNode).filter(GraphNode.node_type == GraphNodeType.event, GraphNode.ref_id == ids["event"]).one()
    assert edge_exists(db_session, GraphEdgeType.claim_supported_by_evidence)
    assert edge_exists(db_session, GraphEdgeType.claim_contradicted_by_evidence)
    assert edge_exists(db_session, GraphEdgeType.claim_mentioned_by_evidence)
    assert edge_exists(db_session, GraphEdgeType.event_has_community_signal)
    assert edge_exists(db_session, GraphEdgeType.claim_has_evidence_gap)
    assert edge_exists(db_session, GraphEdgeType.source_derived_from_source)
    assert edge_exists(db_session, GraphEdgeType.source_independent_of_source)
    assert edge_exists(db_session, GraphEdgeType.source_has_registry)
    assert edge_exists(db_session, GraphEdgeType.event_related_to_event)

    mention_claim_node = (
        db_session.query(GraphNode).filter(GraphNode.node_type == GraphNodeType.claim, GraphNode.ref_id == ids["mention_claim"]).one()
    )
    assert (
        db_session.query(GraphEdge)
        .filter(GraphEdge.source_node_id == mention_claim_node.id, GraphEdge.edge_type == GraphEdgeType.claim_supported_by_evidence)
        .count()
        == 0
    )


def test_graph_retrieval_paths_context_and_traces(db_session):
    ids = seed_graph_fixture(db_session)
    build_graph(db_session)

    support = retrieve(db_session, GraphRetrievalQueryType.claim_support_check, {"claimId": str(ids["support_claim"])})
    assert support["evidencePaths"]
    assert support["sourcePaths"]
    assert support["traceId"]

    contradiction = retrieve(db_session, GraphRetrievalQueryType.contradiction_check, {"claimId": str(ids["contradiction_claim"])})
    assert contradiction["evidencePaths"][0]["label"] == "contradicting_evidence_path"

    gap_context = build_context(db_session, "claim_support_check", {"claimId": str(ids["mention_claim"])})
    assert gap_context["limitations"]
    assert gap_context["confidenceSignalStatus"]["answerGenerated"] is False

    unsupported = build_context(db_session, "raw_article_graphrag", {})
    assert unsupported["limitations"] == ["Unsupported graph retrieval query type for context building."]

    signal = retrieve(db_session, GraphRetrievalQueryType.community_signal_trace, {"eventId": str(ids["event"])})
    assert "Community signal paths cannot confirm facts." in signal["limitations"]
    assert db_session.query(GraphRetrievalTrace).count() >= 3


def test_step8b_graph_apis_work(client, db_session):
    ids = seed_graph_fixture(db_session)

    build_response = client.post("/api/admin/graph/build", json={})
    assert build_response.status_code == 200
    run_id = build_response.json()["graphBuildRun"]["id"]
    assert client.get("/api/admin/graph/build-runs").status_code == 200
    assert client.get(f"/api/admin/graph/build-runs/{run_id}").status_code == 200

    assert client.get(f"/api/graph/events/{ids['event']}").status_code == 200
    assert client.get(f"/api/graph/claims/{ids['support_claim']}").status_code == 200
    assert client.get(f"/api/graph/entities/{ids['entity']}").status_code == 200
    assert client.get(f"/api/graph/sources/{ids['official_source']}").status_code == 200
    assert client.get(f"/api/graph/events/{ids['event']}/neighborhood").status_code == 200

    paths = client.get(f"/api/graph/claims/{ids['support_claim']}/evidence-paths")
    assert paths.status_code == 200
    assert paths.json()["evidencePaths"]

    history = client.get(f"/api/graph/entities/{ids['entity']}/event-history")
    assert history.status_code == 200
    assert history.json()["evidencePaths"]

    retrieved = client.post(
        "/api/graph/retrieve",
        json={"queryType": "source_comparison", "queryPayload": {"sourceIds": [str(ids["official_source"]), str(ids["wire_source"])]}},
    )
    assert retrieved.status_code == 200
    trace_id = retrieved.json()["traceId"]
    trace = client.get(f"/api/graph/retrieval-traces/{trace_id}")
    assert trace.status_code == 200
    assert trace.json()["trace"]["queryType"] == "source_comparison"
