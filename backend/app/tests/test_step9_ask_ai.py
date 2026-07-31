from datetime import datetime
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db
from app.core.config import get_settings
from app.db.base import Base
from app.main import app
from app.models import (
    AskRun,
    Claim,
    ClaimStatus,
    ClaimType,
    CommunityPlatform,
    CommunitySignal,
    DataOrigin,
    Entity,
    Event,
    EventStatus,
    Evidence,
    EvidenceGap,
    EvidenceGapSeverity,
    EvidenceGapStatus,
    EvidenceGapType,
    EvidenceIndependenceGroup,
    EvidenceLevel,
    IngestionMethod,
    RawItem,
    ScoreExplanation,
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
from app.models.associations import ClaimEntity, EventEntity
from app.services.ask.answer_generator import generate_answer
from app.services.ask.ask_schemas import AskFilters, AskQueryType
from app.services.ask.citation_validator import validate_citations
from app.services.ask.evidence_context_builder import build_evidence_context
from app.services.ask.graph_augmented_retriever import retrieve_for_ask
from app.services.ask.insufficiency_detector import detect_insufficiency
from app.services.ask.metadata_filter_builder import build_filters
from app.services.ask.question_classifier import classify_question
from app.services.ask.uncertainty_builder import build_uncertainties
from app.services.graph.graph_builder import build_graph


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
        get_settings.cache_clear()


@pytest.fixture()
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    get_settings.cache_clear()


def source(
    db: Session, name: str, source_type: SourceType, *, can_confirm: bool, level: EvidenceLevel, corroboration: bool = False
) -> Source:
    item = Source(name=name, url=f"https://example.invalid/{uuid4()}", source_type=source_type, reliability_score=90 if can_confirm else 35)
    db.add(item)
    db.flush()
    db.add(
        SourceRegistry(
            source_id=item.id,
            source_type=source_type,
            evidence_level=level,
            reliability_prior=item.reliability_score,
            can_confirm_facts=can_confirm,
            can_generate_signals=source_type in {SourceType.forum, SourceType.social},
            requires_corroboration=corroboration,
            max_claim_status_allowed=ClaimStatus.confirmed if can_confirm else ClaimStatus.unverified,
            confirmation_scope="own_scope" if can_confirm else "none",
            ingestion_method=IngestionMethod.rss,
            tos_risk_level=TosRiskLevel.low,
        )
    )
    db.flush()
    return item


def raw(db: Session, item_source: Source, title: str) -> RawItem:
    item = RawItem(
        source_id=item_source.id,
        source_type=item_source.source_type,
        url=f"https://example.invalid/raw/{uuid4()}",
        title=title,
        snippet=title,
        raw_hash=str(uuid4()),
    )
    db.add(item)
    db.flush()
    return item


def evidence(db: Session, claim: Claim, item_source: Source, support_type: SupportType, text: str) -> Evidence:
    item_raw = raw(db, item_source, text[:80])
    item = Evidence(
        claim_id=claim.id,
        source_id=item_source.id,
        raw_item_id=item_raw.id,
        url=item_raw.url,
        evidence_text=text,
        support_type=support_type,
        source_reliability_score=item_source.reliability_score,
    )
    db.add(item)
    db.flush()
    return item


def claim(db: Session, event: Event, entity: Entity, text: str, claim_type: ClaimType, status: ClaimStatus, confidence: int) -> Claim:
    item = Claim(event_id=event.id, text=text, claim_type=claim_type, status=status, confidence_score=confidence, evidence_count=1)
    db.add(item)
    db.flush()
    db.add(ClaimEntity(claim_id=item.id, entity_id=entity.id, role="subject"))
    db.flush()
    return item


def seed_ask_fixture(db: Session) -> dict[str, UUID]:
    official = source(db, "Official Primary", SourceType.official, can_confirm=True, level=EvidenceLevel.official_statement)
    denial = source(db, "Official Denial", SourceType.government, can_confirm=True, level=EvidenceLevel.official_statement)
    news = source(db, "Secondary News", SourceType.news, can_confirm=False, level=EvidenceLevel.secondary_report)
    forum = source(db, "Community Forum", SourceType.forum, can_confirm=False, level=EvidenceLevel.community_signal)
    social = source(db, "Social Thread", SourceType.social, can_confirm=False, level=EvidenceLevel.social_signal)
    db.add(
        SourceRelationship(
            source_id=official.id, related_source_id=denial.id, relationship_type=SourceRelationshipType.independent, confidence_score=95
        )
    )

    entity = Entity(name="Acme AI", entity_type="company")
    event = Event(
        title="Acme AI launches Model Q",
        status=EventStatus.confirmed,
        category="ai",
        confidence_score=88,
        signal_score=76,
        first_seen_at=datetime(2026, 6, 1),
    )
    db.add_all([entity, event])
    db.flush()
    db.add(EventEntity(event_id=event.id, entity_id=entity.id, role="issuer"))

    supported = claim(db, event, entity, "Acme AI launched Model Q.", ClaimType.verified_fact, ClaimStatus.confirmed, 92)
    disputed = claim(db, event, entity, "Acme AI delayed Model Q.", ClaimType.disputed_claim, ClaimStatus.disputed, 62)
    mention = claim(
        db, event, entity, "Acme AI Model Q is discussed by developers.", ClaimType.community_signal, ClaimStatus.unverified, 25
    )
    context_claim = claim(
        db, event, entity, "Acme AI Model Q has enterprise context.", ClaimType.reported_claim, ClaimStatus.unverified, 30
    )
    secondary = claim(db, event, entity, "Acme AI opened Model Q beta.", ClaimType.reported_claim, ClaimStatus.supported, 55)
    policy_invalid = claim(db, event, entity, "Acme AI privately shipped Model Q.", ClaimType.reported_claim, ClaimStatus.unverified, 40)

    supported_ev = evidence(db, supported, official, SupportType.primary_evidence, "Official Primary says Acme AI launched Model Q.")
    evidence(db, disputed, denial, SupportType.contradicts, "Official Denial says Acme AI did not delay Model Q.")
    mention_ev = evidence(db, mention, forum, SupportType.mentions, "Community Forum users mention Acme AI Model Q.")
    context_ev = evidence(
        db, context_claim, news, SupportType.context, "Secondary News gives context for Acme AI Model Q enterprise plans."
    )
    evidence(db, secondary, news, SupportType.supports, "Secondary News reports Acme AI opened Model Q beta.")
    policy_invalid_ev = evidence(db, policy_invalid, social, SupportType.supports, "Social Thread says Acme AI privately shipped Model Q.")

    db.add(
        EvidenceGap(
            claim_id=mention.id,
            gap_type=EvidenceGapType.only_community_signal,
            description="Only community discussion is present.",
            severity=EvidenceGapSeverity.blocking,
            status=EvidenceGapStatus.open,
        )
    )
    db.add(
        EvidenceGap(
            claim_id=secondary.id,
            gap_type=EvidenceGapType.missing_primary_source,
            description="Primary source is missing for beta claim.",
            severity=EvidenceGapSeverity.high,
            status=EvidenceGapStatus.open,
        )
    )
    db.add(
        EvidenceIndependenceGroup(
            claim_id=supported.id,
            root_source_id=official.id,
            evidence_ids=[str(supported_ev.id)],
            independent_source_count=1,
            derived_source_count=0,
        )
    )
    db.add(
        CommunitySignal(
            event_id=event.id,
            source_id=forum.id,
            platform=CommunityPlatform.forum,
            topic="Model Q launch",
            volume_score=85,
            sentiment=Sentiment.mixed,
            credibility_score=20,
        )
    )
    db.add(
        TimelineItem(
            event_id=event.id,
            happened_at=datetime(2026, 6, 1),
            description="Official launch statement was published.",
            source_id=official.id,
            claim_id=supported.id,
            evidence_id=supported_ev.id,
            confidence_score=92,
            timeline_type="official_statement",
        )
    )
    db.add(
        ScoreExplanation(
            target_type="event",
            target_id=event.id,
            confidence_score=88,
            signal_score=76,
            status="confirmed",
            components_json={"signal_reasons": ["High community volume across retrieved community paths."]},
            reasons_json=["Official primary evidence supports the launch."],
            limitations_json=["One claim still lacks primary beta evidence."],
            evidence_gaps_json=[{"description": "Primary source is missing for beta claim."}],
        )
    )
    db.commit()
    build_graph(db)
    return {
        "event": event.id,
        "supported": supported.id,
        "disputed": disputed.id,
        "mention": mention.id,
        "context": context_claim.id,
        "secondary": secondary.id,
        "policy_invalid": policy_invalid.id,
        "supported_ev": supported_ev.id,
        "mention_ev": mention_ev.id,
        "context_ev": context_ev.id,
        "policy_invalid_ev": policy_invalid_ev.id,
        "official": official.id,
        "news": news.id,
    }


def ask_context(db: Session, question: str, query_type: AskQueryType, filters: AskFilters) -> tuple[dict, list]:
    retrieval = retrieve_for_ask(db, question, query_type, build_filters(filters))
    context = build_evidence_context(db, question, query_type, retrieval)
    validations = validate_citations(db, context)
    return context, validations


def test_question_classifier_supported_unsupported_and_chinese():
    assert classify_question("What evidence supports this claim?").queryType == AskQueryType.claim_support_check
    assert classify_question("有没有反方证据？").queryType == AskQueryType.contradiction_check
    assert classify_question("官方和社区说法有什么冲突？").queryType == AskQueryType.source_comparison
    assert classify_question("这个说法有证据吗？").queryType == AskQueryType.claim_support_check
    assert classify_question("Predict NVIDIA revenue next year").queryType == AskQueryType.unsupported_prediction
    assert classify_question("Should I buy this AI stock?").queryType == AskQueryType.financial_advice


def test_metadata_filters_affect_retrieval(db_session):
    ids = seed_ask_fixture(db_session)
    official_context, _ = ask_context(
        db_session,
        "Is this claim supported?",
        AskQueryType.claim_support_check,
        AskFilters(claimId=ids["supported"], sourceTypes=[SourceType.official]),
    )
    news_context, _ = ask_context(
        db_session,
        "Is this claim supported?",
        AskQueryType.claim_support_check,
        AskFilters(claimId=ids["supported"], sourceTypes=[SourceType.news]),
    )
    primary_context, _ = ask_context(
        db_session,
        "Is this claim supported?",
        AskQueryType.claim_support_check,
        AskFilters(claimId=ids["secondary"], requirePrimaryEvidence=True),
    )
    confidence_context, _ = ask_context(
        db_session,
        "Summarize this event with evidence.",
        AskQueryType.event_summary_with_evidence,
        AskFilters(eventId=ids["event"], minConfidence=90),
    )
    no_independence_context, _ = ask_context(
        db_session,
        "Is this claim supported?",
        AskQueryType.claim_support_check,
        AskFilters(claimId=ids["supported"], requireIndependentSources=True),
    )
    claim_type_context, _ = ask_context(
        db_session,
        "Summarize this event with evidence.",
        AskQueryType.event_summary_with_evidence,
        AskFilters(eventId=ids["event"], claimTypes=[ClaimType.verified_fact]),
    )

    assert official_context["supportingEvidence"]
    assert news_context["supportingEvidence"] == []
    assert primary_context["supportingEvidence"] == []
    assert {item["text"] for item in confidence_context["claims"]} == {"Acme AI launched Model Q."}
    assert no_independence_context["supportingEvidence"] == []
    assert {item["claimType"] for item in claim_type_context["claims"]} == {ClaimType.verified_fact}


def test_ask_excludes_seed_origin_records_from_retrieval(db_session, monkeypatch):
    monkeypatch.setenv("APP_ENV", "staging")
    get_settings.cache_clear()
    ids = seed_ask_fixture(db_session)
    event = db_session.get(Event, ids["event"])
    supported = db_session.get(Claim, ids["supported"])
    supported_ev = db_session.get(Evidence, ids["supported_ev"])
    event.data_origin = DataOrigin.seed
    supported.data_origin = DataOrigin.seed
    supported_ev.data_origin = DataOrigin.seed
    db_session.commit()

    context, validations = ask_context(
        db_session,
        "Is this claim supported?",
        AskQueryType.claim_support_check,
        AskFilters(claimId=ids["supported"]),
    )

    assert context["claims"] == []
    assert context["supportingEvidence"] == []
    assert validations == []


def test_graph_retrieval_context_trace_ids_and_paths(db_session):
    ids = seed_ask_fixture(db_session)
    retrieval = retrieve_for_ask(
        db_session, "Is this claim supported?", AskQueryType.claim_support_check, build_filters(AskFilters(claimId=ids["supported"]))
    )
    assert retrieval["traceId"]
    assert retrieval["graphPaths"]
    assert retrieval["supportingEvidence"][0]["path"]["nodes"]


def test_unscoped_ask_uses_question_relevance_instead_of_entire_corpus(db_session):
    seed_ask_fixture(db_session)

    relevant = retrieve_for_ask(
        db_session,
        "What evidence supports the Acme Model Q launch?",
        AskQueryType.claim_support_check,
        build_filters(AskFilters()),
    )
    unrelated = retrieve_for_ask(
        db_session,
        "What evidence supports the Zebra merger?",
        AskQueryType.claim_support_check,
        build_filters(AskFilters()),
    )

    assert relevant["claims"]
    assert all("Acme" in item.text for item in relevant["claims"])
    assert unrelated["claims"] == []
    assert unrelated["supportingEvidence"] == []


def test_citation_validator_accepts_and_rejects_required_cases(db_session):
    ids = seed_ask_fixture(db_session)
    support_context, support_validations = ask_context(
        db_session, "Is this claim supported?", AskQueryType.claim_support_check, AskFilters(claimId=ids["supported"])
    )
    mention_context, mention_validations = ask_context(
        db_session, "Is this claim supported?", AskQueryType.claim_support_check, AskFilters(claimId=ids["mention"])
    )
    context_context, context_validations = ask_context(
        db_session, "Is this claim supported?", AskQueryType.claim_support_check, AskFilters(claimId=ids["context"])
    )
    invalid_context, invalid_validations = ask_context(
        db_session, "Is this claim supported?", AskQueryType.claim_support_check, AskFilters(claimId=ids["policy_invalid"])
    )

    assert any(item.valid and item.citation for item in support_validations)
    assert any(not item.valid and item.usage_type == "mentions_only" for item in mention_validations)
    assert any(not item.valid and item.usage_type == "context" for item in context_validations)
    assert any(not item.valid and "does not allow" in "; ".join(item.notes) for item in invalid_validations)

    broken = support_context.copy()
    broken["retrievedEvidenceObjects"] = {
        "supporting": [{"evidence": support_validations[0].evidence, "path": {"nodes": [], "edges": []}}],
        "contradicting": [],
        "mentions_only": [],
        "context": [],
    }
    assert validate_citations(db_session, broken)[0].valid is False


def test_insufficiency_detector_cases(db_session):
    ids = seed_ask_fixture(db_session)
    mention_context, mention_validations = ask_context(
        db_session, "Is this confirmed?", AskQueryType.claim_support_check, AskFilters(claimId=ids["mention"])
    )
    support_context, support_validations = ask_context(
        db_session, "Is this claim supported?", AskQueryType.claim_support_check, AskFilters(claimId=ids["supported"])
    )
    gap_context, gap_validations = ask_context(
        db_session,
        "Is beta supported?",
        AskQueryType.claim_support_check,
        AskFilters(claimId=ids["secondary"], requirePrimaryEvidence=True),
    )
    signal_context, signal_validations = ask_context(
        db_session, "Why is signal high?", AskQueryType.signal_explanation, AskFilters(eventId=ids["event"], includeCommunitySignals=True)
    )

    assert detect_insufficiency(AskQueryType.claim_support_check, mention_context, mention_validations)[0] == "insufficient_evidence"
    assert detect_insufficiency(AskQueryType.claim_support_check, support_context, support_validations)[0] == "supported"
    assert detect_insufficiency(AskQueryType.claim_support_check, gap_context, gap_validations)[0] == "insufficient_evidence"
    assert detect_insufficiency(AskQueryType.signal_explanation, signal_context, signal_validations)[0] in {
        "signal_only",
        "insufficient_evidence",
    }


def test_corroboration_policy_requires_two_independent_sources(db_session):
    ids = seed_ask_fixture(db_session)
    official = db_session.get(Source, ids["official"])
    official.registry.requires_corroboration = True
    db_session.get(Evidence, ids["supported_ev"]).support_type = SupportType.supports
    group = db_session.query(EvidenceIndependenceGroup).filter(EvidenceIndependenceGroup.claim_id == ids["supported"]).one()
    group.independent_source_count = 1
    db_session.commit()

    context, validations = ask_context(
        db_session,
        "Is this claim supported?",
        AskQueryType.claim_support_check,
        AskFilters(claimId=ids["supported"]),
    )
    assert (
        detect_insufficiency(
            AskQueryType.claim_support_check,
            context,
            validations,
        )[0]
        == "insufficient_evidence"
    )

    second_source = source(
        db_session,
        "Independent Filing",
        SourceType.government,
        can_confirm=True,
        level=EvidenceLevel.primary_record,
        corroboration=True,
    )
    evidence(
        db_session,
        db_session.get(Claim, ids["supported"]),
        second_source,
        SupportType.supports,
        "An independent filing confirms the Model Q launch.",
    )
    db_session.commit()
    context, validations = ask_context(
        db_session,
        "Is this claim supported?",
        AskQueryType.claim_support_check,
        AskFilters(claimId=ids["supported"]),
    )
    assert (
        detect_insufficiency(
            AskQueryType.claim_support_check,
            context,
            validations,
        )[0]
        == "supported"
    )


def test_answer_generator_sections_and_no_invented_citations(db_session):
    ids = seed_ask_fixture(db_session)
    context, validations = ask_context(
        db_session, "Summarize this event with evidence.", AskQueryType.event_summary_with_evidence, AskFilters(eventId=ids["event"])
    )
    direct_answer, reasons = detect_insufficiency(AskQueryType.event_summary_with_evidence, context, validations)
    answer = generate_answer(context, direct_answer, validations, build_uncertainties(context, direct_answer, reasons))

    for heading in [
        "Direct Answer",
        "Evidence Supported Claims",
        "Contradicting or Limiting Evidence",
        "Evidence Gaps / Uncertainty",
        "Confidence / Signal Note",
        "Sources",
    ]:
        assert heading in answer.answer
    assert answer.citations
    assert all(
        str(citation.evidenceId) in {str(ids["supported_ev"])} or citation.supportType == "contradicts" for citation in answer.citations
    )
    assert "Community signal is not factual confirmation" in answer.answer


def test_post_ask_and_admin_endpoints(client, db_session):
    ids = seed_ask_fixture(db_session)
    supported = client.post("/api/ask", json={"question": "Is this claim supported?", "filters": {"claimId": str(ids["supported"])}})
    assert supported.status_code == 200
    body = supported.json()
    assert body["directAnswer"] == "supported"
    assert body["citations"]
    assert body["graphTraceId"]

    event_summary = client.post(
        "/api/ask", json={"question": "Summarize this event with evidence.", "filters": {"eventId": str(ids["event"])}}
    )
    assert event_summary.status_code == 200
    assert event_summary.json()["claims"]

    unsupported = client.post("/api/ask", json={"question": "Predict the stock price next year", "filters": {"eventId": str(ids["event"])}})
    assert unsupported.status_code == 200
    assert unsupported.json()["directAnswer"] == "unsupported"
    assert unsupported.json()["citations"] == []

    invalid = client.post("/api/ask", json={"question": "Is this claim supported?", "filters": {"minConfidence": 101}})
    assert invalid.status_code == 422

    runs = client.get("/api/admin/ask-runs")
    assert runs.status_code == 200
    assert runs.json()["total"] >= 3
    run_id = runs.json()["items"][0]["id"]
    assert client.get(f"/api/admin/ask-runs/{run_id}").status_code == 200
    assert client.get(f"/api/admin/ask-runs/{run_id}/evidence").status_code == 200
    assert db_session.query(AskRun).count() >= 3
