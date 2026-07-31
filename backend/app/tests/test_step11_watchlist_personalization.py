from datetime import datetime
from uuid import uuid4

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
    ClaimEntity,
    ClaimStatus,
    ClaimType,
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
    Source,
    SourceRegistry,
    SourceType,
    SupportType,
)
from app.services.graph.graph_builder import build_graph


@pytest.fixture()
def client():
    engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(engine)
    db = TestingSessionLocal()
    ids = seed_step11_data(db)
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


def seed_step11_data(db):
    official = Source(
        name="NVIDIA Blog",
        url="https://example.invalid/nvidia",
        source_type=SourceType.official,
        reliability_score=94,
        domain_expertise=["AI"],
    )
    forum = Source(
        name="Developer Forum",
        url="https://example.invalid/forum",
        source_type=SourceType.forum,
        reliability_score=35,
        domain_expertise=["community"],
    )
    policy = Source(
        name="EU Policy Register",
        url="https://example.invalid/eu",
        source_type=SourceType.government,
        reliability_score=90,
        domain_expertise=["policy"],
    )
    db.add_all([official, forum, policy])
    db.flush()
    db.add_all(
        [
            SourceRegistry(
                source_id=official.id,
                source_type=SourceType.official,
                evidence_level=EvidenceLevel.official_statement,
                reliability_prior=94,
                can_confirm_facts=True,
                can_generate_signals=True,
                requires_corroboration=False,
            ),
            SourceRegistry(
                source_id=forum.id,
                source_type=SourceType.forum,
                evidence_level=EvidenceLevel.community_signal,
                reliability_prior=35,
                can_confirm_facts=False,
                can_generate_signals=True,
                requires_corroboration=True,
            ),
            SourceRegistry(
                source_id=policy.id,
                source_type=SourceType.government,
                evidence_level=EvidenceLevel.primary_record,
                reliability_prior=90,
                can_confirm_facts=True,
                can_generate_signals=False,
                requires_corroboration=False,
            ),
        ]
    )
    db.flush()

    nvidia = Entity(name="NVIDIA", entity_type="company", aliases=["NVDA"])
    robotics = Entity(name="Robotics Foundation Models", entity_type="technology", aliases=["robotics foundation models"])
    db.add_all([nvidia, robotics])
    db.flush()

    confirmed = Event(
        title="NVIDIA releases robotics foundation model toolkit",
        summary="Official evidence confirms a NVIDIA robotics release.",
        category="robotics",
        status=EventStatus.confirmed,
        importance_score=80,
        confidence_score=92,
        signal_score=45,
        first_seen_at=datetime(2026, 6, 1),
        last_updated_at=datetime(2026, 6, 2),
    )
    rising = Event(
        title="Developers discuss NVIDIA GPU allocation rumor",
        summary="Community posts are circulating, but evidence is not confirmed.",
        category="ai",
        status=EventStatus.weak_signal,
        importance_score=55,
        confidence_score=22,
        signal_score=88,
        first_seen_at=datetime(2026, 6, 3),
        last_updated_at=datetime(2026, 6, 4),
    )
    unrelated = Event(
        title="AI startup raises funding",
        summary="A broad AI item without watched entities.",
        category="ai",
        status=EventStatus.confirmed,
        importance_score=50,
        confidence_score=85,
        signal_score=30,
        first_seen_at=datetime(2026, 6, 1),
        last_updated_at=datetime(2026, 6, 1),
    )
    db.add_all([confirmed, rising, unrelated])
    db.flush()
    db.add_all(
        [
            EventEntity(event_id=confirmed.id, entity_id=nvidia.id, role="issuer"),
            EventEntity(event_id=confirmed.id, entity_id=robotics.id, role="technology"),
            EventEntity(event_id=rising.id, entity_id=nvidia.id, role="subject"),
        ]
    )
    db.flush()

    supported = Claim(
        event_id=confirmed.id,
        text="NVIDIA released a robotics foundation model toolkit.",
        claim_type=ClaimType.verified_fact,
        status=ClaimStatus.confirmed,
        confidence_score=94,
        evidence_count=1,
    )
    weak_signal = Claim(
        event_id=rising.id,
        text="Developers claim NVIDIA GPU allocations may change.",
        claim_type=ClaimType.community_signal,
        status=ClaimStatus.unverified,
        confidence_score=20,
        evidence_count=1,
    )
    disputed = Claim(
        event_id=rising.id,
        text="NVIDIA has already cancelled the allocation program.",
        claim_type=ClaimType.disputed_claim,
        status=ClaimStatus.disputed,
        confidence_score=30,
        evidence_count=1,
        contradiction_count=1,
    )
    unrelated_claim = Claim(
        event_id=unrelated.id,
        text="An AI startup raised money.",
        claim_type=ClaimType.verified_fact,
        status=ClaimStatus.confirmed,
        confidence_score=90,
        evidence_count=1,
    )
    db.add_all([supported, weak_signal, disputed, unrelated_claim])
    db.flush()
    db.add_all(
        [
            ClaimEntity(claim_id=supported.id, entity_id=nvidia.id, role="issuer"),
            ClaimEntity(claim_id=supported.id, entity_id=robotics.id, role="technology"),
            ClaimEntity(claim_id=weak_signal.id, entity_id=nvidia.id, role="subject"),
            ClaimEntity(claim_id=disputed.id, entity_id=nvidia.id, role="subject"),
        ]
    )
    db.flush()
    db.add_all(
        [
            Evidence(
                claim_id=supported.id,
                source_id=official.id,
                url=official.url,
                evidence_text="NVIDIA says it released the robotics toolkit.",
                support_type=SupportType.primary_evidence,
                source_reliability_score=94,
            ),
            Evidence(
                claim_id=weak_signal.id,
                source_id=forum.id,
                url=forum.url,
                evidence_text="Forum users discuss a possible allocation change.",
                support_type=SupportType.mentions,
                source_reliability_score=35,
            ),
            Evidence(
                claim_id=disputed.id,
                source_id=forum.id,
                url=forum.url,
                evidence_text="Forum users disagree about cancellation.",
                support_type=SupportType.contradicts,
                source_reliability_score=35,
            ),
            Evidence(
                claim_id=unrelated_claim.id,
                source_id=policy.id,
                url=policy.url,
                evidence_text="A filing mentions startup funding.",
                support_type=SupportType.primary_evidence,
                source_reliability_score=90,
            ),
            EvidenceGap(
                claim_id=weak_signal.id,
                gap_type=EvidenceGapType.missing_official_confirmation,
                description="Official NVIDIA confirmation is missing.",
                severity=EvidenceGapSeverity.blocking,
                status=EvidenceGapStatus.open,
            ),
        ]
    )
    db.commit()
    build_graph(db)
    return {
        "nvidia": str(nvidia.id),
        "official": str(official.id),
        "confirmed": str(confirmed.id),
        "rising": str(rising.id),
        "unrelated": str(unrelated.id),
        "supported": str(supported.id),
    }


def _create_watchlist(client):
    created = client.post("/api/watchlists", json={"name": "NVIDIA intelligence"})
    assert created.status_code == 201
    return created.json()["watchlist"]["id"]


def test_watchlist_crud_items_preferences_and_validation(client):
    watchlist_id = _create_watchlist(client)
    assert client.get("/api/watchlists").json()["total"] == 1

    patched = client.patch(f"/api/watchlists/{watchlist_id}", json={"description": "Declared interests only"})
    assert patched.status_code == 200
    assert patched.json()["watchlist"]["description"] == "Declared interests only"

    invalid = client.post(f"/api/watchlists/{watchlist_id}/items", json={"targetType": "imaginary", "targetValue": "NVIDIA"})
    assert invalid.status_code == 422

    missing_entity = client.post(
        f"/api/watchlists/{watchlist_id}/items", json={"targetType": "company", "targetValue": "NVIDIA", "targetEntityId": str(uuid4())}
    )
    assert missing_entity.status_code == 404
    assert missing_entity.json()["error"]["code"] == "ENTITY_NOT_FOUND"

    added = client.post(
        f"/api/watchlists/{watchlist_id}/items",
        json={"targetType": "company", "targetValue": "NVIDIA", "targetEntityId": client.fixture_ids["nvidia"]},
    )
    assert added.status_code == 201
    item_id = added.json()["item"]["id"]
    assert added.json()["item"]["matchMode"] == "exact"

    prefs = client.patch(f"/api/watchlists/{watchlist_id}/preferences", json={"includeDisputedClaims": False, "minSignal": 10})
    assert prefs.status_code == 200
    assert "Disputed claims are explicitly muted" in " ".join(prefs.json()["warnings"])

    deleted = client.delete(f"/api/watchlists/{watchlist_id}/items/{item_id}")
    assert deleted.status_code == 200

    deleted_watchlist = client.delete(f"/api/watchlists/{watchlist_id}")
    assert deleted_watchlist.status_code == 200
    assert deleted_watchlist.json()["watchlist"]["id"] == watchlist_id
    assert client.get(f"/api/watchlists/{watchlist_id}").status_code == 404


def test_matching_records_reasons_scores_and_avoids_broad_keyword_overmatch(client):
    watchlist_id = _create_watchlist(client)
    client.post(f"/api/watchlists/{watchlist_id}/items", json={"targetType": "company", "targetValue": "NVDA"})
    client.post(f"/api/watchlists/{watchlist_id}/items", json={"targetType": "topic", "targetValue": "AI"})

    matches = client.post(f"/api/watchlists/{watchlist_id}/recompute-matches")
    assert matches.status_code == 200
    items = matches.json()["items"]
    assert any(item["matchMode"] == "alias" and item["matchedObjectId"] == client.fixture_ids["confirmed"] for item in items)
    assert all(item["matchedObjectId"] != client.fixture_ids["unrelated"] for item in items)
    assert all(item["matchScore"] > 0 and item["matchReasons"] for item in items)


def test_personalized_brief_preserves_evidence_status_sections(client):
    watchlist_id = _create_watchlist(client)
    client.post(
        f"/api/watchlists/{watchlist_id}/items",
        json={"targetType": "company", "targetValue": "NVIDIA", "targetEntityId": client.fixture_ids["nvidia"]},
    )
    brief = client.get("/api/personalized/brief", params={"watchlistId": watchlist_id})
    assert brief.status_code == 200
    sections = brief.json()["sections"]

    assert [item["id"] for item in sections["confirmedEvents"]] == [client.fixture_ids["confirmed"]]
    assert sections["risingSignals"][0]["id"] == client.fixture_ids["rising"]
    assert sections["risingSignals"][0]["warning"] == "High signal does not mean confirmed."
    assert sections["disputedClaims"]
    assert sections["evidenceGaps"][0]["description"] == "Official NVIDIA confirmation is missing."
    assert sections["confirmedEvents"][0]["confidenceScore"] != sections["confirmedEvents"][0]["signalScore"]
    assert "Personalization changes ranking, not evidence status." in " ".join(brief.json()["limitations"])


def test_tracking_endpoints_and_source_watchlist(client):
    watchlist_id = _create_watchlist(client)
    client.post(
        f"/api/watchlists/{watchlist_id}/items",
        json={
            "targetType": "source",
            "targetValue": "NVIDIA Blog",
            "targetSourceId": client.fixture_ids["official"],
            "matchMode": "source",
        },
    )

    assert client.get(f"/api/watchlists/{watchlist_id}/matches").status_code == 200
    assert client.get(f"/api/watchlists/{watchlist_id}/events").json()["items"][0]["id"] == client.fixture_ids["confirmed"]
    assert client.get(f"/api/watchlists/{watchlist_id}/claims").json()["items"][0]["id"] == client.fixture_ids["supported"]
    assert client.get(f"/api/watchlists/{watchlist_id}/signals").status_code == 200
    assert client.get(f"/api/watchlists/{watchlist_id}/evidence-gaps").status_code == 200
    assert client.get(f"/api/watchlists/{watchlist_id}/disputed-claims").status_code == 200


def test_ask_watchlist_filter_keeps_evidence_requirement(client):
    watchlist_id = _create_watchlist(client)
    client.post(
        f"/api/watchlists/{watchlist_id}/items",
        json={"targetType": "company", "targetValue": "NVIDIA", "targetEntityId": client.fixture_ids["nvidia"]},
    )
    answer = client.post("/api/ask", json={"question": "What evidence supports this claim?", "watchlistId": watchlist_id})
    assert answer.status_code == 200
    assert answer.json()["citations"]
    assert any("NVIDIA" in claim["text"] for claim in answer.json()["claims"])

    empty_watchlist = client.post("/api/watchlists", json={"name": "Empty watchlist"}).json()["watchlist"]["id"]
    insufficient = client.post("/api/ask", json={"question": "What evidence supports this claim?", "watchlistId": empty_watchlist})
    assert insufficient.status_code == 200
    assert insufficient.json()["directAnswer"] == "insufficient_evidence"
    assert insufficient.json()["citations"] == []
