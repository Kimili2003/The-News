import asyncio
import json
from datetime import datetime
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.requests import Request

from app.api.deps import get_db
from app.api.errors import unhandled_exception_handler
from app.db.base import Base
from app.main import app, readiness
from app.models import (
    Claim,
    ClaimStatus,
    ClaimType,
    CommunityPlatform,
    CommunitySignal,
    Entity,
    Event,
    EventEntity,
    EventItem,
    EventStatus,
    Evidence,
    RawItem,
    Sentiment,
    Source,
    SourceType,
    SupportType,
    TimelineItem,
)


@pytest.fixture()
def client():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(engine)

    db = TestingSessionLocal()
    ids = seed_fixture_data(db)
    db.close()

    def override_get_db():
        test_db = TestingSessionLocal()
        try:
            yield test_db
        finally:
            test_db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        test_client.fixture_ids = ids
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)


def seed_fixture_data(db):
    official = Source(
        name="Official AI Lab",
        url="https://example.invalid/official",
        source_type=SourceType.official,
        reliability_score=92,
        domain_expertise=["AI"],
    )
    forum = Source(
        name="Developer Forum",
        url="https://example.invalid/forum",
        source_type=SourceType.forum,
        reliability_score=35,
        domain_expertise=["community"],
    )
    db.add_all([official, forum])
    db.flush()

    official_raw = RawItem(
        source_id=official.id,
        url="https://example.invalid/official/release",
        title="Official release",
        snippet="Official release confirms a model update.",
        raw_hash="official-release",
        source_type=SourceType.official,
    )
    forum_raw = RawItem(
        source_id=forum.id,
        url="https://example.invalid/forum/thread",
        title="Forum thread",
        snippet="Users discuss rollout issues.",
        raw_hash="forum-thread",
        source_type=SourceType.forum,
    )
    db.add_all([official_raw, forum_raw])
    db.flush()

    event = Event(
        title="AI model release",
        summary="Evidence-backed release event.",
        category="ai",
        status=EventStatus.confirmed,
        importance_score=80,
        confidence_score=90,
        signal_score=40,
        first_seen_at=datetime(2026, 1, 1),
        last_updated_at=datetime(2026, 1, 2),
    )
    related = Event(
        title="Related model policy",
        summary="Shares an entity with the release event.",
        category="policy",
        status=EventStatus.developing,
        importance_score=20,
        confidence_score=50,
        signal_score=10,
        first_seen_at=datetime(2026, 1, 3),
        last_updated_at=datetime(2026, 1, 4),
    )
    unrelated = Event(
        title="Unrelated robotics event",
        summary="Does not share entities.",
        category="robotics",
        status=EventStatus.reported,
        importance_score=30,
        confidence_score=35,
        signal_score=15,
        first_seen_at=datetime(2026, 1, 5),
        last_updated_at=datetime(2026, 1, 6),
    )
    db.add_all([event, related, unrelated])
    db.flush()

    entity = Entity(name="Official AI Lab", entity_type="company", aliases=["OAIL"])
    other_entity = Entity(name="Robot Co", entity_type="company")
    db.add_all([entity, other_entity])
    db.flush()
    db.add_all(
        [
            EventEntity(event_id=event.id, entity_id=entity.id, role="issuer"),
            EventEntity(event_id=related.id, entity_id=entity.id, role="subject"),
            EventEntity(event_id=unrelated.id, entity_id=other_entity.id, role="subject"),
            EventItem(event_id=event.id, raw_item_id=official_raw.id, relevance_score=95),
            EventItem(event_id=event.id, raw_item_id=forum_raw.id, relevance_score=50),
        ]
    )

    verified_claim = Claim(
        event_id=event.id,
        text="Official AI Lab released a new model.",
        claim_type=ClaimType.verified_fact,
        status=ClaimStatus.confirmed,
        confidence_score=94,
        evidence_count=1,
        contradiction_count=0,
    )
    community_claim = Claim(
        event_id=event.id,
        text="Developers are discussing rollout issues.",
        claim_type=ClaimType.community_signal,
        status=ClaimStatus.unverified,
        confidence_score=20,
        evidence_count=1,
        contradiction_count=0,
    )
    db.add_all([verified_claim, community_claim])
    db.flush()

    official_evidence = Evidence(
        claim_id=verified_claim.id,
        source_id=official.id,
        raw_item_id=official_raw.id,
        url=official_raw.url,
        evidence_text="Official release confirms a model update.",
        support_type=SupportType.primary_evidence,
        source_reliability_score=92,
    )
    forum_evidence = Evidence(
        claim_id=community_claim.id,
        source_id=forum.id,
        raw_item_id=forum_raw.id,
        url=forum_raw.url,
        evidence_text="Forum users discuss rollout issues.",
        support_type=SupportType.mentions,
        source_reliability_score=35,
    )
    db.add_all([official_evidence, forum_evidence])
    db.flush()

    timeline = TimelineItem(
        event_id=event.id,
        happened_at=datetime(2026, 1, 1),
        description="Official release was published.",
        source_id=official.id,
        raw_item_id=official_raw.id,
        claim_id=verified_claim.id,
        evidence_id=official_evidence.id,
        confidence_score=94,
    )
    signal = CommunitySignal(
        event_id=event.id,
        source_id=forum.id,
        platform=CommunityPlatform.forum,
        topic="rollout issues",
        volume_score=40,
        sentiment=Sentiment.mixed,
        credibility_score=25,
    )
    db.add_all([timeline, signal])
    db.commit()

    return {
        "event": str(event.id),
        "related": str(related.id),
        "claim": str(verified_claim.id),
        "community_claim": str(community_claim.id),
        "evidence": str(official_evidence.id),
        "forum_evidence": str(forum_evidence.id),
        "source": str(official.id),
    }


def test_liveness_and_readiness_health_checks(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/health/live").json() == {"status": "ok"}
    ready = client.get("/health/ready")
    assert ready.status_code == 200
    assert ready.json() == {"status": "ready", "database": "ok"}


def test_readiness_returns_503_when_database_is_unavailable():
    class UnavailableSession:
        def execute(self, statement):
            raise SQLAlchemyError("database offline")

    with pytest.raises(HTTPException) as exc_info:
        readiness(UnavailableSession())

    assert exc_info.value.status_code == 503
    assert exc_info.value.detail["error"]["code"] == "DATABASE_UNAVAILABLE"


def test_get_events_returns_paginated_shape_and_separate_scores(client):
    response = client.get("/api/events")
    assert response.status_code == 200
    body = response.json()
    assert body["limit"] == 20
    assert body["offset"] == 0
    assert body["total"] == 3
    item = body["items"][0]
    assert "confidenceScore" in item
    assert "signalScore" in item
    assert item["confidenceScore"] != item["signalScore"]


def test_event_filters_work(client):
    assert client.get("/api/events", params={"status": "confirmed"}).json()["total"] == 1
    assert client.get("/api/events", params={"minConfidence": 80}).json()["total"] == 1
    assert client.get("/api/events", params={"minSignal": 20}).json()["total"] == 1
    assert client.get("/api/events", params={"sourceType": "forum"}).json()["total"] == 1


def test_get_event_missing_returns_error_shape(client):
    response = client.get(f"/api/events/{uuid4()}")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "EVENT_NOT_FOUND"


def test_unhandled_errors_do_not_disclose_internal_details():
    request = Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/internal",
            "headers": [],
            "query_string": b"",
            "scheme": "http",
            "server": ("testserver", 80),
            "client": ("127.0.0.1", 1),
        }
    )
    response = asyncio.run(
        unhandled_exception_handler(
            request,
            RuntimeError("postgresql://private-host/customer-secret"),
        )
    )
    body = json.loads(response.body)

    assert response.status_code == 500
    assert body["error"]["message"] == "An unexpected error occurred."
    assert body["error"]["details"]["requestId"]
    assert "private-host" not in response.body.decode()


def test_llm_provider_settings_are_read_only_and_never_accept_secrets(client):
    response = client.get("/api/settings/llm-provider")
    assert response.status_code == 200
    assert "apiKey" not in response.json()

    mutation = client.post(
        "/api/settings/llm-provider",
        json={"provider": "openai", "apiKey": "should-not-be-accepted"},
    )
    assert mutation.status_code == 405


def test_get_event_detail_includes_entities_and_source_summary(client):
    response = client.get(f"/api/events/{client.fixture_ids['event']}")
    assert response.status_code == 200
    body = response.json()
    assert body["sourceSummary"]["official"] == 1
    assert body["sourceSummary"]["forum"] == 1
    assert body["entities"][0]["entityType"] == "company"


def test_event_claims_preserve_community_signal_type(client):
    response = client.get(f"/api/events/{client.fixture_ids['event']}/claims")
    assert response.status_code == 200
    claims = response.json()["items"]
    claim_types = {claim["claimType"] for claim in claims}
    assert "community_signal" in claim_types
    assert next(claim for claim in claims if claim["claimType"] == "community_signal")["status"] == "unverified"


def test_event_evidence_returns_source_info(client):
    response = client.get(f"/api/events/{client.fixture_ids['event']}/evidence")
    assert response.status_code == 200
    first = response.json()["items"][0]
    assert first["claimId"]
    assert first["source"]["sourceType"] in {"official", "forum"}


def test_event_timeline_works(client):
    response = client.get(f"/api/events/{client.fixture_ids['event']}/timeline")
    assert response.status_code == 200
    assert response.json()["items"][0]["description"] == "Official release was published."


def test_related_events_share_entities_and_do_not_fake_results(client):
    response = client.get(f"/api/events/{client.fixture_ids['event']}/related")
    assert response.status_code == 200
    items = response.json()["items"]
    assert [item["id"] for item in items] == [client.fixture_ids["related"]]


def test_get_claim_and_claim_evidence(client):
    claim_response = client.get(f"/api/claims/{client.fixture_ids['claim']}")
    assert claim_response.status_code == 200
    assert claim_response.json()["eventId"] == client.fixture_ids["event"]

    evidence_response = client.get(f"/api/claims/{client.fixture_ids['claim']}/evidence")
    assert evidence_response.status_code == 200
    assert evidence_response.json()["items"][0]["supportType"] == "primary_evidence"


def test_claim_search_and_invalid_filter(client):
    response = client.get("/api/claims/search", params={"q": "released"})
    assert response.status_code == 200
    assert response.json()["total"] == 1

    invalid = client.get("/api/claims/search", params={"q": "released", "claimType": "factish"})
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "VALIDATION_ERROR"


def test_evidence_detail_and_claim_filter(client):
    detail = client.get(f"/api/evidence/{client.fixture_ids['evidence']}")
    assert detail.status_code == 200
    assert detail.json()["claim"]["id"] == client.fixture_ids["claim"]

    filtered = client.get("/api/evidence", params={"claimId": client.fixture_ids["claim"]})
    assert filtered.status_code == 200
    items = filtered.json()["items"]
    assert len(items) == 1
    assert items[0]["id"] == client.fixture_ids["evidence"]

    missing_filter = client.get("/api/evidence")
    assert missing_filter.status_code == 400


def test_sources_list_create_patch_and_validation(client):
    listed = client.get("/api/sources", params={"sourceType": "official"})
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    created = client.post(
        "/api/sources",
        json={
            "name": "Academic Source",
            "url": "https://example.invalid/academic",
            "sourceType": "academic",
            "reliabilityScore": 88,
            "domainExpertise": ["research"],
        },
    )
    assert created.status_code == 201
    source_id = created.json()["source"]["id"]

    invalid = client.post("/api/sources", json={"name": "Bad", "sourceType": "blog", "reliabilityScore": 50})
    assert invalid.status_code == 422

    patched = client.patch(f"/api/sources/{source_id}", json={"reliabilityScore": 75})
    assert patched.status_code == 200
    assert patched.json()["source"]["reliabilityScore"] == 75

    invalid_patch = client.patch(f"/api/sources/{source_id}", json={"reliabilityScore": 101})
    assert invalid_patch.status_code == 422


def test_admin_phase_boundaries_return_real_fetch_ask_safe_response_and_future_501_without_fake_outputs(client):
    ask = client.post("/api/ask", json={"question": "What happened?"})
    assert ask.status_code == 200
    assert ask.json()["directAnswer"] == "unsupported"
    assert ask.json()["citations"] == []

    fetch_sources = client.post("/api/admin/jobs/fetch-sources")
    assert fetch_sources.status_code == 403
    assert fetch_sources.json()["error"]["code"] == "REAL_INGESTION_DISABLED"

    dry_run = client.post("/api/admin/jobs/fetch-sources/dry-run")
    assert dry_run.status_code == 200
    assert dry_run.json()["pipelineRun"]["jobType"] == "fetch_sources"
    assert dry_run.json()["pipelineRun"]["parameters"]["dryRun"] is True

    cluster_events = client.post("/api/admin/jobs/cluster-events")
    extract_claims = client.post("/api/admin/jobs/extract-claims")
    assert cluster_events.status_code == 501
    assert extract_claims.status_code == 501
    assert cluster_events.json()["error"]["code"] == "NOT_IMPLEMENTED"
    assert extract_claims.json()["error"]["code"] == "NOT_IMPLEMENTED"
