from datetime import datetime, timedelta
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
    EventCandidateReviewStatus,
    EventItem,
    EventStatus,
    Evidence,
    EvidenceIndependenceGroup,
    EvidenceLevel,
    IngestionMethod,
    RawItem,
    RawItemReviewStatus,
    Sentiment,
    Source,
    SourceRegistry,
    SourceRelationship,
    SourceRelationshipType,
    SourceType,
    SupportType,
    TosRiskLevel,
)
from app.services.clustering.event_candidate_generator import approve_candidate, generate_event_candidates, merge_candidate_into_event
from app.services.timeline.lifecycle_status_calculator import calculate_lifecycle_status, recompute_lifecycle
from app.services.timeline.timeline_builder import rebuild_event_timeline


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


def source(
    db: Session,
    name: str,
    source_type: SourceType,
    *,
    can_confirm: bool = False,
    can_signal: bool = False,
    evidence_level: EvidenceLevel = EvidenceLevel.unknown,
) -> Source:
    item = Source(
        name=name,
        url=f"https://example.invalid/{uuid4()}",
        source_type=source_type,
        reliability_score=90 if can_confirm else 60,
        domain_expertise=["ai"],
    )
    db.add(item)
    db.flush()
    db.add(
        SourceRegistry(
            source_id=item.id,
            source_type=source_type,
            evidence_level=evidence_level,
            domain_expertise=["ai"],
            reliability_prior=item.reliability_score,
            can_confirm_facts=can_confirm,
            can_generate_signals=can_signal,
            requires_corroboration=not can_confirm,
            max_claim_status_allowed=ClaimStatus.confirmed if can_confirm else ClaimStatus.unverified,
            confirmation_scope="own_scope" if can_confirm else "none",
            ingestion_method=IngestionMethod.rss,
            tos_risk_level=TosRiskLevel.low,
        )
    )
    db.flush()
    return item


def staging_event(db: Session, title: str = "Staging event") -> Event:
    event = Event(
        title=title,
        summary="Temporary extraction event.",
        category="ai",
        status=EventStatus.developing,
        first_seen_at=datetime(2026, 6, 1),
        last_updated_at=datetime(2026, 6, 1),
    )
    db.add(event)
    db.flush()
    return event


def raw(
    db: Session,
    src: Source,
    title: str,
    *,
    text: str | None = None,
    published_at: datetime | None = None,
) -> RawItem:
    item = RawItem(
        source_id=src.id,
        source_type=src.source_type,
        url=f"https://example.invalid/item/{uuid4()}",
        title=title,
        snippet=text or title,
        raw_text=text or title,
        raw_hash=str(uuid4()),
        published_at=published_at or datetime(2026, 6, 1),
        review_status=RawItemReviewStatus.reviewed,
        ingestion_metadata={"category": "ai"},
    )
    db.add(item)
    db.flush()
    return item


def entity(db: Session, name: str, entity_type: str = "company") -> Entity:
    item = Entity(name=name, entity_type=entity_type)
    db.add(item)
    db.flush()
    return item


def claim_with_evidence(
    db: Session,
    event: Event,
    raw_item: RawItem,
    ent: Entity,
    text: str,
    *,
    claim_type: ClaimType = ClaimType.reported_claim,
    status: ClaimStatus = ClaimStatus.unverified,
    confidence: float = 40,
    support_type: SupportType = SupportType.supports,
) -> Claim:
    claim = Claim(
        event_id=event.id,
        text=text,
        claim_type=claim_type,
        status=status,
        confidence_score=confidence,
        evidence_count=1,
        contradiction_count=1 if support_type == SupportType.contradicts else 0,
    )
    db.add(claim)
    db.flush()
    db.add(ClaimEntity(claim_id=claim.id, entity_id=ent.id, role="subject"))
    evidence = Evidence(
        claim_id=claim.id,
        source_id=raw_item.source_id,
        raw_item_id=raw_item.id,
        url=raw_item.url,
        evidence_text=text,
        support_type=support_type,
        source_reliability_score=raw_item.source.reliability_score,
    )
    db.add(evidence)
    db.flush()
    return claim


def test_same_event_clusters_correctly(db_session):
    official = source(db_session, "Official Lab", SourceType.official, can_confirm=True, evidence_level=EvidenceLevel.official_statement)
    news = source(db_session, "AI News", SourceType.news, evidence_level=EvidenceLevel.independent_report)
    lab = entity(db_session, "Official Lab")
    event = staging_event(db_session)
    raw_one = raw(db_session, official, "Official Lab releases Model Z", text="Official Lab releases Model Z today.")
    raw_two = raw(db_session, news, "Official Lab releases Model Z", text="AI News reports Official Lab releases Model Z today.")
    claim_with_evidence(
        db_session,
        event,
        raw_one,
        lab,
        "Official Lab released Model Z.",
        status=ClaimStatus.confirmed,
        confidence=90,
        support_type=SupportType.primary_evidence,
    )
    claim_with_evidence(db_session, event, raw_two, lab, "Official Lab released Model Z.", status=ClaimStatus.supported, confidence=70)

    candidates = generate_event_candidates(db_session)

    assert len(candidates) == 1
    assert len({item.raw_item_id for item in candidates[0].items}) == 2
    assert candidates[0].review_status == EventCandidateReviewStatus.pending
    assert candidates[0].status == EventStatus.reported
    assert float(candidates[0].claim_overlap_score) >= 80


def test_unrelated_same_company_title_or_entity_alone_do_not_merge(db_session):
    news = source(db_session, "AI News", SourceType.news, evidence_level=EvidenceLevel.independent_report)
    lab = entity(db_session, "Official Lab")
    event = staging_event(db_session)
    raw_one = raw(db_session, news, "Official Lab announces update", text="Official Lab opens a data center.")
    raw_two = raw(db_session, news, "Official Lab announces update", text="Official Lab faces a model outage.")
    claim_with_evidence(db_session, event, raw_one, lab, "Official Lab opened a data center in Canada.")
    claim_with_evidence(db_session, event, raw_two, lab, "Official Lab had a Model Z outage in Europe.")

    candidates = generate_event_candidates(db_session)

    assert len(candidates) == 2
    assert all(len({item.raw_item_id for item in candidate.items}) == 1 for candidate in candidates)


def test_community_only_candidate_becomes_weak_signal(db_session):
    forum = source(db_session, "Developer Forum", SourceType.forum, can_signal=True, evidence_level=EvidenceLevel.community_signal)
    lab = entity(db_session, "Official Lab")
    event = staging_event(db_session)
    forum_raw = raw(db_session, forum, "Developers discuss Model Z rollout", text="Users report seeing Model Z rollout banners.")
    claim_with_evidence(
        db_session,
        event,
        forum_raw,
        lab,
        "Developers say Model Z rollout banners appeared.",
        claim_type=ClaimType.community_signal,
        support_type=SupportType.mentions,
    )

    candidate = generate_event_candidates(db_session)[0]

    assert candidate.status == EventStatus.weak_signal
    assert float(candidate.cluster_confidence) <= 44
    assert "community_only_candidate_limited_to_weak_signal" in candidate.candidate_reason


def test_source_diversity_is_limited_by_source_independence(db_session):
    root = source(db_session, "Wire Root", SourceType.news, evidence_level=EvidenceLevel.independent_report)
    mirror = source(db_session, "Wire Mirror", SourceType.news, evidence_level=EvidenceLevel.independent_report)
    db_session.add(
        SourceRelationship(
            source_id=mirror.id,
            related_source_id=root.id,
            root_source_id=root.id,
            relationship_type=SourceRelationshipType.derived_from,
            confidence_score=95,
        )
    )
    lab = entity(db_session, "Official Lab")
    event = staging_event(db_session)
    raw_one = raw(db_session, root, "Official Lab releases Model Z")
    raw_two = raw(db_session, mirror, "Official Lab releases Model Z")
    claim_one = claim_with_evidence(db_session, event, raw_one, lab, "Official Lab released Model Z.", confidence=55)
    claim_two = claim_with_evidence(db_session, event, raw_two, lab, "Official Lab released Model Z.", confidence=55)
    for claim in [claim_one, claim_two]:
        db_session.add(
            EvidenceIndependenceGroup(
                claim_id=claim.id,
                root_source_id=root.id,
                evidence_ids=[str(evidence.id) for evidence in claim.evidence_items],
                independent_source_count=1,
                derived_source_count=1,
                notes="Mirror traces to the same root source.",
            )
        )
    db_session.flush()

    candidate = generate_event_candidates(db_session)[0]

    assert float(candidate.source_diversity_score) >= 45
    assert candidate.candidate_metadata["sourceIndependenceScore"] < float(candidate.source_diversity_score)
    assert "Source diversity is limited by source independence/root-source data." in candidate.candidate_metadata["limitations"]


def test_lifecycle_requires_policy_valid_evidence_and_not_signal_alone(db_session):
    forum = source(db_session, "Forum", SourceType.forum, can_signal=True, evidence_level=EvidenceLevel.community_signal)
    official = source(db_session, "Official Lab", SourceType.official, can_confirm=True, evidence_level=EvidenceLevel.official_statement)
    lab = entity(db_session, "Official Lab")
    event = staging_event(db_session)
    event.signal_score = 90
    forum_raw = raw(db_session, forum, "Community says Model Z shipped")
    claim_with_evidence(
        db_session,
        event,
        forum_raw,
        lab,
        "Community says Model Z shipped.",
        claim_type=ClaimType.community_signal,
        support_type=SupportType.mentions,
    )
    assert calculate_lifecycle_status(event).status == EventStatus.weak_signal

    official_raw = raw(db_session, official, "Official Lab confirms Model Z shipped")
    claim_with_evidence(
        db_session,
        event,
        official_raw,
        lab,
        "Official Lab shipped Model Z.",
        claim_type=ClaimType.verified_fact,
        status=ClaimStatus.confirmed,
        confidence=95,
        support_type=SupportType.primary_evidence,
    )
    assert calculate_lifecycle_status(event).status == EventStatus.confirmed

    denial_raw = raw(db_session, official, "Official Lab denies Model Z shipped", published_at=datetime(2026, 6, 2))
    claim_with_evidence(
        db_session,
        event,
        denial_raw,
        lab,
        "Official Lab denies Model Z shipped.",
        claim_type=ClaimType.disputed_claim,
        status=ClaimStatus.contradicted,
        confidence=90,
        support_type=SupportType.contradicts,
    )
    assert calculate_lifecycle_status(event).status == EventStatus.disputed


def test_timeline_is_chronological_and_includes_required_types(db_session):
    official = source(db_session, "Official Lab", SourceType.official, can_confirm=True, evidence_level=EvidenceLevel.official_statement)
    forum = source(db_session, "Forum", SourceType.forum, can_signal=True, evidence_level=EvidenceLevel.community_signal)
    lab = entity(db_session, "Official Lab")
    event = staging_event(db_session)
    official_raw = raw(db_session, official, "Official Lab confirms Model Z", published_at=datetime(2026, 6, 2))
    denial_raw = raw(db_session, official, "Official Lab denies outage rumor", published_at=datetime(2026, 6, 3))
    db_session.add_all(
        [
            EventItem(event_id=event.id, raw_item_id=official_raw.id, relevance_score=95),
            EventItem(event_id=event.id, raw_item_id=denial_raw.id, relevance_score=80),
        ]
    )
    claim_with_evidence(
        db_session,
        event,
        official_raw,
        lab,
        "Official Lab confirmed Model Z.",
        claim_type=ClaimType.verified_fact,
        status=ClaimStatus.confirmed,
        confidence=95,
        support_type=SupportType.primary_evidence,
    )
    claim_with_evidence(
        db_session,
        event,
        denial_raw,
        lab,
        "Official Lab denied the outage rumor.",
        claim_type=ClaimType.disputed_claim,
        status=ClaimStatus.contradicted,
        confidence=80,
        support_type=SupportType.contradicts,
    )
    db_session.add(
        CommunitySignal(
            event_id=event.id,
            source_id=forum.id,
            platform=CommunityPlatform.forum,
            topic="Model Z rumor",
            volume_score=80,
            sentiment=Sentiment.mixed,
            credibility_score=25,
            first_seen_at=datetime(2026, 6, 1),
        )
    )
    recompute_lifecycle(db_session, event)

    items = rebuild_event_timeline(db_session, event)
    timeline_types = [item.timeline_type for item in items]
    dates = [item.happened_at for item in items]

    assert dates == sorted(dates)
    assert {"first_seen", "community_signal", "official_statement", "confirmation", "denial", "status_change"}.issubset(set(timeline_types))


def test_candidate_approval_reject_and_unsafe_merge_guard(db_session):
    official = source(db_session, "Official Lab", SourceType.official, can_confirm=True, evidence_level=EvidenceLevel.official_statement)
    lab = entity(db_session, "Official Lab")
    event = staging_event(db_session, "Existing production event")
    existing_raw = raw(db_session, official, "Official Lab releases Model Z")
    db_session.add(EventItem(event_id=event.id, raw_item_id=existing_raw.id, relevance_score=95))
    claim_with_evidence(
        db_session,
        event,
        existing_raw,
        lab,
        "Official Lab released Model Z.",
        claim_type=ClaimType.verified_fact,
        status=ClaimStatus.confirmed,
        confidence=95,
        support_type=SupportType.primary_evidence,
    )

    candidate_raw = raw(db_session, official, "Official Lab buys a data center", published_at=datetime(2026, 6, 1) + timedelta(days=1))
    claim_with_evidence(
        db_session, staging_event(db_session), candidate_raw, lab, "Official Lab acquired a data center company.", confidence=70
    )
    candidate = generate_event_candidates(db_session)[0]

    with pytest.raises(Exception) as unsafe:
        merge_candidate_into_event(db_session, candidate.id, event.id)
    assert "UNSAFE_EVENT_MERGE" in str(unsafe.value)

    isolated_raw = raw(db_session, official, "Official Lab publishes safety note", published_at=datetime(2026, 6, 4))
    claim_with_evidence(db_session, staging_event(db_session), isolated_raw, lab, "Official Lab published a safety note.", confidence=70)
    approved_candidate = generate_event_candidates(db_session)[0]
    before_events = db_session.query(Event).count()
    approved_event = approve_candidate(db_session, approved_candidate.id)
    assert db_session.query(Event).count() == before_events + 1
    assert db_session.query(EventItem).filter(EventItem.event_id == approved_event.id).count() == 1

    reject_raw = raw(db_session, official, "Official Lab publishes another note", published_at=datetime(2026, 6, 5))
    claim_with_evidence(db_session, staging_event(db_session), reject_raw, lab, "Official Lab published another note.", confidence=70)
    reject_candidate = generate_event_candidates(db_session)[0]
    before_reject = db_session.query(Event).count()
    from app.services.clustering.event_candidate_generator import reject_candidate as reject

    rejected = reject(db_session, reject_candidate.id)
    assert rejected.review_status == EventCandidateReviewStatus.rejected
    assert db_session.query(Event).count() == before_reject


def test_step8a_apis_work(client):
    db = next(client.app.dependency_overrides[get_db]())
    official = source(db, "Official API Lab", SourceType.official, can_confirm=True, evidence_level=EvidenceLevel.official_statement)
    lab = entity(db, "Official API Lab")
    extraction_event = staging_event(db)
    api_raw = raw(db, official, "Official API Lab releases Model A")
    claim_with_evidence(
        db,
        extraction_event,
        api_raw,
        lab,
        "Official API Lab released Model A.",
        claim_type=ClaimType.verified_fact,
        status=ClaimStatus.confirmed,
        confidence=95,
        support_type=SupportType.primary_evidence,
    )
    db.commit()

    run_response = client.post("/api/admin/clustering/run", json={"limit": 20})
    assert run_response.status_code == 200
    run_id = run_response.json()["clusteringRun"]["id"]
    assert client.get(f"/api/admin/clustering/runs/{run_id}").status_code == 200

    candidates = client.get("/api/admin/event-candidates").json()["items"]
    assert candidates
    candidate_id = candidates[0]["id"]
    assert client.get(f"/api/admin/event-candidates/{candidate_id}").status_code == 200

    approve_response = client.post(f"/api/admin/event-candidates/{candidate_id}/approve")
    assert approve_response.status_code == 200
    event_id = approve_response.json()["event"]["id"]
    assert client.post(f"/api/admin/events/{event_id}/rebuild-timeline").status_code == 200
    assert client.get(f"/api/events/{event_id}/timeline").status_code == 200
    assert client.post(f"/api/admin/events/{event_id}/recompute-lifecycle").status_code == 200
    assert client.get(f"/api/events/{event_id}/lifecycle").status_code == 200
    assert client.get(f"/api/events/{event_id}/related").status_code == 200
