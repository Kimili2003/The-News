from datetime import datetime
from uuid import uuid4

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
    Claim,
    ClaimStatus,
    ClaimType,
    DataOrigin,
    Event,
    EventItem,
    EventStatus,
    ExtractionReviewItem,
    ExtractionReviewStatus,
    ExtractionReviewType,
    ExtractionRun,
    Evidence,
    EvidenceGap,
    EvidenceGapType,
    IngestionMethod,
    PipelineRunStatus,
    RawItem,
    RawItemReviewStatus,
    Source,
    SourceRegistry,
    SourceType,
    SupportType,
    TosRiskLevel,
)
from app.services.extraction import extraction_runner
from app.services.extraction.extraction_schemas import (
    ClaimExtractionResult,
    ContradictionDetectionResult,
    EntityExtractionResult,
    EvidenceClassificationResult,
    EvidenceSpanExtractionResult,
)
from app.services.extraction.extraction_validator import ExtractionValidationError, validate_evidence_classification, validate_evidence_span_result
from app.services.extraction.llm_provider import set_default_provider


class MockProvider:
    provider_name = "mock"
    model_name = "test-model"

    def __init__(
        self,
        *,
        entity_result=None,
        claim_result=None,
        span_result=None,
        classification_result=None,
        contradiction_result=None,
    ):
        self.calls = []
        self.entity_result = entity_result or {
            "entities": [
                {
                    "name": "Official AI Lab",
                    "entityType": "company",
                    "aliases": ["OAIL"],
                    "evidenceSpan": "Official AI Lab released Model Z",
                    "confidence": 0.91,
                }
            ]
        }
        self.claim_result = claim_result or {
            "claims": [
                {
                    "text": "Official AI Lab released Model Z.",
                    "claimType": "verified_fact",
                    "status": "confirmed",
                    "evidenceSpan": "Official AI Lab released Model Z",
                    "entities": ["Official AI Lab"],
                    "assumptions": [],
                    "sourceGrounded": True,
                    "confidence": 0.9,
                    "domain": "ai",
                    "subject": "Official AI Lab",
                    "entityNames": ["Official AI Lab"],
                }
            ]
        }
        self.span_result = span_result or {
            "spans": [{"claimText": "Official AI Lab released Model Z.", "evidenceSpan": "Official AI Lab released Model Z"}]
        }
        self.classification_result = classification_result or {
            "items": [
                {
                    "claimText": "Official AI Lab released Model Z.",
                    "evidenceSpan": "Official AI Lab released Model Z",
                    "supportType": "primary_evidence",
                    "directness": "direct",
                    "explanation": "Official release statement.",
                    "confidence": 0.94,
                }
            ]
        }
        self.contradiction_result = contradiction_result or {"contradictions": []}

    def extract_entities(self, raw_item, source_context):
        self.calls.append(("extract_entities", source_context))
        return self.entity_result

    def extract_claims(self, raw_item, source_context, extracted_entities):
        self.calls.append(("extract_claims", source_context, extracted_entities))
        return self.claim_result

    def extract_evidence_spans(self, raw_item, claims):
        self.calls.append(("extract_evidence_spans", claims))
        return self.span_result

    def classify_evidence_support(self, claim, evidence_span, source_context):
        self.calls.append(("classify_evidence_support", claim, evidence_span, source_context))
        result = self.classification_result
        if result.get("items"):
            result = {
                "items": [
                    item | {"claimText": claim.text, "evidenceSpan": evidence_span}
                    for item in result["items"]
                ]
            }
        return result

    def detect_contradictions(self, claims, evidence_items, event_context=None):
        self.calls.append(("detect_contradictions", claims, evidence_items, event_context))
        return self.contradiction_result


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
    get_settings.cache_clear()
    set_default_provider(MockProvider())


def add_source(
    db: Session,
    *,
    source_type: SourceType,
    name: str = "Official AI Lab",
    can_confirm: bool = True,
    evidence_level: str = "official_statement",
    scope: str = "own_organization_only",
) -> Source:
    source = Source(name=name, url="https://example.invalid/source", source_type=source_type, reliability_score=90, domain_expertise=["ai"])
    db.add(source)
    db.flush()
    db.add(
        SourceRegistry(
            source_id=source.id,
            source_type=source.source_type,
            evidence_level=evidence_level,
            domain_expertise=["ai"],
            reliability_prior=90,
            can_confirm_facts=can_confirm,
            can_generate_signals=source_type in {SourceType.forum, SourceType.social, SourceType.github},
            requires_corroboration=source_type in {SourceType.news, SourceType.forum, SourceType.social},
            max_claim_status_allowed=ClaimStatus.confirmed if can_confirm else ClaimStatus.unverified,
            confirmation_scope=scope,
            ingestion_method=IngestionMethod.rss,
            tos_risk_level=TosRiskLevel.low,
        )
    )
    db.flush()
    return source


def add_raw_item(db: Session, source: Source, *, attached: bool = True, text: str | None = None, data_origin: DataOrigin = DataOrigin.manual) -> RawItem:
    raw_item = RawItem(
        source_id=source.id,
        url="https://example.invalid/item",
        title="Official AI Lab released Model Z",
        snippet="Official AI Lab released Model Z with a public model card.",
        raw_text=text or "Official AI Lab released Model Z with benchmark details.",
        raw_hash=str(uuid4()),
        source_type=source.source_type,
        review_status=RawItemReviewStatus.reviewed,
        data_origin=data_origin,
    )
    db.add(raw_item)
    db.flush()
    if attached:
        event = Event(
            title="Model Z release",
            summary="Candidate release event.",
            status=EventStatus.reported,
            importance_score=0,
            confidence_score=0,
            signal_score=0,
            first_seen_at=datetime(2026, 6, 4),
            last_updated_at=datetime(2026, 6, 4),
            data_origin=data_origin,
        )
        db.add(event)
        db.flush()
        db.add(EventItem(event_id=event.id, raw_item_id=raw_item.id, relevance_score=80))
    db.commit()
    return raw_item


def test_run_extraction_with_mocked_provider_creates_pending_review_items(client, db_session):
    raw_item = add_raw_item(db_session, add_source(db_session, source_type=SourceType.official))
    set_default_provider(MockProvider())

    response = client.post(f"/api/admin/raw-items/{raw_item.id}/run-extraction")

    assert response.status_code == 200
    body = response.json()["extractionRun"]
    assert body["status"] == "succeeded"
    assert body["entitiesExtracted"] == 1
    assert body["claimsExtracted"] == 1
    assert body["evidenceItemsExtracted"] == 1
    assert {item["reviewType"] for item in body["reviewItems"]} >= {"entity", "claim", "evidence_link", "evidence_gap"}
    assert all(item["status"] == "pending" for item in body["reviewItems"])
    assert all("extractionRunId" in item and "proposedPayload" in item for item in body["reviewItems"])


def test_seed_raw_item_cannot_run_real_extraction(client, db_session, monkeypatch):
    monkeypatch.setenv("APP_ENV", "staging")
    monkeypatch.setenv("REAL_EXTRACTION_ENABLED", "true")
    get_settings.cache_clear()
    raw_item = add_raw_item(db_session, add_source(db_session, source_type=SourceType.official), data_origin=DataOrigin.seed)
    set_default_provider(MockProvider())

    response = client.post(f"/api/admin/raw-items/{raw_item.id}/run-extraction")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "NON_REAL_RAW_ITEM_EXTRACTION_BLOCKED"


def test_seed_review_item_cannot_be_approved_into_real_records(client, db_session, monkeypatch):
    monkeypatch.setenv("APP_ENV", "staging")
    get_settings.cache_clear()
    raw_item = add_raw_item(db_session, add_source(db_session, source_type=SourceType.official), data_origin=DataOrigin.seed)
    run = ExtractionRun(
        raw_item_id=raw_item.id,
        status=PipelineRunStatus.succeeded,
        provider_name="fixture",
        input_count=1,
    )
    db_session.add(run)
    db_session.flush()
    review = ExtractionReviewItem(
        run_id=run.id,
        raw_item_id=raw_item.id,
        review_type=ExtractionReviewType.claim,
        status=ExtractionReviewStatus.pending,
        payload={
            "text": "Seed fixture claim.",
            "claimType": ClaimType.reported_claim.value,
            "status": ClaimStatus.unverified.value,
            "eventId": str(raw_item.event_items[0].event_id),
        },
    )
    db_session.add(review)
    db_session.commit()

    response = client.post(f"/api/admin/extraction-review-items/{review.id}/approve")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "NON_REAL_EXTRACTION_APPROVAL_BLOCKED"
    assert db_session.query(Claim).count() == 0


def test_provider_receives_explicit_source_context(db_session):
    raw_item = add_raw_item(db_session, add_source(db_session, source_type=SourceType.official, scope="own_organization_only"))
    provider = MockProvider()

    run = extraction_runner.run_extraction_for_raw_item(db_session, raw_item.id, provider)

    entity_call = next(call for call in provider.calls if call[0] == "extract_entities")
    claim_call = next(call for call in provider.calls if call[0] == "extract_claims")
    support_call = next(call for call in provider.calls if call[0] == "classify_evidence_support")
    contradiction_call = next(call for call in provider.calls if call[0] == "detect_contradictions")
    assert entity_call[1].rawItemId == str(raw_item.id)
    assert entity_call[1].sourceType == "official"
    assert entity_call[1].canConfirmFacts is True
    assert claim_call[1].confirmationScope == "own_organization_only"
    assert support_call[3].sourceId == str(raw_item.source_id)
    assert contradiction_call[2][0]["supportType"] == "primary_evidence"
    assert run.extraction_metadata["sourceContext"]["sourceType"] == "official"


def test_invalid_llm_schema_is_rejected_and_logged(db_session):
    raw_item = add_raw_item(db_session, add_source(db_session, source_type=SourceType.official))
    provider = MockProvider(entity_result={"entities": [{"name": "Official AI Lab", "entityType": "company"}]})

    run = extraction_runner.run_extraction_for_raw_item(db_session, raw_item.id, provider)

    assert run.status == PipelineRunStatus.failed
    assert run.error_count == 1
    assert "schema validation" in run.error_message
    assert not db_session.query(ExtractionReviewItem).filter(ExtractionReviewItem.run_id == run.id).all()


def test_entity_claim_and_evidence_approval_persist_only_after_review(client, db_session):
    raw_item = add_raw_item(db_session, add_source(db_session, source_type=SourceType.official))
    set_default_provider(MockProvider())
    run_id = client.post(f"/api/admin/raw-items/{raw_item.id}/run-extraction").json()["extractionRun"]["id"]

    reviews = client.get(f"/api/admin/extraction-runs/{run_id}/results").json()["items"]
    entity_review = next(item for item in reviews if item["reviewType"] == "entity")
    claim_review = next(item for item in reviews if item["reviewType"] == "claim")
    evidence_review = next(item for item in reviews if item["reviewType"] == "evidence_link")

    assert db_session.query(Claim).count() == 0
    assert client.post(f"/api/admin/extraction-review-items/{entity_review['id']}/approve").status_code == 200
    assert client.post(f"/api/admin/extraction-review-items/{claim_review['id']}/approve").status_code == 200
    assert client.post(f"/api/admin/extraction-review-items/{evidence_review['id']}/approve").status_code == 200

    claim = db_session.query(Claim).one()
    evidence = db_session.query(Evidence).one()
    assert claim.claim_type == ClaimType.verified_fact
    assert claim.status == ClaimStatus.confirmed
    assert evidence.raw_item_id == raw_item.id
    assert evidence.support_type == SupportType.primary_evidence
    assert evidence.evidence_text != raw_item.raw_text


def test_community_source_cannot_create_verified_fact_or_support_evidence(client, db_session):
    source = add_source(
        db_session,
        source_type=SourceType.forum,
        name="Developer Forum",
        can_confirm=False,
        evidence_level="community_signal",
        scope="signal_only",
    )
    raw_item = add_raw_item(db_session, source, text="Forum users say Official AI Lab released Model Z.")
    provider = MockProvider(
        claim_result={
            "claims": [
                {
                    "text": "Forum users say Official AI Lab released Model Z.",
                    "claimType": "verified_fact",
                    "status": "confirmed",
                    "evidenceSpan": "Forum users say Official AI Lab released Model Z",
                    "entities": ["Official AI Lab"],
                    "assumptions": [],
                    "sourceGrounded": True,
                    "confidence": 0.72,
                    "domain": "ai",
                    "subject": "Official AI Lab",
                }
            ]
        },
        span_result={
            "spans": [
                {
                    "claimText": "Forum users say Official AI Lab released Model Z.",
                    "evidenceSpan": "Forum users say Official AI Lab released Model Z",
                }
            ]
        },
        classification_result={
            "items": [
                {
                    "claimText": "Forum users say Official AI Lab released Model Z.",
                    "evidenceSpan": "Forum users say Official AI Lab released Model Z",
                    "supportType": "supports",
                    "directness": "direct",
                    "explanation": "Forum discussion says it happened.",
                    "confidence": 0.7,
                }
            ],
        },
    )

    run = extraction_runner.run_extraction_for_raw_item(db_session, raw_item.id, provider)
    claim_review = db_session.query(ExtractionReviewItem).filter_by(run_id=run.id, review_type=ExtractionReviewType.claim).one()
    evidence_links = db_session.query(ExtractionReviewItem).filter_by(run_id=run.id, review_type=ExtractionReviewType.evidence_link).all()
    gaps = db_session.query(ExtractionReviewItem).filter_by(run_id=run.id, review_type=ExtractionReviewType.evidence_gap).all()

    assert claim_review.payload["claimType"] == "community_signal"
    assert claim_review.payload["status"] == "unverified"
    assert evidence_links == []
    assert {gap.payload["gapType"] for gap in gaps} >= {"only_community_signal", "missing_official_confirmation"}


def test_news_source_creates_reported_claim_and_secondary_report_gap(db_session):
    source = add_source(db_session, source_type=SourceType.news, can_confirm=False, evidence_level="secondary_report")
    raw_item = add_raw_item(db_session, source, text="News outlet reports Official AI Lab released Model Z.")
    provider = MockProvider(
        claim_result={
            "claims": [
                {
                    "text": "News outlet reports Official AI Lab released Model Z.",
                    "claimType": "verified_fact",
                    "status": "confirmed",
                    "evidenceSpan": "News outlet reports Official AI Lab released Model Z",
                    "entities": ["Official AI Lab"],
                    "assumptions": [],
                    "sourceGrounded": True,
                    "confidence": 0.8,
                    "domain": "ai",
                    "subject": "Official AI Lab",
                }
            ]
        },
        span_result={"spans": [{"claimText": "News outlet reports Official AI Lab released Model Z.", "evidenceSpan": "News outlet reports Official AI Lab released Model Z"}]},
        classification_result={
            "items": [
                {
                    "claimText": "News outlet reports Official AI Lab released Model Z.",
                    "evidenceSpan": "News outlet reports Official AI Lab released Model Z",
                    "supportType": "secondary_report",
                    "directness": "indirect",
                    "explanation": "A news report is secondary evidence.",
                    "confidence": 0.76,
                }
            ]
        },
    )

    run = extraction_runner.run_extraction_for_raw_item(db_session, raw_item.id, provider)
    claim_review = db_session.query(ExtractionReviewItem).filter_by(run_id=run.id, review_type=ExtractionReviewType.claim).one()
    gaps = db_session.query(ExtractionReviewItem).filter_by(run_id=run.id, review_type=ExtractionReviewType.evidence_gap).all()

    assert claim_review.payload["claimType"] == "reported_claim"
    assert claim_review.payload["status"] == "unverified"
    assert {gap.payload["gapType"] for gap in gaps} >= {"only_secondary_reports", "missing_primary_source"}


def test_opinion_prediction_and_unsupported_claim_constraints(db_session):
    raw_item = add_raw_item(db_session, add_source(db_session, source_type=SourceType.official))
    provider = MockProvider(
        claim_result={
            "claims": [
                {
                    "text": "Official AI Lab released Model Z.",
                    "claimType": "opinion",
                    "status": "confirmed",
                    "evidenceSpan": "Official AI Lab released Model Z",
                    "entities": ["Official AI Lab"],
                    "assumptions": [],
                    "sourceGrounded": True,
                    "confidence": 0.65,
                },
                {
                    "text": "Model Z will become widely adopted.",
                    "claimType": "prediction",
                    "status": "confirmed",
                    "evidenceSpan": "Official AI Lab released Model Z",
                    "entities": ["Official AI Lab"],
                    "assumptions": [],
                    "sourceGrounded": True,
                    "confidence": 0.52,
                },
            ]
        },
        span_result={
            "spans": [
                {"claimText": "Official AI Lab released Model Z.", "evidenceSpan": "Official AI Lab released Model Z"},
                {"claimText": "Model Z will become widely adopted.", "evidenceSpan": "Official AI Lab released Model Z"},
            ]
        },
    )

    run = extraction_runner.run_extraction_for_raw_item(db_session, raw_item.id, provider)
    claims = db_session.query(ExtractionReviewItem).filter_by(run_id=run.id, review_type=ExtractionReviewType.claim).all()

    assert {item.payload["claimType"] for item in claims} == {"opinion", "prediction"}
    assert all(item.payload["status"] != "confirmed" for item in claims)

    unsupported = MockProvider(
        claim_result={
            "claims": [
                {
                    "text": "Unsupported statement.",
                    "claimType": "reported_claim",
                    "status": "unverified",
                    "entities": [],
                    "assumptions": [],
                    "sourceGrounded": False,
                    "confidence": 0.2,
                }
            ]
        }
    )
    rejected = extraction_runner.run_extraction_for_raw_item(db_session, raw_item.id, unsupported)
    assert rejected.status == PipelineRunStatus.failed
    assert "evidence span" in rejected.error_message


def test_inference_without_evidence_span_gets_review_and_evidence_gap(db_session):
    raw_item = add_raw_item(db_session, add_source(db_session, source_type=SourceType.official))
    provider = MockProvider(
        claim_result={
            "claims": [
                {
                    "text": "Model Z may target benchmark-sensitive deployments.",
                    "claimType": "inference",
                    "status": "unverified",
                    "entities": ["Official AI Lab"],
                    "assumptions": ["Release language mentions benchmark details."],
                    "sourceGrounded": True,
                    "confidence": 0.45,
                    "domain": "technical_benchmark",
                }
            ]
        },
        span_result={"spans": []},
    )

    run = extraction_runner.run_extraction_for_raw_item(db_session, raw_item.id, provider)
    claim_review = db_session.query(ExtractionReviewItem).filter_by(run_id=run.id, review_type=ExtractionReviewType.claim).one()
    gaps = db_session.query(ExtractionReviewItem).filter_by(run_id=run.id, review_type=ExtractionReviewType.evidence_gap).all()

    assert claim_review.payload["claimType"] == "inference"
    assert claim_review.payload["assumptions"]
    assert {gap.payload["gapType"] for gap in gaps} >= {"insufficient_direct_evidence", "missing_technical_benchmark"}


def test_mentions_and_context_are_reviewable_but_not_supports(db_session):
    raw_item = add_raw_item(db_session, add_source(db_session, source_type=SourceType.official))
    provider = MockProvider(
        classification_result={
            "items": [
                {
                    "claimText": "Official AI Lab released Model Z.",
                    "evidenceSpan": "Official AI Lab released Model Z",
                    "supportType": "mentions",
                    "directness": "none",
                    "explanation": "The text mentions the claim subject only.",
                    "confidence": 0.7,
                }
            ]
        }
    )

    run = extraction_runner.run_extraction_for_raw_item(db_session, raw_item.id, provider)
    evidence_link = db_session.query(ExtractionReviewItem).filter_by(run_id=run.id, review_type=ExtractionReviewType.evidence_link).one()

    assert evidence_link.payload["supportType"] == "mentions"
    assert "must not be treated as support" in evidence_link.payload["reviewNote"]


def test_invented_evidence_span_is_rejected(db_session):
    raw_item = add_raw_item(db_session, add_source(db_session, source_type=SourceType.news, can_confirm=False, evidence_level="secondary_report"))

    with pytest.raises(ExtractionValidationError) as exc:
        validate_evidence_span_result(
            raw_item,
            EvidenceSpanExtractionResult(spans=[{"claimText": "A claim", "evidenceSpan": "invented text not present"}]),
        )

    assert exc.value.code == "EVIDENCE_SPAN_NOT_FOUND"


def test_secondary_report_is_not_primary_evidence(db_session):
    raw_item = add_raw_item(db_session, add_source(db_session, source_type=SourceType.news, can_confirm=False, evidence_level="secondary_report"))

    with pytest.raises(ExtractionValidationError) as exc:
        validate_evidence_classification(
            raw_item,
            EvidenceClassificationResult(
                items=[
                    {
                        "claimText": "A claim",
                        "evidenceSpan": "Official AI Lab released Model Z",
                        "supportType": SupportType.primary_evidence,
                        "directness": "direct",
                        "explanation": "Claims primary support.",
                        "confidence": 0.8,
                    }
                ],
            ),
        )

    assert exc.value.code == "SECONDARY_SOURCE_NOT_PRIMARY_EVIDENCE"


def test_github_activity_and_academic_scope_constraints(db_session):
    github = add_source(
        db_session,
        source_type=SourceType.github,
        name="GitHub Releases",
        can_confirm=True,
        evidence_level="primary_record",
        scope="repository_activity_only",
    )
    github_raw = add_raw_item(db_session, github, text="GitHub release v1.2 was published.")
    adoption_provider = MockProvider(
        claim_result={
            "claims": [
                {
                    "text": "Model Z has market adoption.",
                    "claimType": "verified_fact",
                    "status": "confirmed",
                    "evidenceSpan": "GitHub release v1.2 was published",
                    "entities": ["Official AI Lab"],
                    "assumptions": [],
                    "sourceGrounded": True,
                    "confidence": 0.78,
                    "domain": "market",
                    "subject": "Official AI Lab",
                }
            ]
        },
        span_result={"spans": [{"claimText": "Model Z has market adoption.", "evidenceSpan": "GitHub release v1.2 was published"}]},
        classification_result={
            "items": [
                {
                    "claimText": "Model Z has market adoption.",
                    "evidenceSpan": "GitHub release v1.2 was published",
                    "supportType": "primary_evidence",
                    "directness": "weak",
                    "explanation": "A release does not prove market adoption.",
                    "confidence": 0.61,
                }
            ]
        },
    )

    run = extraction_runner.run_extraction_for_raw_item(db_session, github_raw.id, adoption_provider)
    claim_review = db_session.query(ExtractionReviewItem).filter_by(run_id=run.id, review_type=ExtractionReviewType.claim).one()
    assert claim_review.payload["claimType"] == "reported_claim"
    assert claim_review.payload["status"] == "unverified"


def test_contradiction_candidate_is_visible_and_not_automatically_false(client, db_session):
    raw_item = add_raw_item(db_session, add_source(db_session, source_type=SourceType.official))
    provider = MockProvider(
        contradiction_result={
            "contradictions": [
                {
                    "claimA": "Official AI Lab released Model Z.",
                    "claimB": "Official AI Lab delayed Model Z.",
                    "evidenceA": "Official AI Lab released Model Z",
                    "evidenceB": "Official AI Lab released Model Z",
                    "contradictionType": "direct",
                    "explanation": "Direct contradiction candidate.",
                    "confidence": 0.83,
                }
            ]
        }
    )
    set_default_provider(provider)
    run_id = client.post(f"/api/admin/raw-items/{raw_item.id}/run-extraction").json()["extractionRun"]["id"]
    reviews = client.get(f"/api/admin/extraction-runs/{run_id}/results").json()["items"]
    claim_review = next(item for item in reviews if item["reviewType"] == "claim")
    contradiction_review = next(item for item in reviews if item["reviewType"] == "contradiction")

    client.post(f"/api/admin/extraction-review-items/{claim_review['id']}/approve")
    response = client.post(f"/api/admin/extraction-review-items/{contradiction_review['id']}/approve")

    assert response.status_code == 200
    claim = db_session.query(Claim).one()
    assert claim.status != ClaimStatus.false
    assert db_session.query(EvidenceGap).filter(EvidenceGap.gap_type == EvidenceGapType.missing_contradiction_check).count() == 1


def test_review_reject_revision_404_and_status_endpoints(client, db_session):
    raw_item = add_raw_item(db_session, add_source(db_session, source_type=SourceType.official))
    set_default_provider(MockProvider())
    run_id = client.post(f"/api/admin/raw-items/{raw_item.id}/run-extraction").json()["extractionRun"]["id"]
    reviews = client.get("/api/admin/extraction-review-items?reviewType=claim").json()["items"]

    revision = client.post(f"/api/admin/extraction-review-items/{reviews[0]['id']}/request-revision", json={"reviewerNotes": "Tighten span."})
    rejected = client.post(f"/api/admin/extraction-review-items/{reviews[0]['id']}/reject", json={"reviewerNotes": "Not atomic."})
    missing = client.get(f"/api/admin/extraction-review-items/{uuid4()}")
    status = client.get(f"/api/admin/raw-items/{raw_item.id}/extraction-status").json()
    claims = client.get(f"/api/admin/raw-items/{raw_item.id}/extracted-claims").json()

    assert revision.json()["reviewItem"]["status"] == "needs_revision"
    assert rejected.json()["reviewItem"]["status"] == "rejected"
    assert missing.status_code == 404
    assert status["latestRunId"] == run_id
    assert len(claims["items"]) == 1


def test_reject_review_item_does_not_persist_production_relation(client, db_session):
    raw_item = add_raw_item(db_session, add_source(db_session, source_type=SourceType.official))
    set_default_provider(MockProvider())
    run_id = client.post(f"/api/admin/raw-items/{raw_item.id}/run-extraction").json()["extractionRun"]["id"]
    reviews = client.get(f"/api/admin/extraction-runs/{run_id}/results").json()["items"]
    entity_review = next(item for item in reviews if item["reviewType"] == "entity")
    claim_review = next(item for item in reviews if item["reviewType"] == "claim")
    evidence_review = next(item for item in reviews if item["reviewType"] == "evidence_link")

    assert client.post(f"/api/admin/extraction-review-items/{entity_review['id']}/reject").status_code == 200
    assert client.post(f"/api/admin/extraction-review-items/{claim_review['id']}/reject").status_code == 200
    assert client.post(f"/api/admin/extraction-review-items/{evidence_review['id']}/reject").status_code == 200

    assert db_session.query(Claim).count() == 0
    assert db_session.query(Evidence).count() == 0
