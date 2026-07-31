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
    ClaimStatus,
    ClaimType,
    CommunityPlatform,
    CommunitySignal,
    Entity,
    Event,
    EventEntity,
    Evidence,
    EvidenceGap,
    EvidenceGapSeverity,
    EvidenceGapStatus,
    EvidenceGapType,
    EvidenceIndependenceGroup,
    EvidenceLevel,
    IngestionMethod,
    RawItem,
    Source,
    SourceRegistry,
    SourceRelationship,
    SourceRelationshipType,
    SourceReliabilityLedger,
    SourceType,
    SupportType,
    TosRiskLevel,
)
from app.models.associations import ClaimEntity
from app.models.enums import EventStatus, Sentiment
from app.services.scoring.confidence_scorer import score_claim_confidence
from app.services.scoring.dispute_scorer import calculate_claim_status
from app.services.scoring.event_score_aggregator import recompute_event_scores
from app.services.scoring.scoring_runner import score_claim
from app.services.scoring.signal_scorer import score_claim_signal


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


def add_source(
    db: Session,
    *,
    source_type: SourceType,
    name: str,
    reliability: float = 80,
    can_confirm: bool = False,
    can_signal: bool = False,
    evidence_level: EvidenceLevel = EvidenceLevel.unknown,
) -> Source:
    source = Source(
        name=name,
        url=f"https://example.invalid/{uuid4()}",
        source_type=source_type,
        reliability_score=reliability,
        domain_expertise=["ai"],
    )
    db.add(source)
    db.flush()
    db.add(
        SourceRegistry(
            source_id=source.id,
            source_type=source_type,
            evidence_level=evidence_level,
            domain_expertise=["ai"],
            reliability_prior=reliability,
            can_confirm_facts=can_confirm,
            can_generate_signals=can_signal,
            requires_corroboration=not can_confirm,
            max_claim_status_allowed=ClaimStatus.confirmed if can_confirm else ClaimStatus.unverified,
            confirmation_scope="own_scope" if can_confirm else "none",
            ingestion_method=IngestionMethod.rss,
            tos_risk_level=TosRiskLevel.low,
        )
    )
    db.add(
        SourceReliabilityLedger(
            source_id=source.id,
            domain="ai",
            historical_accuracy=reliability,
            correction_rate=0,
            primary_source_citation_rate=reliability,
            contradiction_rate=0,
            signal_usefulness=50,
            sample_size=10,
            confidence_interval=10,
        )
    )
    db.flush()
    return source


def add_event(db: Session, title: str = "Model Z release") -> Event:
    event = Event(
        title=title,
        summary="Scoring fixture event.",
        category="ai",
        status=EventStatus.reported,
        importance_score=0,
        confidence_score=0,
        signal_score=0,
        first_seen_at=datetime(2026, 6, 1),
        last_updated_at=datetime(2026, 6, 4),
    )
    db.add(event)
    db.flush()
    return event


def add_raw_item(db: Session, source: Source) -> RawItem:
    raw_item = RawItem(
        source_id=source.id,
        source_type=source.source_type,
        url=f"https://example.invalid/item/{uuid4()}",
        title="Model Z update",
        snippet="Stored fixture text.",
        raw_text="Stored fixture text for scoring.",
        raw_hash=str(uuid4()),
    )
    db.add(raw_item)
    db.flush()
    return raw_item


def add_claim(db: Session, event: Event, *, text: str, claim_type: ClaimType = ClaimType.reported_claim) -> Claim:
    claim = Claim(
        event_id=event.id,
        text=text,
        claim_type=claim_type,
        status=ClaimStatus.unverified,
        confidence_score=0,
        evidence_count=0,
        contradiction_count=0,
    )
    db.add(claim)
    db.flush()
    return claim


def add_evidence(db: Session, claim: Claim, source: Source, support_type: SupportType, reliability: float | None = None) -> Evidence:
    raw_item = add_raw_item(db, source)
    evidence = Evidence(
        claim_id=claim.id,
        source_id=source.id,
        raw_item_id=raw_item.id,
        url=raw_item.url,
        evidence_text=f"{source.name} evidence for {claim.text}",
        support_type=support_type,
        source_reliability_score=reliability if reliability is not None else float(source.reliability_score),
    )
    db.add(evidence)
    db.flush()
    return evidence


def test_official_primary_evidence_produces_high_confirmed_confidence(db_session):
    official = add_source(
        db_session,
        source_type=SourceType.official,
        name="Official AI Lab",
        reliability=100,
        can_confirm=True,
        evidence_level=EvidenceLevel.official_statement,
    )
    event = add_event(db_session)
    claim = add_claim(db_session, event, text="Official AI Lab released Model Z.", claim_type=ClaimType.verified_fact)
    add_evidence(db_session, claim, official, SupportType.primary_evidence, reliability=100)

    result = score_claim(db_session, claim)

    assert result.confidence.score >= 85
    assert result.status == ClaimStatus.confirmed
    assert result.confidence.components["primarySourceScore"] == 100
    assert "Policy-valid primary evidence is present." in result.confidence.reasons


def test_community_high_signal_remains_low_confidence_and_unverified(db_session):
    forum = add_source(
        db_session,
        source_type=SourceType.forum,
        name="Forum",
        reliability=35,
        can_signal=True,
        evidence_level=EvidenceLevel.community_signal,
    )
    event = add_event(db_session, "Community rollout discussion")
    claim = add_claim(db_session, event, text="Users say Model Z is rolling out.", claim_type=ClaimType.community_signal)
    add_evidence(db_session, claim, forum, SupportType.mentions, reliability=35)
    for platform, volume in [
        (CommunityPlatform.reddit, 95),
        (CommunityPlatform.hackernews, 85),
        (CommunityPlatform.github, 70),
    ]:
        db_session.add(
            CommunitySignal(
                event_id=event.id,
                source_id=forum.id,
                platform=platform,
                topic="Model Z rollout",
                volume_score=volume,
                sentiment=Sentiment.mixed,
                credibility_score=30,
            )
        )
    db_session.flush()

    confidence = score_claim_confidence(db_session, claim)
    signal = score_claim_signal(db_session, claim)
    status = calculate_claim_status(claim, confidence)

    assert confidence.score <= 24
    assert signal.score >= 65
    assert status.status == ClaimStatus.unverified
    assert any("Community-only evidence limits confidence" in item for item in confidence.limitations)
    assert any("Mentions" in item for item in confidence.limitations)


def test_mentions_context_secondary_and_blocking_gaps_cap_confidence(db_session):
    news = add_source(
        db_session, source_type=SourceType.news, name="Tech News", reliability=70, evidence_level=EvidenceLevel.secondary_report
    )
    event = add_event(db_session)
    mention_claim = add_claim(db_session, event, text="Article mentions a possible launch.")
    add_evidence(db_session, mention_claim, news, SupportType.mentions)
    add_evidence(db_session, mention_claim, news, SupportType.context)
    assert score_claim_confidence(db_session, mention_claim).score <= 24

    secondary_claim = add_claim(db_session, event, text="Report says Model Z launched.")
    add_evidence(db_session, secondary_claim, news, SupportType.secondary_report)
    secondary_score = score_claim_confidence(db_session, secondary_claim)
    assert secondary_score.score <= 60
    assert any("Secondary-report-only" in item for item in secondary_score.limitations)

    gap_claim = add_claim(db_session, event, text="Model Z beat a benchmark.")
    add_evidence(db_session, gap_claim, news, SupportType.supports)
    db_session.add(
        EvidenceGap(
            claim_id=gap_claim.id,
            gap_type=EvidenceGapType.missing_technical_benchmark,
            description="Need benchmark source.",
            severity=EvidenceGapSeverity.blocking,
            status=EvidenceGapStatus.open,
        )
    )
    db_session.flush()
    gap_score = score_claim_confidence(db_session, gap_claim)
    assert gap_score.score <= 64
    assert gap_score.evidence_gaps
    assert any("Open blocking EvidenceGaps" in item for item in gap_score.limitations)


def test_multiple_derived_reports_count_as_one_independent_source(db_session):
    root = add_source(
        db_session, source_type=SourceType.news, name="Wire Root", reliability=75, evidence_level=EvidenceLevel.secondary_report
    )
    report_a = add_source(
        db_session, source_type=SourceType.news, name="Report A", reliability=75, evidence_level=EvidenceLevel.secondary_report
    )
    report_b = add_source(
        db_session, source_type=SourceType.news, name="Report B", reliability=75, evidence_level=EvidenceLevel.secondary_report
    )
    db_session.add_all(
        [
            SourceRelationship(
                source_id=report_a.id,
                related_source_id=root.id,
                relationship_type=SourceRelationshipType.syndicated_from,
                root_source_id=root.id,
                confidence_score=95,
            ),
            SourceRelationship(
                source_id=report_b.id,
                related_source_id=root.id,
                relationship_type=SourceRelationshipType.derived_from,
                root_source_id=root.id,
                confidence_score=95,
            ),
        ]
    )
    event = add_event(db_session)
    claim = add_claim(db_session, event, text="Reports say Model Z launched.")
    ev_a = add_evidence(db_session, claim, report_a, SupportType.secondary_report)
    ev_b = add_evidence(db_session, claim, report_b, SupportType.secondary_report)
    db_session.add(
        EvidenceIndependenceGroup(
            claim_id=claim.id,
            root_source_id=root.id,
            evidence_ids=[str(ev_a.id), str(ev_b.id)],
            independent_source_count=1,
            derived_source_count=2,
            notes="Syndicated reports share one root.",
        )
    )
    db_session.flush()

    result = score_claim_confidence(db_session, claim)

    assert result.independent_source_count == 1
    assert result.components["independentSourceScore"] == 45
    assert any("one root source" in item for item in result.limitations)


def test_dispute_rules_prediction_and_opinion_not_confirmed(db_session):
    official = add_source(
        db_session,
        source_type=SourceType.official,
        name="Official AI Lab",
        reliability=100,
        can_confirm=True,
        evidence_level=EvidenceLevel.official_statement,
    )
    forum = add_source(
        db_session,
        source_type=SourceType.forum,
        name="Forum",
        reliability=35,
        can_signal=True,
        evidence_level=EvidenceLevel.community_signal,
    )
    event = add_event(db_session)
    disputed = add_claim(db_session, event, text="Forum says Model Z is cancelled.")
    add_evidence(db_session, disputed, forum, SupportType.supports, reliability=35)
    add_evidence(db_session, disputed, official, SupportType.contradicts, reliability=100)
    disputed_result = score_claim(db_session, disputed)
    assert disputed_result.status == ClaimStatus.disputed
    assert disputed_result.confidence.has_major_contradiction

    contradicted = add_claim(db_session, event, text="Model Z was cancelled.")
    add_evidence(db_session, contradicted, official, SupportType.contradicts, reliability=100)
    contradicted_status = calculate_claim_status(contradicted, score_claim_confidence(db_session, contradicted))
    assert contradicted_status.status == ClaimStatus.contradicted

    prediction = add_claim(db_session, event, text="Model Z will dominate next year.", claim_type=ClaimType.prediction)
    add_evidence(db_session, prediction, official, SupportType.primary_evidence, reliability=100)
    assert score_claim(db_session, prediction).status != ClaimStatus.confirmed

    opinion = add_claim(db_session, event, text="Model Z is the best model.", claim_type=ClaimType.opinion)
    add_evidence(db_session, opinion, official, SupportType.primary_evidence, reliability=100)
    assert score_claim(db_session, opinion).status != ClaimStatus.confirmed


def test_score_explanation_and_event_aggregation_keep_signal_separate(db_session):
    official = add_source(
        db_session,
        source_type=SourceType.official,
        name="Official AI Lab",
        reliability=100,
        can_confirm=True,
        evidence_level=EvidenceLevel.official_statement,
    )
    forum = add_source(
        db_session,
        source_type=SourceType.forum,
        name="Forum",
        reliability=35,
        can_signal=True,
        evidence_level=EvidenceLevel.community_signal,
    )
    event = add_event(db_session, "Mixed event")
    confirmed = add_claim(db_session, event, text="Official AI Lab released Model Z.", claim_type=ClaimType.verified_fact)
    community = add_claim(db_session, event, text="Community says rollout is unstable.", claim_type=ClaimType.community_signal)
    add_evidence(db_session, confirmed, official, SupportType.primary_evidence, reliability=100)
    add_evidence(db_session, community, forum, SupportType.mentions, reliability=35)
    entity = Entity(name="Official AI Lab", entity_type="company")
    db_session.add(entity)
    db_session.flush()
    db_session.add(ClaimEntity(claim_id=confirmed.id, entity_id=entity.id, role="issuer"))
    db_session.add(EventEntity(event_id=event.id, entity_id=entity.id, role="subject"))
    db_session.add(
        EvidenceGap(
            claim_id=community.id,
            gap_type=EvidenceGapType.only_community_signal,
            description="Need official confirmation.",
            severity=EvidenceGapSeverity.blocking,
            status=EvidenceGapStatus.open,
        )
    )
    db_session.add(
        CommunitySignal(
            event_id=event.id,
            source_id=forum.id,
            platform=CommunityPlatform.reddit,
            topic="rollout",
            volume_score=95,
            sentiment=Sentiment.mixed,
            credibility_score=30,
        )
    )
    db_session.flush()

    confirmed_result = score_claim(db_session, confirmed)
    community_result = score_claim(db_session, community)
    event_result = recompute_event_scores(db_session, event)

    assert confirmed_result.confidence.score >= 85
    assert community_result.signal.score > community_result.confidence.score
    assert event_result.confidence_score < 85
    assert event_result.signal_score >= community_result.signal.score
    assert event_result.status in {EventStatus.developing, EventStatus.weak_signal, EventStatus.confirmed}


def test_scoring_apis_and_admin_visibility(client, db_session):
    forum = add_source(
        db_session,
        source_type=SourceType.forum,
        name="Forum",
        reliability=35,
        can_signal=True,
        evidence_level=EvidenceLevel.community_signal,
    )
    official = add_source(
        db_session,
        source_type=SourceType.official,
        name="Official AI Lab",
        reliability=100,
        can_confirm=True,
        evidence_level=EvidenceLevel.official_statement,
    )
    event = add_event(db_session, "API scoring event")
    community = add_claim(db_session, event, text="Community reports a surprise release.", claim_type=ClaimType.community_signal)
    disputed = add_claim(db_session, event, text="Community says Model Z was cancelled.")
    add_evidence(db_session, community, forum, SupportType.mentions, reliability=35)
    add_evidence(db_session, disputed, forum, SupportType.supports, reliability=35)
    add_evidence(db_session, disputed, official, SupportType.contradicts, reliability=100)
    db_session.add(
        EvidenceGap(
            claim_id=community.id,
            gap_type=EvidenceGapType.missing_official_confirmation,
            description="Need official source.",
            severity=EvidenceGapSeverity.blocking,
            status=EvidenceGapStatus.open,
        )
    )
    for platform in [CommunityPlatform.reddit, CommunityPlatform.hackernews, CommunityPlatform.github]:
        db_session.add(
            CommunitySignal(
                event_id=event.id,
                source_id=forum.id,
                platform=platform,
                topic="surprise release",
                volume_score=95,
                sentiment=Sentiment.mixed,
                credibility_score=30,
            )
        )
    db_session.commit()

    claim_run = client.post(f"/api/admin/scoring/claims/{community.id}/recompute")
    assert claim_run.status_code == 200
    assert claim_run.json()["scoringRun"]["statusAlias"] == "success"
    client.post(f"/api/admin/scoring/claims/{disputed.id}/recompute")
    event_run = client.post(f"/api/admin/scoring/events/{event.id}/recompute")
    assert event_run.status_code == 200

    score = client.get(f"/api/claims/{community.id}/score").json()["score"]
    assert score["signalScore"] >= 65
    assert score["confidenceScore"] < 45
    assert any("Community-only" in item for item in score["limitations"])

    explanation = client.get(f"/api/claims/{community.id}/score-explanation")
    assert explanation.status_code == 200
    assert "primarySourceScore" in explanation.json()["scoreExplanation"]["components"]
    assert "communityVolume" in explanation.json()["scoreExplanation"]["components"]

    assert client.get(f"/api/events/{event.id}/score").status_code == 200
    assert client.get("/api/admin/scoring-runs").json()["total"] >= 3
    assert client.get("/api/admin/low-confidence-high-signal").json()["items"]
    assert client.get("/api/admin/disputed-claims").json()["items"]
    assert client.get("/api/admin/claims-with-open-evidence-gaps").json()["items"]

    all_run = client.post("/api/admin/scoring/recompute-all")
    assert all_run.status_code == 200
    assert all_run.json()["scoringRun"]["claimsScored"] >= 2
