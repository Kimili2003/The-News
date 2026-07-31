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
    AskRun,
    AskRunEvidence,
    Claim,
    ClaimStatus,
    ClaimType,
    EvaluationSample,
    EvaluationSampleType,
    EvaluationTargetType,
    Event,
    EventStatus,
    Evidence,
    EvidenceGap,
    EvidenceGapSeverity,
    EvidenceGapStatus,
    EvidenceGapType,
    EvidenceLevel,
    GraphRetrievalQueryType,
    IngestionMethod,
    QAFinding,
    QAFindingCategory,
    QAFindingSeverity,
    RawItem,
    ScoreExplanation,
    Source,
    SourceRegistry,
    SourceRelationship,
    SourceRelationshipType,
    SourceType,
    SupportType,
    TosRiskLevel,
)
from app.services.evaluation.ask_answer_evaluator import evaluate_ask_answer
from app.services.evaluation.citation_evaluator import evaluate_citations
from app.services.evaluation.claim_support_evaluator import evaluate_claim_support
from app.services.evaluation.evaluation_sampler import EvaluationSampler
from app.services.evaluation.graph_retrieval_evaluator import evaluate_graph_retrieval
from app.services.evaluation.qa_audit_runner import run_qa_audit
from app.services.evaluation.scoring_calibration_evaluator import evaluate_scoring_calibration
from app.services.evaluation.source_policy_evaluator import evaluate_source_policy
from app.services.graph.graph_builder import build_graph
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


def add_source(db: Session, source_type: SourceType, *, name: str, can_confirm: bool, level: EvidenceLevel, tos=TosRiskLevel.low) -> Source:
    source = Source(
        name=name, url=f"https://example.invalid/{uuid4()}", source_type=source_type, reliability_score=90 if can_confirm else 35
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
            tos_risk_level=tos,
        )
    )
    db.flush()
    return source


def add_raw(db: Session, source: Source, title: str) -> RawItem:
    raw = RawItem(
        source_id=source.id,
        source_type=source.source_type,
        url=f"https://example.invalid/raw/{uuid4()}",
        title=title,
        snippet=title,
        raw_hash=str(uuid4()),
    )
    db.add(raw)
    db.flush()
    return raw


def add_claim(
    db: Session, event: Event, text: str, *, claim_type=ClaimType.reported_claim, status=ClaimStatus.supported, confidence=75
) -> Claim:
    claim = Claim(event_id=event.id, text=text, claim_type=claim_type, status=status, confidence_score=confidence, evidence_count=1)
    db.add(claim)
    db.flush()
    return claim


def add_evidence(db: Session, claim: Claim, source: Source, support_type: SupportType, text: str) -> Evidence:
    raw = add_raw(db, source, text[:80])
    evidence = Evidence(
        claim_id=claim.id,
        source_id=source.id,
        raw_item_id=raw.id,
        url=raw.url,
        evidence_text=text,
        support_type=support_type,
        source_reliability_score=source.reliability_score,
    )
    db.add(evidence)
    db.flush()
    return evidence


def seed_fixture(db: Session) -> dict:
    official = add_source(db, SourceType.official, name="Official Lab", can_confirm=True, level=EvidenceLevel.official_statement)
    forum = add_source(db, SourceType.forum, name="Forum", can_confirm=False, level=EvidenceLevel.community_signal)
    news = add_source(db, SourceType.news, name="News", can_confirm=False, level=EvidenceLevel.secondary_report)
    prohibited = add_source(
        db, SourceType.social, name="Blocked Social", can_confirm=False, level=EvidenceLevel.social_signal, tos=TosRiskLevel.prohibited
    )
    db.add(
        SourceRelationship(
            source_id=news.id,
            related_source_id=official.id,
            root_source_id=official.id,
            relationship_type=SourceRelationshipType.derived_from,
            confidence_score=90,
        )
    )

    event = Event(
        title="Official Lab releases Model E",
        status=EventStatus.developing,
        confidence_score=35,
        signal_score=88,
        first_seen_at=datetime(2026, 6, 1),
    )
    db.add(event)
    db.flush()

    supported = add_claim(
        db, event, "Official Lab released Model E.", claim_type=ClaimType.verified_fact, status=ClaimStatus.confirmed, confidence=90
    )
    supported_ev = add_evidence(db, supported, official, SupportType.primary_evidence, "Official Lab says it released Model E.")
    mention_only = add_claim(
        db, event, "Official Lab quietly shipped Model E.", claim_type=ClaimType.reported_claim, status=ClaimStatus.supported, confidence=70
    )
    mention_ev = add_evidence(db, mention_only, forum, SupportType.mentions, "Forum users mention Model E shipping rumors.")
    community_high_confidence = add_claim(
        db, event, "Users say Model E is unstable.", claim_type=ClaimType.community_signal, status=ClaimStatus.confirmed, confidence=72
    )
    add_evidence(db, community_high_confidence, forum, SupportType.supports, "Forum users say Model E is unstable.")
    secondary = add_claim(
        db, event, "News says Model E beta opened.", claim_type=ClaimType.reported_claim, status=ClaimStatus.supported, confidence=75
    )
    add_evidence(db, secondary, news, SupportType.secondary_report, "News reports Model E beta opened.")
    blocked = add_claim(
        db,
        event,
        "Social says Model E shipped privately.",
        claim_type=ClaimType.reported_claim,
        status=ClaimStatus.supported,
        confidence=60,
    )
    add_evidence(db, blocked, prohibited, SupportType.supports, "Blocked social post says Model E shipped privately.")

    db.add(
        EvidenceGap(
            claim_id=community_high_confidence.id,
            gap_type=EvidenceGapType.only_community_signal,
            description="Only community signal exists.",
            severity=EvidenceGapSeverity.blocking,
            status=EvidenceGapStatus.open,
        )
    )
    db.add(
        ScoreExplanation(
            target_type="claim",
            target_id=community_high_confidence.id,
            confidence_score=72,
            signal_score=72,
            status="confirmed",
            components_json={},
            reasons_json=[],
            limitations_json=[],
            evidence_gaps_json=[],
        )
    )
    db.flush()

    build_graph(db)
    trace = retrieve(db, GraphRetrievalQueryType.claim_support_check, {"claimId": str(supported.id)})
    ask_run = AskRun(
        question="Did Official Lab release Model E?",
        query_type="claim_support_check",
        status="succeeded",
        direct_answer_mode="supported",
        confidence_score=90,
        signal_score=35,
        graph_trace_id=trace["traceId"],
        retrieval_trace_id=trace["traceId"],
    )
    db.add(ask_run)
    db.flush()
    db.add(
        AskRunEvidence(
            ask_run_id=ask_run.id,
            evidence_id=supported_ev.id,
            claim_id=supported.id,
            source_id=official.id,
            usage_type="supporting",
            citation_valid=True,
        )
    )
    bad_ask = AskRun(
        question="Did rumors confirm private shipping?",
        query_type="claim_support_check",
        status="succeeded",
        direct_answer_mode="supported",
        confidence_score=30,
        signal_score=90,
    )
    db.add(bad_ask)
    db.flush()
    db.commit()
    return {
        "event": event.id,
        "supported": supported.id,
        "supportedEvidence": supported_ev.id,
        "mentionOnly": mention_only.id,
        "mentionEvidence": mention_ev.id,
        "community": community_high_confidence.id,
        "secondary": secondary.id,
        "blocked": blocked.id,
        "askRun": ask_run.id,
        "badAskRun": bad_ask.id,
        "trace": trace["traceId"],
    }


def sample_for(db: Session, sample_type: EvaluationSampleType, target_type: EvaluationTargetType, target_id, **kwargs) -> EvaluationSample:
    sample = EvaluationSample(
        sample_type=sample_type, target_type=target_type, target_id=target_id, sample_metadata={"whySelected": "test_fixture"}, **kwargs
    )
    db.add(sample)
    db.flush()
    return sample


def test_sampler_returns_empty_explanation_without_fake_records(db_session):
    samples, explanation = EvaluationSampler(db_session).generate(limit=5)

    assert samples == []
    assert "No real records" in explanation


def test_sampler_creates_samples_from_real_records(db_session):
    seed_fixture(db_session)

    samples, explanation = EvaluationSampler(db_session).generate(limit=10)

    assert samples
    assert {sample.ask_run_id for sample in samples if sample.ask_run_id}
    assert all(sample.sample_metadata["whySelected"] for sample in samples)
    assert "Created" in explanation


def test_claim_support_evaluator_rejects_mentions_only_and_community_fact_confirmation(db_session):
    ids = seed_fixture(db_session)
    sample = sample_for(
        db_session, EvaluationSampleType.evidence_linking, EvaluationTargetType.claim, ids["mentionOnly"], claim_id=ids["mentionOnly"]
    )

    results = evaluate_claim_support(db_session, sample)

    assert any(result.metric_name == "claim_support_accuracy" and not result.passed for result in results)
    assert db_session.query(QAFinding).filter(QAFinding.category == QAFindingCategory.unsupported_claim).count() >= 1


def test_citation_evaluator_checks_retrieved_path_membership(db_session):
    ids = seed_fixture(db_session)
    bad_run = db_session.get(AskRun, ids["badAskRun"])
    db_session.add(
        AskRunEvidence(
            ask_run_id=bad_run.id,
            evidence_id=ids["mentionEvidence"],
            claim_id=ids["mentionOnly"],
            usage_type="supporting",
            citation_valid=True,
        )
    )
    db_session.flush()
    sample = sample_for(
        db_session, EvaluationSampleType.citation_correctness, EvaluationTargetType.ask_run, bad_run.id, ask_run_id=bad_run.id
    )

    results = evaluate_citations(db_session, sample)

    assert any(result.metric_name == "citation_correctness" and not result.passed for result in results)
    assert db_session.query(QAFinding).filter(QAFinding.category == QAFindingCategory.invalid_citation).count() == 1


def test_ask_answer_evaluator_flags_supported_answer_without_evidence_usage(db_session):
    ids = seed_fixture(db_session)
    sample = sample_for(
        db_session, EvaluationSampleType.ask_answer, EvaluationTargetType.ask_run, ids["badAskRun"], ask_run_id=ids["badAskRun"]
    )

    results = evaluate_ask_answer(db_session, sample)

    assert any(result.metric_name == "hallucination_rate" and not result.passed for result in results)
    assert db_session.query(QAFinding).filter(QAFinding.category == QAFindingCategory.ask_hallucination).count() == 1


def test_graph_retrieval_evaluator_rejects_fake_trace_ids(db_session):
    ids = seed_fixture(db_session)
    trace = retrieve(db_session, GraphRetrievalQueryType.claim_support_check, {"claimId": str(ids["supported"])})
    from app.models import GraphRetrievalTrace

    trace_row = db_session.get(GraphRetrievalTrace, trace["traceId"])
    trace_row.retrieved_node_ids = [str(uuid4())]
    db_session.flush()
    sample = sample_for(
        db_session, EvaluationSampleType.graph_retrieval, EvaluationTargetType.graph_trace, trace_row.id, graph_trace_id=trace_row.id
    )

    results = evaluate_graph_retrieval(db_session, sample)

    assert any(result.metric_name == "graph_path_validity" and not result.passed for result in results)
    assert db_session.query(QAFinding).filter(QAFinding.category == QAFindingCategory.graph_path_invalid).count() == 1


def test_scoring_and_source_policy_evaluators_flag_required_violations(db_session):
    ids = seed_fixture(db_session)
    scoring_sample = sample_for(
        db_session, EvaluationSampleType.confidence_scoring, EvaluationTargetType.claim, ids["community"], claim_id=ids["community"]
    )
    policy_sample = sample_for(
        db_session, EvaluationSampleType.source_policy, EvaluationTargetType.claim, ids["blocked"], claim_id=ids["blocked"]
    )
    independence_sample = sample_for(
        db_session, EvaluationSampleType.source_policy, EvaluationTargetType.claim, ids["secondary"], claim_id=ids["secondary"]
    )

    scoring_results = evaluate_scoring_calibration(db_session, scoring_sample)
    policy_results = evaluate_source_policy(db_session, policy_sample)
    independence_results = evaluate_source_policy(db_session, independence_sample)

    assert any(not result.passed for result in scoring_results)
    assert any(not result.passed for result in policy_results)
    assert any(not result.passed for result in independence_results)
    assert db_session.query(QAFinding).filter(QAFinding.severity.in_([QAFindingSeverity.high, QAFindingSeverity.critical])).count() >= 2


def test_qa_audit_runner_stores_findings_for_production_markers(db_session, tmp_path):
    production_file = tmp_path / "backend" / "app" / "services" / "bad.py"
    production_file.parent.mkdir(parents=True)
    production_file.write_text("# fake citation TODO\nconfidence_score = signal_score\n", encoding="utf-8")

    findings = run_qa_audit(db_session, root=tmp_path)

    categories = {finding.category for finding in findings}
    assert QAFindingCategory.invalid_citation in categories
    assert QAFindingCategory.confidence_signal_mix in categories


def test_admin_evaluation_apis(client, db_session):
    ids = seed_fixture(db_session)

    generate_response = client.post(
        "/api/admin/evaluation/samples/generate", json={"sampleTypes": ["ask_answer", "graph_retrieval"], "limit": 4}
    )
    assert generate_response.status_code == 200
    assert generate_response.json()["items"]

    sample_id = generate_response.json()["items"][0]["id"]
    review_response = client.post(
        f"/api/admin/evaluation/samples/{sample_id}/review",
        json={"metricName": "manual_review", "score": 1, "passed": True, "notes": "Reviewed fixture."},
    )
    assert review_response.status_code == 200

    run_response = client.post("/api/admin/evaluation/runs", json={"runType": "smoke", "sampleLimit": 4})
    assert run_response.status_code == 200
    assert run_response.json()["evaluationRun"]["samplesCreated"] >= 1

    assert client.get("/api/admin/evaluation/runs").status_code == 200
    assert client.get("/api/admin/evaluation/samples").status_code == 200
    assert client.get("/api/admin/evaluation/results").status_code == 200
    assert client.get("/api/admin/evaluation/metrics").status_code == 200
    assert client.get("/api/admin/evaluation/metrics/summary").status_code == 200

    finding = QAFinding(
        severity=QAFindingSeverity.low,
        category=QAFindingCategory.missing_test,
        title="Fixture finding",
        description="Fixture.",
    )
    db_session.add(finding)
    db_session.flush()
    assert client.get("/api/admin/qa/findings").status_code == 200
    patch_response = client.patch(f"/api/admin/qa/findings/{finding.id}", json={"status": "resolved", "resolutionNotes": "Fixed."})
    assert patch_response.status_code == 200
    assert patch_response.json()["finding"]["status"] == "resolved"

    assert ids["trace"]
