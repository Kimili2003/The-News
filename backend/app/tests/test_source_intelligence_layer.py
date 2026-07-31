from datetime import datetime
from uuid import UUID, uuid4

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
    Event,
    EventStatus,
    Evidence,
    EvidenceLevel,
    Source,
    SourceRegistry,
    SourceRelationship,
    SourceRelationshipType,
    SourceType,
    SupportType,
)
from app.services import source_intelligence_service as service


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
    ids = seed_source_intelligence_fixture(db)
    try:
        yield db, ids
    finally:
        db.close()
        Base.metadata.drop_all(engine)


@pytest.fixture()
def client(db_session):
    db, ids = db_session

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        test_client.fixture_ids = ids
        yield test_client
    app.dependency_overrides.clear()


def add_source(db: Session, name: str, source_type: SourceType, *, expertise: list[str] | None = None, reliability: int = 60) -> Source:
    source = Source(
        name=name,
        url=f"https://example.invalid/{name.lower().replace(' ', '-')}",
        source_type=source_type,
        reliability_score=reliability,
        domain_expertise=expertise or [],
    )
    db.add(source)
    db.flush()
    return source


def add_registry(
    db: Session,
    source: Source,
    *,
    evidence_level: EvidenceLevel,
    can_confirm: bool,
    can_signal: bool,
    max_status: ClaimStatus,
    scope: str,
    requires_corroboration: bool = False,
) -> SourceRegistry:
    registry = SourceRegistry(
        source_id=source.id,
        source_type=source.source_type,
        evidence_level=evidence_level,
        domain_expertise=source.domain_expertise,
        reliability_prior=source.reliability_score,
        can_confirm_facts=can_confirm,
        can_generate_signals=can_signal,
        requires_corroboration=requires_corroboration,
        max_claim_status_allowed=max_status,
        confirmation_scope=scope,
        ingestion_method="manual",
        tos_risk_level="low",
    )
    db.add(registry)
    db.flush()
    return registry


def seed_source_intelligence_fixture(db: Session) -> dict[str, str]:
    official = add_source(db, "Official Policy Office", SourceType.official, expertise=["AI policy"], reliability=92)
    company = add_source(db, "ModelCo", SourceType.company, expertise=["ModelCo"], reliability=88)
    academic = add_source(db, "Benchmark Lab", SourceType.academic, expertise=["benchmark", "research"], reliability=84)
    github = add_source(db, "ModelCo GitHub", SourceType.github, expertise=["repository_activity"], reliability=80)
    forum = add_source(db, "Developer Forum", SourceType.forum, expertise=["community"], reliability=35)
    social = add_source(db, "Social Feed", SourceType.social, expertise=["community"], reliability=30)
    news_root = add_source(db, "Root Wire", SourceType.news, expertise=["AI"], reliability=70)
    copied_news = add_source(db, "Copied Report", SourceType.news, expertise=["AI"], reliability=55)
    independent_news = add_source(db, "Independent Report", SourceType.news, expertise=["AI"], reliability=72)
    unknown_news = add_source(db, "Unknown Report", SourceType.news, expertise=["AI"], reliability=50)

    add_registry(
        db,
        official,
        evidence_level=EvidenceLevel.official_statement,
        can_confirm=True,
        can_signal=False,
        max_status=ClaimStatus.confirmed,
        scope="government_policy_domain",
    )
    add_registry(
        db,
        company,
        evidence_level=EvidenceLevel.official_statement,
        can_confirm=True,
        can_signal=False,
        max_status=ClaimStatus.confirmed,
        scope="own_organization_only",
    )
    add_registry(
        db,
        academic,
        evidence_level=EvidenceLevel.expert_analysis,
        can_confirm=True,
        can_signal=False,
        max_status=ClaimStatus.confirmed,
        scope="academic_claims_only",
    )
    add_registry(
        db,
        github,
        evidence_level=EvidenceLevel.primary_record,
        can_confirm=True,
        can_signal=True,
        max_status=ClaimStatus.confirmed,
        scope="repository_activity_only",
    )
    add_registry(
        db,
        forum,
        evidence_level=EvidenceLevel.community_signal,
        can_confirm=False,
        can_signal=True,
        max_status=ClaimStatus.unverified,
        scope="signal_only",
        requires_corroboration=True,
    )
    add_registry(
        db,
        social,
        evidence_level=EvidenceLevel.social_signal,
        can_confirm=False,
        can_signal=True,
        max_status=ClaimStatus.unverified,
        scope="signal_only",
        requires_corroboration=True,
    )
    for source in [news_root, copied_news, independent_news, unknown_news]:
        add_registry(
            db,
            source,
            evidence_level=EvidenceLevel.secondary_report,
            can_confirm=False,
            can_signal=True,
            max_status=ClaimStatus.supported,
            scope="reported_claims_only",
            requires_corroboration=True,
        )

    event = Event(
        title="Source intelligence fixture",
        summary="Fixture event.",
        category="ai",
        status=EventStatus.disputed,
        importance_score=50,
        confidence_score=45,
        signal_score=70,
        first_seen_at=datetime(2026, 1, 1),
        last_updated_at=datetime(2026, 1, 2),
    )
    db.add(event)
    db.flush()

    supported_claim = Claim(
        event_id=event.id,
        text="ModelCo published an official release note.",
        claim_type=ClaimType.reported_claim,
        status=ClaimStatus.supported,
        confidence_score=65,
        evidence_count=2,
        contradiction_count=0,
    )
    contradicted_claim = Claim(
        event_id=event.id,
        text="A policy exemption was granted.",
        claim_type=ClaimType.reported_claim,
        status=ClaimStatus.disputed,
        confidence_score=30,
        evidence_count=1,
        contradiction_count=1,
    )
    mention_claim = Claim(
        event_id=event.id,
        text="Developers mention rollout issues.",
        claim_type=ClaimType.community_signal,
        status=ClaimStatus.unverified,
        confidence_score=15,
        evidence_count=1,
        contradiction_count=0,
    )
    no_evidence_claim = Claim(
        event_id=event.id,
        text="No source group has evidence for this claim.",
        claim_type=ClaimType.inference,
        status=ClaimStatus.unclear,
        confidence_score=5,
        evidence_count=0,
        contradiction_count=0,
    )
    secondary_only_claim = Claim(
        event_id=event.id,
        text="Secondary reports describe an unverified benchmark gain.",
        claim_type=ClaimType.reported_claim,
        status=ClaimStatus.unverified,
        confidence_score=20,
        evidence_count=1,
        contradiction_count=0,
    )
    db.add_all([supported_claim, contradicted_claim, mention_claim, no_evidence_claim, secondary_only_claim])
    db.flush()

    support_root = Evidence(
        claim_id=supported_claim.id,
        source_id=news_root.id,
        url=news_root.url,
        evidence_text="Root report supports the release note claim.",
        support_type=SupportType.supports,
        source_reliability_score=70,
    )
    support_copy = Evidence(
        claim_id=supported_claim.id,
        source_id=copied_news.id,
        url=copied_news.url,
        evidence_text="Copied report repeats the root report.",
        support_type=SupportType.supports,
        source_reliability_score=55,
    )
    contradiction = Evidence(
        claim_id=contradicted_claim.id,
        source_id=official.id,
        url=official.url,
        evidence_text="Official source contradicts the exemption claim.",
        support_type=SupportType.contradicts,
        source_reliability_score=92,
    )
    mention = Evidence(
        claim_id=mention_claim.id,
        source_id=forum.id,
        url=forum.url,
        evidence_text="Forum users mention rollout issues.",
        support_type=SupportType.mentions,
        source_reliability_score=35,
    )
    secondary = Evidence(
        claim_id=secondary_only_claim.id,
        source_id=news_root.id,
        url=news_root.url,
        evidence_text="Secondary report describes benchmark gain.",
        support_type=SupportType.secondary_report,
        source_reliability_score=70,
    )
    db.add_all([support_root, support_copy, contradiction, mention, secondary])
    db.flush()

    db.add_all(
        [
            SourceRelationship(
                source_id=copied_news.id,
                related_source_id=news_root.id,
                root_source_id=news_root.id,
                relationship_type=SourceRelationshipType.copies,
                confidence_score=95,
            ),
            SourceRelationship(
                source_id=unknown_news.id,
                related_source_id=news_root.id,
                root_source_id=news_root.id,
                relationship_type=SourceRelationshipType.unknown,
                confidence_score=20,
            ),
        ]
    )
    db.commit()
    return {
        "event": str(event.id),
        "official": str(official.id),
        "company": str(company.id),
        "academic": str(academic.id),
        "github": str(github.id),
        "forum": str(forum.id),
        "social": str(social.id),
        "news_root": str(news_root.id),
        "copied_news": str(copied_news.id),
        "independent_news": str(independent_news.id),
        "unknown_news": str(unknown_news.id),
        "supported_claim": str(supported_claim.id),
        "contradicted_claim": str(contradicted_claim.id),
        "mention_claim": str(mention_claim.id),
        "secondary_only_claim": str(secondary_only_claim.id),
        "support_root": str(support_root.id),
        "support_copy": str(support_copy.id),
        "mention": str(mention.id),
    }


def test_source_usage_policy_rules(db_session):
    db, ids = db_session
    official = db.get(Source, UUID(ids["official"]))
    company = db.get(Source, UUID(ids["company"]))
    academic = db.get(Source, UUID(ids["academic"]))
    github = db.get(Source, UUID(ids["github"]))
    forum = db.get(Source, UUID(ids["forum"]))
    social = db.get(Source, UUID(ids["social"]))

    assert not service.can_source_confirm_claim(forum, {"domain": "community"})
    assert service.can_source_generate_signal(forum)
    assert service.can_source_generate_signal(social)
    assert service.can_source_confirm_claim(official, {"domain": "AI policy"})
    assert not service.can_source_confirm_claim(company, {"subject": "CompetitorCo"})
    assert service.can_source_confirm_claim(academic, {"domain": "paper"})
    assert not service.can_source_confirm_claim(academic, {"domain": "production_deployment"})
    assert service.can_source_confirm_claim(github, {"domain": "repository_activity"})
    assert not service.can_source_confirm_claim(github, {"domain": "market_adoption"})


def test_validate_usage_rejects_mentions_as_support(db_session):
    db, ids = db_session
    forum = db.get(Source, UUID(ids["forum"]))
    claim = db.get(Claim, UUID(ids["supported_claim"]))
    evidence = db.get(Evidence, UUID(ids["mention"]))

    result = service.validate_source_usage_for_claim(forum, claim, evidence)

    assert not result["allowed"]
    assert any("mentions" in violation for violation in result["violations"])


def test_source_independence_groups_derived_reports_as_one_root(db_session):
    db, ids = db_session
    result = service.recompute_claim_independence(db, UUID(ids["supported_claim"]))

    assert result["independentSourceCount"] == 1
    assert result["derivedSourceCount"] == 1
    assert len(result["groups"]) == 1


def test_new_relationship_recomputes_affected_independence_groups(db_session):
    from app.api.schemas import SourceRelationshipCreateRequest

    db, ids = db_session
    claim_id = UUID(ids["supported_claim"])
    service.recompute_claim_independence(db, claim_id)

    service.create_source_relationship(
        db,
        SourceRelationshipCreateRequest(
            sourceId=UUID(ids["news_root"]),
            relatedSourceId=UUID(ids["independent_news"]),
            rootSourceId=UUID(ids["independent_news"]),
            relationshipType=SourceRelationshipType.derived_from,
            confidenceScore=95,
        ),
    )

    refreshed = service.get_claim_independence(db, claim_id)
    assert refreshed["independentSourceCount"] == 0
    assert refreshed["derivedSourceCount"] == 2


def test_independent_and_unknown_relationships_do_not_overcount(db_session):
    db, ids = db_session
    claim = db.get(Claim, UUID(ids["supported_claim"]))
    independent_news = db.get(Source, UUID(ids["independent_news"]))
    unknown_news = db.get(Source, UUID(ids["unknown_news"]))
    db.add_all(
        [
            Evidence(
                claim_id=claim.id,
                source_id=independent_news.id,
                url=independent_news.url,
                evidence_text="Independent report adds separate evidence.",
                support_type=SupportType.supports,
                source_reliability_score=72,
            ),
            Evidence(
                claim_id=claim.id,
                source_id=unknown_news.id,
                url=unknown_news.url,
                evidence_text="Unknown relationship report should not count as high-confidence independent support.",
                support_type=SupportType.supports,
                source_reliability_score=50,
            ),
        ]
    )
    db.commit()

    result = service.recompute_claim_independence(db, claim.id)

    assert result["independentSourceCount"] == 2
    assert result["derivedSourceCount"] >= 2
    assert any("Unknown relationship" in (group["notes"] or "") for group in result["groups"])


def test_evidence_gap_creation_and_resolution(db_session):
    db, ids = db_session
    service.create_required_gaps_for_claim(db, UUID(ids["mention_claim"]))
    community_gaps = service.list_evidence_gaps(db, UUID(ids["mention_claim"]))["items"]
    assert any(gap["gapType"] == "missing_official_confirmation" for gap in community_gaps)

    service.create_required_gaps_for_claim(db, UUID(ids["secondary_only_claim"]))
    secondary_gaps = service.list_evidence_gaps(db, UUID(ids["secondary_only_claim"]))["items"]
    primary_gap = next(gap for gap in secondary_gaps if gap["gapType"] == "missing_primary_source")

    resolved = client_patch_gap(db, primary_gap["id"])

    assert resolved["gap"]["status"] == "resolved"
    assert resolved["gap"]["resolvedAt"] is not None


def client_patch_gap(db: Session, gap_id: UUID) -> dict:
    from app.api.schemas import EvidenceGapPatchRequest

    return service.update_evidence_gap(
        db,
        gap_id,
        EvidenceGapPatchRequest(status="resolved", resolutionNotes="Resolved by primary evidence."),
    )


def test_reliability_ledger_is_domain_specific_and_preserves_history(db_session):
    db, ids = db_session
    source_id = UUID(ids["official"])
    from app.api.schemas import SourceReliabilityLedgerCreateRequest

    service.create_reliability_ledger_entry(
        db,
        source_id,
        SourceReliabilityLedgerCreateRequest(domain="AI policy", historicalAccuracy=90, sampleSize=10),
    )
    service.create_reliability_ledger_entry(
        db,
        source_id,
        SourceReliabilityLedgerCreateRequest(domain="AI policy", historicalAccuracy=80, sampleSize=5),
    )
    service.create_reliability_ledger_entry(
        db,
        source_id,
        SourceReliabilityLedgerCreateRequest(domain="hardware", historicalAccuracy=50, sampleSize=2),
    )

    entries = service.list_reliability_ledger(db, source_id)["items"]
    summary = service.reliability_summary(db, source_id)

    assert len(entries) == 3
    assert summary["domains"]["AI policy"]["entryCount"] == 2
    assert summary["domains"]["hardware"]["historicalAccuracy"] == 50


def test_conflict_matrix_classifications_and_source_groups(db_session):
    db, ids = db_session
    result = service.source_conflict_matrix(db, UUID(ids["event"]))
    classifications = {(cell["claimId"], cell["classification"]) for cell in result["matrix"]}

    assert (UUID(ids["supported_claim"]), "supports") in classifications
    assert (UUID(ids["contradicted_claim"]), "contradicts") in classifications
    assert (UUID(ids["mention_claim"]), "mentions") in classifications
    assert any(cell["classification"] == "no_evidence" for cell in result["matrix"])
    assert any(not group["independent"] and len(group["sourceIds"]) == 2 for group in result["sourceGroups"])


def test_source_intelligence_api_endpoints(client):
    source_id = client.fixture_ids["official"]
    claim_id = client.fixture_ids["supported_claim"]
    event_id = client.fixture_ids["event"]

    assert client.get("/api/source-registry").status_code == 200
    registry = client.get(f"/api/sources/{source_id}/registry")
    assert registry.status_code == 200
    registry_id = registry.json()["registry"]["id"]
    assert client.get(f"/api/source-registry/{registry_id}").status_code == 200
    assert client.patch(f"/api/source-registry/{registry_id}", json={"notes": "Updated in API test."}).status_code == 200

    assert client.get("/api/source-usage-policies").status_code == 200
    assert client.get("/api/source-usage-policies/forum").json()["policy"]["canConfirmFacts"] is False
    evaluated = client.post(
        "/api/source-usage-policies/evaluate",
        json={"sourceId": source_id, "claimId": claim_id, "claimContext": {"domain": "AI policy"}},
    )
    assert evaluated.status_code == 200
    assert "canConfirmClaim" in evaluated.json()

    assert client.get(f"/api/sources/{source_id}/relationships").status_code == 200
    relationship = client.post(
        "/api/source-relationships",
        json={
            "sourceId": client.fixture_ids["independent_news"],
            "relatedSourceId": source_id,
            "relationshipType": "independent",
            "confidenceScore": 80,
        },
    )
    assert relationship.status_code == 201

    assert client.post(f"/api/claims/{claim_id}/recompute-independence").status_code == 200
    assert client.get(f"/api/claims/{claim_id}/independence").status_code == 200

    gap = client.post(
        f"/api/claims/{claim_id}/evidence-gaps",
        json={"gapType": "missing_primary_source", "description": "Needs primary evidence.", "severity": "high"},
    )
    assert gap.status_code == 201
    assert client.get(f"/api/claims/{claim_id}/evidence-gaps").status_code == 200
    assert client.patch(f"/api/evidence-gaps/{gap.json()['gap']['id']}", json={"status": "waived"}).status_code == 200

    ledger = client.post(
        f"/api/sources/{source_id}/reliability-ledger",
        json={"domain": "AI policy", "historicalAccuracy": 91, "sampleSize": 5},
    )
    assert ledger.status_code == 201
    assert client.get(f"/api/sources/{source_id}/reliability-ledger").status_code == 200
    assert client.get(f"/api/sources/{source_id}/reliability-summary").status_code == 200

    matrix = client.get(f"/api/events/{event_id}/source-conflict-matrix")
    assert matrix.status_code == 200
    assert {"claims", "sourceGroups", "matrix"}.issubset(matrix.json())


def test_source_intelligence_api_validation_and_404(client):
    missing = uuid4()
    assert client.get(f"/api/sources/{missing}/registry").status_code == 404
    assert client.get("/api/source-usage-policies/blog").status_code == 422
    created_source = client.post(
        "/api/sources",
        json={"name": "Unregistered Forum", "url": "https://example.invalid/unregistered-forum", "sourceType": "forum"},
    )
    assert created_source.status_code == 201
    invalid = client.post(
        f"/api/sources/{created_source.json()['source']['id']}/registry",
        json={
            "evidenceLevel": "community_signal",
            "canConfirmFacts": True,
            "canGenerateSignals": True,
            "requiresCorroboration": True,
            "maxClaimStatusAllowed": "confirmed",
            "confirmationScope": "signal_only",
        },
    )
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "INVALID_SOURCE_POLICY"
