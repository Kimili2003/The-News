"""Insert development-only evidence intelligence seed data.

This script creates hand-authored development fixtures. It does not represent
real ingestion, extraction, evidence linking, scoring, or pipeline output.
"""

from pathlib import Path
from sys import path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
path.insert(0, str(BACKEND))

from app.core.time import utc_now
from app.db.session import SessionLocal
from app.models import (
    Claim,
    ClaimEntity,
    ClaimStatus,
    ClaimType,
    CommunityPlatform,
    CommunitySignal,
    DataOrigin,
    Entity,
    Event,
    EventEntity,
    EventItem,
    EventStatus,
    Evidence,
    EvidenceGap,
    EvidenceGapSeverity,
    EvidenceGapType,
    EvidenceIndependenceGroup,
    EvidenceLevel,
    IngestionMethod,
    PipelineRunStatus,
    PipelineStepStatus,
    RawItem,
    RawItemReviewStatus,
    ScoreExplanation,
    ScoringRun,
    ScoringRunStep,
    Sentiment,
    Source,
    SourceRegistry,
    SourceRelationship,
    SourceRelationshipType,
    SourceReliabilityLedger,
    SourceType,
    SupportType,
    TimelineItem,
    TosRiskLevel,
)
from app.services.data_origin_guard import ensure_seed_data_allowed

DEV_EVENT_TITLE = "[DEV SEED] AI policy update evidence-linking example"
SEED_ORIGIN_MODELS = (
    RawItem,
    Event,
    Claim,
    Evidence,
    Entity,
    CommunitySignal,
    TimelineItem,
)


def _stamp_seed_object(obj) -> None:
    if isinstance(obj, SEED_ORIGIN_MODELS):
        obj.data_origin = DataOrigin.seed
    if isinstance(obj, RawItem):
        metadata = obj.ingestion_metadata or {}
        metadata.update(
            {"dataOrigin": DataOrigin.seed.value, "seed": True, "fixture": True}
        )
        obj.ingestion_metadata = metadata


def _mark_dev_seed_origins(db) -> None:
    for obj in list(db.identity_map.values()) + list(db.new):
        _stamp_seed_object(obj)

    dev_events = db.query(Event).filter(Event.title.like("[DEV SEED]%")).all()
    dev_event_ids = [event.id for event in dev_events]
    dev_raw_items = db.query(RawItem).filter(RawItem.title.like("[DEV SEED]%")).all()
    dev_raw_item_ids = [item.id for item in dev_raw_items]

    for row in dev_events + dev_raw_items:
        _stamp_seed_object(row)

    for entity in db.query(Entity).filter(Entity.name.like("[DEV SEED]%")).all():
        _stamp_seed_object(entity)
    if dev_event_ids:
        for claim in db.query(Claim).filter(Claim.event_id.in_(dev_event_ids)).all():
            _stamp_seed_object(claim)
        for signal in (
            db.query(CommunitySignal)
            .filter(CommunitySignal.event_id.in_(dev_event_ids))
            .all()
        ):
            _stamp_seed_object(signal)
        for item in (
            db.query(TimelineItem)
            .filter(TimelineItem.event_id.in_(dev_event_ids))
            .all()
        ):
            _stamp_seed_object(item)
    if dev_event_ids or dev_raw_item_ids:
        evidence_query = db.query(Evidence).join(Claim, Evidence.claim_id == Claim.id)
        if dev_event_ids and dev_raw_item_ids:
            evidence_query = evidence_query.filter(
                (Claim.event_id.in_(dev_event_ids))
                | (Evidence.raw_item_id.in_(dev_raw_item_ids))
            )
        elif dev_event_ids:
            evidence_query = evidence_query.filter(Claim.event_id.in_(dev_event_ids))
        else:
            evidence_query = evidence_query.filter(
                Evidence.raw_item_id.in_(dev_raw_item_ids)
            )
        for item in evidence_query.all():
            _stamp_seed_object(item)


def main() -> None:
    ensure_seed_data_allowed()
    db = SessionLocal()
    try:
        existing = db.query(Event).filter(Event.title == DEV_EVENT_TITLE).first()
        if existing:
            _mark_dev_seed_origins(db)
            db.commit()
            print("Development seed data already exists; no changes made.")
            return

        official_source = Source(
            name="[DEV SEED] Official AI Policy Office",
            url="https://example.invalid/dev-official-ai-policy",
            source_type=SourceType.government,
            reliability_score=90,
            domain_expertise=["AI policy"],
        )
        news_source = Source(
            name="[DEV SEED] Technology Policy News",
            url="https://example.invalid/dev-tech-policy-news",
            source_type=SourceType.news,
            reliability_score=70,
            domain_expertise=["technology policy"],
        )
        forum_source = Source(
            name="[DEV SEED] Developer Forum Thread",
            url="https://example.invalid/dev-community-thread",
            source_type=SourceType.forum,
            reliability_score=35,
            domain_expertise=["community signal"],
        )
        db.add_all([official_source, news_source, forum_source])
        db.flush()

        db.add_all(
            [
                SourceRegistry(
                    source_id=official_source.id,
                    source_type=official_source.source_type,
                    evidence_level=EvidenceLevel.official_statement,
                    domain_expertise=["AI policy"],
                    reliability_prior=90,
                    can_confirm_facts=True,
                    can_generate_signals=False,
                    requires_corroboration=False,
                    max_claim_status_allowed=ClaimStatus.confirmed,
                    confirmation_scope="government_policy_domain",
                    ingestion_method=IngestionMethod.manual,
                    tos_risk_level=TosRiskLevel.low,
                    notes="[DEV SEED] Official source may confirm AI policy facts within scope.",
                ),
                SourceRegistry(
                    source_id=news_source.id,
                    source_type=news_source.source_type,
                    evidence_level=EvidenceLevel.secondary_report,
                    domain_expertise=["technology policy"],
                    reliability_prior=70,
                    can_confirm_facts=False,
                    can_generate_signals=True,
                    requires_corroboration=True,
                    max_claim_status_allowed=ClaimStatus.supported,
                    confirmation_scope="reported_claims_only",
                    ingestion_method=IngestionMethod.rss,
                    tos_risk_level=TosRiskLevel.low,
                    notes="[DEV SEED] News supports reported claims but needs corroboration for confirmation.",
                ),
                SourceRegistry(
                    source_id=forum_source.id,
                    source_type=forum_source.source_type,
                    evidence_level=EvidenceLevel.community_signal,
                    domain_expertise=["community signal"],
                    reliability_prior=35,
                    can_confirm_facts=False,
                    can_generate_signals=True,
                    requires_corroboration=True,
                    max_claim_status_allowed=ClaimStatus.unverified,
                    confirmation_scope="signal_only",
                    ingestion_method=IngestionMethod.manual,
                    tos_risk_level=TosRiskLevel.medium,
                    notes="[DEV SEED] Forum source generates signal only.",
                ),
            ]
        )

        official_raw = RawItem(
            source_id=official_source.id,
            url="https://example.invalid/dev-official-ai-policy/release",
            title="[DEV SEED] Official policy release",
            snippet="Official policy office publishes final AI model reporting requirements.",
            raw_text="Development seed fixture only. This is not fetched pipeline output.",
            published_at=utc_now(),
            raw_hash="dev-seed-official-policy",
            source_type=SourceType.government,
        )
        news_raw = RawItem(
            source_id=news_source.id,
            url="https://example.invalid/dev-tech-policy-news/analysis",
            title="[DEV SEED] News analysis of policy impact",
            snippet="Analysts report startups may need additional compliance reviews.",
            raw_text="Development seed fixture only. This is not fetched pipeline output.",
            published_at=utc_now(),
            raw_hash="dev-seed-news-analysis",
            source_type=SourceType.news,
        )
        forum_raw = RawItem(
            source_id=forum_source.id,
            url="https://example.invalid/dev-community-thread/policy-discussion",
            title="[DEV SEED] Developer discussion about policy",
            snippet="Developers discuss possible open-source model impact.",
            raw_text="Development seed fixture only. This is not fetched pipeline output.",
            published_at=utc_now(),
            raw_hash="dev-seed-forum-discussion",
            source_type=SourceType.forum,
        )
        db.add_all([official_raw, news_raw, forum_raw])
        db.flush()

        event = Event(
            title=DEV_EVENT_TITLE,
            summary="Development fixture showing separate verified, reported, and community-signal claims.",
            category="tech_policy",
            status=EventStatus.developing,
            importance_score=65,
            confidence_score=72,
            signal_score=48,
            first_seen_at=utc_now(),
            last_updated_at=utc_now(),
        )
        db.add(event)
        db.flush()

        entity = Entity(
            name="[DEV SEED] AI Policy Office",
            entity_type="government",
            description="Development seed entity.",
            aliases=["AIPO Dev Fixture"],
        )
        db.add(entity)
        db.flush()

        db.add_all(
            [
                EventItem(
                    event_id=event.id, raw_item_id=official_raw.id, relevance_score=95
                ),
                EventItem(
                    event_id=event.id, raw_item_id=news_raw.id, relevance_score=80
                ),
                EventItem(
                    event_id=event.id, raw_item_id=forum_raw.id, relevance_score=50
                ),
                EventEntity(event_id=event.id, entity_id=entity.id, role="issuer"),
            ]
        )

        confirmed_claim = Claim(
            event_id=event.id,
            text="The policy office published final AI model reporting requirements.",
            claim_type=ClaimType.verified_fact,
            status=ClaimStatus.confirmed,
            confidence_score=92,
            evidence_count=1,
            contradiction_count=0,
        )
        reported_claim = Claim(
            event_id=event.id,
            text="Startups may need additional compliance reviews under the policy.",
            claim_type=ClaimType.reported_claim,
            status=ClaimStatus.supported,
            confidence_score=61,
            evidence_count=1,
            contradiction_count=0,
        )
        signal_claim = Claim(
            event_id=event.id,
            text="Developers are discussing possible open-source model impact.",
            claim_type=ClaimType.community_signal,
            status=ClaimStatus.unverified,
            confidence_score=25,
            evidence_count=1,
            contradiction_count=0,
        )
        db.add_all([confirmed_claim, reported_claim, signal_claim])
        db.flush()

        db.add_all(
            [
                ClaimEntity(
                    claim_id=confirmed_claim.id, entity_id=entity.id, role="issuer"
                ),
                Evidence(
                    claim_id=confirmed_claim.id,
                    source_id=official_source.id,
                    raw_item_id=official_raw.id,
                    url=official_raw.url,
                    evidence_text="Official source states final reporting requirements were published.",
                    support_type=SupportType.primary_evidence,
                    source_reliability_score=90,
                ),
                Evidence(
                    claim_id=reported_claim.id,
                    source_id=news_source.id,
                    raw_item_id=news_raw.id,
                    url=news_raw.url,
                    evidence_text="News analysis reports possible startup compliance review impact.",
                    support_type=SupportType.secondary_report,
                    source_reliability_score=70,
                ),
                Evidence(
                    claim_id=signal_claim.id,
                    source_id=forum_source.id,
                    raw_item_id=forum_raw.id,
                    url=forum_raw.url,
                    evidence_text="Forum discussion mentions developer concerns about open-source model impact.",
                    support_type=SupportType.mentions,
                    source_reliability_score=35,
                ),
                CommunitySignal(
                    event_id=event.id,
                    source_id=forum_source.id,
                    platform=CommunityPlatform.forum,
                    topic="open-source model impact",
                    volume_score=48,
                    sentiment=Sentiment.mixed,
                    credibility_score=25,
                    first_seen_at=utc_now(),
                    last_seen_at=utc_now(),
                ),
                TimelineItem(
                    event_id=event.id,
                    happened_at=utc_now(),
                    description="Development seed timeline item for the official policy publication.",
                    source_id=official_source.id,
                    raw_item_id=official_raw.id,
                    claim_id=confirmed_claim.id,
                    confidence_score=92,
                ),
                EvidenceGap(
                    claim_id=signal_claim.id,
                    gap_type=EvidenceGapType.missing_official_confirmation,
                    description="[DEV SEED] Community signal requires official confirmation before any fact upgrade.",
                    required_source_type=SourceType.government,
                    required_evidence_level=EvidenceLevel.official_statement,
                    severity=EvidenceGapSeverity.blocking,
                ),
                SourceReliabilityLedger(
                    source_id=official_source.id,
                    domain="AI policy",
                    historical_accuracy=90,
                    correction_rate=5,
                    primary_source_citation_rate=95,
                    contradiction_rate=3,
                    signal_usefulness=20,
                    sample_size=20,
                    confidence_interval=8,
                    last_evaluated_at=utc_now(),
                    notes="[DEV SEED] Domain-specific reliability ledger entry.",
                ),
            ]
        )

        company_blog_source = Source(
            name="[DEV SEED] Step 5 Company Blog Source",
            url="https://example.invalid/dev-step5-company-blog/rss.xml",
            source_type=SourceType.company,
            reliability_score=82,
            domain_expertise=["own organization"],
        )
        arxiv_source = Source(
            name="[DEV SEED] Step 5 arXiv Source",
            url="https://export.arxiv.org/api/query?search_query=all:robotics&start=0&max_results=5",
            source_type=SourceType.academic,
            reliability_score=78,
            domain_expertise=["research"],
        )
        github_source = Source(
            name="[DEV SEED] Step 5 GitHub Release Source",
            url="https://github.com/example/dev-step5",
            source_type=SourceType.github,
            reliability_score=76,
            domain_expertise=["repository_activity"],
        )
        hn_source = Source(
            name="[DEV SEED] Step 5 Hacker News Source",
            url="https://hacker-news.firebaseio.com/v0/topstories.json",
            source_type=SourceType.forum,
            reliability_score=35,
            domain_expertise=["community signal"],
        )
        review_source = Source(
            name="[DEV SEED] Step 5 RSS Review Source",
            url="https://example.invalid/dev-step5-rss.xml",
            source_type=SourceType.news,
            reliability_score=62,
            domain_expertise=["AI industry"],
        )
        prohibited_source = Source(
            name="[DEV SEED] Step 5 Prohibited Source",
            url="https://example.invalid/dev-step5-prohibited",
            source_type=SourceType.social,
            reliability_score=20,
            domain_expertise=["community signal"],
        )
        db.add_all(
            [
                company_blog_source,
                arxiv_source,
                github_source,
                hn_source,
                review_source,
                prohibited_source,
            ]
        )
        db.flush()
        db.add_all(
            [
                SourceRegistry(
                    source_id=company_blog_source.id,
                    source_type=company_blog_source.source_type,
                    evidence_level=EvidenceLevel.official_statement,
                    domain_expertise=["own organization"],
                    reliability_prior=82,
                    can_confirm_facts=True,
                    can_generate_signals=False,
                    requires_corroboration=False,
                    max_claim_status_allowed=ClaimStatus.confirmed,
                    confirmation_scope="own_organization_only",
                    ingestion_method=IngestionMethod.rss,
                    tos_risk_level=TosRiskLevel.low,
                    notes="[DEV SEED] Step 5 company blog source fixture; can confirm only its own statements.",
                ),
                SourceRegistry(
                    source_id=arxiv_source.id,
                    source_type=arxiv_source.source_type,
                    evidence_level=EvidenceLevel.primary_record,
                    domain_expertise=["research"],
                    reliability_prior=78,
                    can_confirm_facts=True,
                    can_generate_signals=False,
                    requires_corroboration=False,
                    max_claim_status_allowed=ClaimStatus.confirmed,
                    confirmation_scope="academic_claims_only",
                    ingestion_method=IngestionMethod.api,
                    tos_risk_level=TosRiskLevel.low,
                    notes="[DEV SEED] Step 5 arXiv source fixture for mocked connector development.",
                ),
                SourceRegistry(
                    source_id=github_source.id,
                    source_type=github_source.source_type,
                    evidence_level=EvidenceLevel.primary_record,
                    domain_expertise=["repository_activity"],
                    reliability_prior=76,
                    can_confirm_facts=True,
                    can_generate_signals=True,
                    requires_corroboration=False,
                    max_claim_status_allowed=ClaimStatus.confirmed,
                    confirmation_scope="repository_activity_only",
                    ingestion_method=IngestionMethod.api,
                    tos_risk_level=TosRiskLevel.low,
                    notes="[DEV SEED] Step 5 GitHub releases fixture; repository activity only.",
                ),
                SourceRegistry(
                    source_id=hn_source.id,
                    source_type=hn_source.source_type,
                    evidence_level=EvidenceLevel.community_signal,
                    domain_expertise=["community signal"],
                    reliability_prior=35,
                    can_confirm_facts=False,
                    can_generate_signals=True,
                    requires_corroboration=True,
                    max_claim_status_allowed=ClaimStatus.unverified,
                    confirmation_scope="signal_only",
                    ingestion_method=IngestionMethod.api,
                    tos_risk_level=TosRiskLevel.low,
                    notes="[DEV SEED] Step 5 Hacker News fixture; signal only, never fact confirmation.",
                ),
                SourceRegistry(
                    source_id=review_source.id,
                    source_type=review_source.source_type,
                    evidence_level=EvidenceLevel.secondary_report,
                    domain_expertise=["AI industry"],
                    reliability_prior=62,
                    can_confirm_facts=False,
                    can_generate_signals=True,
                    requires_corroboration=True,
                    max_claim_status_allowed=ClaimStatus.supported,
                    confirmation_scope="reported_claims_only",
                    ingestion_method=IngestionMethod.rss,
                    tos_risk_level=TosRiskLevel.low,
                    notes="[DEV SEED] Step 5 source-aware ingestion review fixture.",
                ),
                SourceRegistry(
                    source_id=prohibited_source.id,
                    source_type=prohibited_source.source_type,
                    evidence_level=EvidenceLevel.social_signal,
                    domain_expertise=["community signal"],
                    reliability_prior=20,
                    can_confirm_facts=False,
                    can_generate_signals=False,
                    requires_corroboration=True,
                    max_claim_status_allowed=ClaimStatus.unverified,
                    confirmation_scope="signal_only",
                    ingestion_method=IngestionMethod.scraper_restricted,
                    tos_risk_level=TosRiskLevel.prohibited,
                    notes="[DEV SEED] Step 5 prohibited source fixture; ingestion must skip this source.",
                ),
            ]
        )
        db.add(
            RawItem(
                source_id=review_source.id,
                url="https://example.invalid/dev-step5/raw-item",
                canonical_url="https://example.invalid/dev-step5/raw-item",
                title="[DEV SEED] Step 5 raw item awaiting admin review",
                snippet="Development fixture for RawItem admin review; not fetched production output.",
                raw_text="Development fixture only. This is not fetched pipeline output and contains no extracted claims.",
                published_at=utc_now(),
                raw_hash="dev-seed-step5-raw-hash",
                content_hash="dev-seed-step5-content-hash",
                source_type=SourceType.news,
                review_status=RawItemReviewStatus.pending,
                ingestion_metadata={
                    "fixture": True,
                    "phase": "step5",
                    "note": "Hand-authored RawItem review fixture, not pipeline output.",
                },
            )
        )
        db.add_all(
            [
                RawItem(
                    source_id=company_blog_source.id,
                    url="https://example.invalid/dev-step6/company-official-release",
                    canonical_url="https://example.invalid/dev-step6/company-official-release",
                    title="[DEV SEED] Step 6 official product release RawItem",
                    snippet="Company blog says Example Lab released Model Z with a public model card.",
                    raw_text="Company blog says Example Lab released Model Z with a public model card and deployment notes.",
                    published_at=utc_now(),
                    raw_hash="dev-seed-step6-official-release-raw-hash",
                    content_hash="dev-seed-step6-official-release-content-hash",
                    source_type=SourceType.company,
                    review_status=RawItemReviewStatus.reviewed,
                    ingestion_metadata={
                        "fixture": True,
                        "phase": "step6",
                        "note": "Reviewed extraction fixture, not real pipeline output.",
                    },
                ),
                RawItem(
                    source_id=hn_source.id,
                    url="https://example.invalid/dev-step6/community-signal",
                    canonical_url="https://example.invalid/dev-step6/community-signal",
                    title="[DEV SEED] Step 6 community signal RawItem",
                    snippet="Forum users report early rollout issues for Model Z.",
                    raw_text="Forum users report early rollout issues for Model Z and ask whether there is official confirmation.",
                    published_at=utc_now(),
                    raw_hash="dev-seed-step6-community-signal-raw-hash",
                    content_hash="dev-seed-step6-community-signal-content-hash",
                    source_type=SourceType.forum,
                    review_status=RawItemReviewStatus.reviewed,
                    ingestion_metadata={
                        "fixture": True,
                        "phase": "step6",
                        "note": "Community signal extraction fixture; cannot confirm facts.",
                    },
                ),
                RawItem(
                    source_id=review_source.id,
                    url="https://example.invalid/dev-step6/news-secondary-report",
                    canonical_url="https://example.invalid/dev-step6/news-secondary-report",
                    title="[DEV SEED] Step 6 news secondary report RawItem",
                    snippet="News report says Example Lab may expand Model Z access next quarter.",
                    raw_text="News report says Example Lab may expand Model Z access next quarter, citing people familiar with the plans.",
                    published_at=utc_now(),
                    raw_hash="dev-seed-step6-news-secondary-raw-hash",
                    content_hash="dev-seed-step6-news-secondary-content-hash",
                    source_type=SourceType.news,
                    review_status=RawItemReviewStatus.reviewed,
                    ingestion_metadata={
                        "fixture": True,
                        "phase": "step6",
                        "note": "Secondary-report extraction fixture; needs corroboration.",
                    },
                ),
                RawItem(
                    source_id=github_source.id,
                    url="https://example.invalid/dev-step6/github-release",
                    canonical_url="https://example.invalid/dev-step6/github-release",
                    title="[DEV SEED] Step 6 GitHub release RawItem",
                    snippet="GitHub release v1.2 was published for the Model Z SDK.",
                    raw_text="GitHub release v1.2 was published for the Model Z SDK with changelog entries and repository activity.",
                    published_at=utc_now(),
                    raw_hash="dev-seed-step6-github-release-raw-hash",
                    content_hash="dev-seed-step6-github-release-content-hash",
                    source_type=SourceType.github,
                    review_status=RawItemReviewStatus.reviewed,
                    ingestion_metadata={
                        "fixture": True,
                        "phase": "step6",
                        "note": "GitHub activity fixture; not market adoption evidence.",
                    },
                ),
                RawItem(
                    source_id=official_source.id,
                    url="https://example.invalid/dev-step6/contradiction",
                    canonical_url="https://example.invalid/dev-step6/contradiction",
                    title="[DEV SEED] Step 6 contradiction RawItem",
                    snippet="Official notice says no exemption was granted.",
                    raw_text="Official notice says no exemption was granted and that prior reports remain under review.",
                    published_at=utc_now(),
                    raw_hash="dev-seed-step6-contradiction-raw-hash",
                    content_hash="dev-seed-step6-contradiction-content-hash",
                    source_type=SourceType.government,
                    review_status=RawItemReviewStatus.reviewed,
                    ingestion_metadata={
                        "fixture": True,
                        "phase": "step6",
                        "note": "Contradiction candidate extraction fixture, not adjudicated output.",
                    },
                ),
            ]
        )

        contradiction_source = Source(
            name="[DEV SEED] Official Contradiction Office",
            url="https://example.invalid/dev-official-contradiction",
            source_type=SourceType.official,
            reliability_score=88,
            domain_expertise=["AI policy"],
        )
        root_news = Source(
            name="[DEV SEED] Root News Wire",
            url="https://example.invalid/dev-root-wire",
            source_type=SourceType.news,
            reliability_score=65,
            domain_expertise=["AI industry"],
        )
        copied_news = Source(
            name="[DEV SEED] Copied News Report",
            url="https://example.invalid/dev-copied-news",
            source_type=SourceType.news,
            reliability_score=58,
            domain_expertise=["AI industry"],
        )
        republished_news = Source(
            name="[DEV SEED] Republished News Report",
            url="https://example.invalid/dev-republished-news",
            source_type=SourceType.news,
            reliability_score=55,
            domain_expertise=["AI industry"],
        )
        db.add_all([contradiction_source, root_news, copied_news, republished_news])
        db.flush()

        db.add_all(
            [
                SourceRegistry(
                    source_id=contradiction_source.id,
                    source_type=SourceType.official,
                    evidence_level=EvidenceLevel.official_statement,
                    domain_expertise=["AI policy"],
                    reliability_prior=88,
                    can_confirm_facts=True,
                    can_generate_signals=False,
                    requires_corroboration=False,
                    max_claim_status_allowed=ClaimStatus.confirmed,
                    confirmation_scope="government_policy_domain",
                    ingestion_method=IngestionMethod.manual,
                    tos_risk_level=TosRiskLevel.low,
                    notes="[DEV SEED] Official contradiction source.",
                ),
                SourceRegistry(
                    source_id=root_news.id,
                    source_type=SourceType.news,
                    evidence_level=EvidenceLevel.independent_report,
                    domain_expertise=["AI industry"],
                    reliability_prior=65,
                    can_confirm_facts=False,
                    can_generate_signals=True,
                    requires_corroboration=True,
                    max_claim_status_allowed=ClaimStatus.supported,
                    confirmation_scope="reported_claims_only",
                    ingestion_method=IngestionMethod.rss,
                    tos_risk_level=TosRiskLevel.low,
                ),
                SourceRegistry(
                    source_id=copied_news.id,
                    source_type=SourceType.news,
                    evidence_level=EvidenceLevel.secondary_report,
                    domain_expertise=["AI industry"],
                    reliability_prior=58,
                    can_confirm_facts=False,
                    can_generate_signals=True,
                    requires_corroboration=True,
                    max_claim_status_allowed=ClaimStatus.supported,
                    confirmation_scope="reported_claims_only",
                    ingestion_method=IngestionMethod.rss,
                    tos_risk_level=TosRiskLevel.low,
                ),
                SourceRegistry(
                    source_id=republished_news.id,
                    source_type=SourceType.news,
                    evidence_level=EvidenceLevel.secondary_report,
                    domain_expertise=["AI industry"],
                    reliability_prior=55,
                    can_confirm_facts=False,
                    can_generate_signals=True,
                    requires_corroboration=True,
                    max_claim_status_allowed=ClaimStatus.supported,
                    confirmation_scope="reported_claims_only",
                    ingestion_method=IngestionMethod.rss,
                    tos_risk_level=TosRiskLevel.low,
                ),
            ]
        )
        db.add_all(
            [
                SourceRelationship(
                    source_id=copied_news.id,
                    related_source_id=root_news.id,
                    root_source_id=root_news.id,
                    relationship_type=SourceRelationshipType.copies,
                    confidence_score=90,
                    notes="[DEV SEED] Copied from root source.",
                ),
                SourceRelationship(
                    source_id=republished_news.id,
                    related_source_id=root_news.id,
                    root_source_id=root_news.id,
                    relationship_type=SourceRelationshipType.republished_from,
                    confidence_score=85,
                    notes="[DEV SEED] Republished from root source.",
                ),
            ]
        )
        db.flush()

        disputed_event = Event(
            title="[DEV SEED] Disputed community AI policy rumor",
            summary="Development fixture where an official source contradicts a community/news claim.",
            category="tech_policy",
            status=EventStatus.disputed,
            importance_score=55,
            confidence_score=35,
            signal_score=78,
            first_seen_at=utc_now(),
            last_updated_at=utc_now(),
        )
        same_root_event = Event(
            title="[DEV SEED] Multiple reports with one independent root",
            summary="Development fixture showing several reports count as one independent source group.",
            category="ai",
            status=EventStatus.reported,
            importance_score=45,
            confidence_score=42,
            signal_score=52,
            first_seen_at=utc_now(),
            last_updated_at=utc_now(),
        )
        gap_event = Event(
            title="[DEV SEED] Claim with explicit evidence gaps",
            summary="Development fixture containing missing primary, independent, and contradiction evidence gaps.",
            category="robotics",
            status=EventStatus.reported,
            importance_score=40,
            confidence_score=30,
            signal_score=35,
            first_seen_at=utc_now(),
            last_updated_at=utc_now(),
        )
        db.add_all([disputed_event, same_root_event, gap_event])
        db.flush()

        disputed_claim = Claim(
            event_id=disputed_event.id,
            text="A community report claims a policy exemption was granted.",
            claim_type=ClaimType.reported_claim,
            status=ClaimStatus.disputed,
            confidence_score=28,
            evidence_count=2,
            contradiction_count=1,
        )
        same_root_claim = Claim(
            event_id=same_root_event.id,
            text="Several news reports say a robotics vendor is preparing a launch.",
            claim_type=ClaimType.reported_claim,
            status=ClaimStatus.supported,
            confidence_score=42,
            evidence_count=3,
            contradiction_count=0,
        )
        gap_claim = Claim(
            event_id=gap_event.id,
            text="A robotics benchmark allegedly improved after a private model update.",
            claim_type=ClaimType.reported_claim,
            status=ClaimStatus.unverified,
            confidence_score=22,
            evidence_count=1,
            contradiction_count=0,
        )
        db.add_all([disputed_claim, same_root_claim, gap_claim])
        db.flush()

        disputed_evidence = Evidence(
            claim_id=disputed_claim.id,
            source_id=news_source.id,
            url="https://example.invalid/dev-tech-policy-news/rumor",
            evidence_text="News report says a policy exemption was discussed.",
            support_type=SupportType.secondary_report,
            source_reliability_score=70,
        )
        contradiction_evidence = Evidence(
            claim_id=disputed_claim.id,
            source_id=contradiction_source.id,
            url="https://example.invalid/dev-official-contradiction/notice",
            evidence_text="Official notice says no exemption was granted.",
            support_type=SupportType.contradicts,
            source_reliability_score=88,
        )
        root_evidence = Evidence(
            claim_id=same_root_claim.id,
            source_id=root_news.id,
            url="https://example.invalid/dev-root-wire/launch",
            evidence_text="Root wire report describes expected launch preparations.",
            support_type=SupportType.secondary_report,
            source_reliability_score=65,
        )
        copied_evidence = Evidence(
            claim_id=same_root_claim.id,
            source_id=copied_news.id,
            url="https://example.invalid/dev-copied-news/launch",
            evidence_text="Copied report repeats the root wire report.",
            support_type=SupportType.secondary_report,
            source_reliability_score=58,
        )
        republished_evidence = Evidence(
            claim_id=same_root_claim.id,
            source_id=republished_news.id,
            url="https://example.invalid/dev-republished-news/launch",
            evidence_text="Republished report repeats the root wire report.",
            support_type=SupportType.secondary_report,
            source_reliability_score=55,
        )
        gap_evidence = Evidence(
            claim_id=gap_claim.id,
            source_id=news_source.id,
            url="https://example.invalid/dev-tech-policy-news/benchmark",
            evidence_text="Secondary report mentions a private benchmark improvement.",
            support_type=SupportType.secondary_report,
            source_reliability_score=70,
        )
        db.add_all(
            [
                disputed_evidence,
                contradiction_evidence,
                root_evidence,
                copied_evidence,
                republished_evidence,
                gap_evidence,
            ]
        )
        db.flush()

        db.add_all(
            [
                EvidenceIndependenceGroup(
                    claim_id=same_root_claim.id,
                    root_source_id=root_news.id,
                    evidence_ids=[
                        str(root_evidence.id),
                        str(copied_evidence.id),
                        str(republished_evidence.id),
                    ],
                    independent_source_count=1,
                    derived_source_count=2,
                    notes="[DEV SEED] Multiple links derive from one root source.",
                ),
                EvidenceGap(
                    claim_id=gap_claim.id,
                    gap_type=EvidenceGapType.missing_independent_report,
                    description="[DEV SEED] Claim needs an independent report.",
                    required_source_type=SourceType.news,
                    required_evidence_level=EvidenceLevel.independent_report,
                    severity=EvidenceGapSeverity.high,
                ),
                EvidenceGap(
                    claim_id=gap_claim.id,
                    gap_type=EvidenceGapType.missing_primary_source,
                    description="[DEV SEED] Claim needs primary benchmark evidence.",
                    required_evidence_level=EvidenceLevel.primary_record,
                    severity=EvidenceGapSeverity.blocking,
                ),
                EvidenceGap(
                    claim_id=gap_claim.id,
                    gap_type=EvidenceGapType.missing_contradiction_check,
                    description="[DEV SEED] Claim has no contradiction check yet.",
                    severity=EvidenceGapSeverity.medium,
                ),
            ]
        )

        scoring_run = ScoringRun(
            target_type="all",
            status=PipelineRunStatus.succeeded,
            started_at=utc_now(),
            finished_at=utc_now(),
            claims_scored=6,
            events_updated=4,
            scoring_metadata={
                "fixture": True,
                "phase": "step7",
                "note": "Hand-authored scoring fixture, not live scoring output.",
                "statusAliases": {"succeeded": "success", "partial": "partial_success"},
            },
        )
        db.add(scoring_run)
        db.flush()
        db.add_all(
            [
                ScoringRunStep(
                    scoring_run_id=scoring_run.id,
                    step_name="score_claim_fixtures",
                    status=PipelineStepStatus.succeeded,
                    started_at=utc_now(),
                    finished_at=utc_now(),
                    items_processed=6,
                    step_metadata={"fixture": True},
                ),
                ScoringRunStep(
                    scoring_run_id=scoring_run.id,
                    step_name="aggregate_event_fixtures",
                    status=PipelineStepStatus.succeeded,
                    started_at=utc_now(),
                    finished_at=utc_now(),
                    items_processed=4,
                    step_metadata={"fixture": True},
                ),
            ]
        )
        db.add_all(
            [
                ScoreExplanation(
                    target_type="claim",
                    target_id=confirmed_claim.id,
                    confidence_score=92,
                    signal_score=48,
                    status=ClaimStatus.confirmed.value,
                    components_json={
                        "primarySourceScore": 100,
                        "independentSourceScore": 100,
                        "sourceReliabilityScore": 90,
                        "evidenceDirectnessScore": 100,
                        "recencyScore": 50,
                        "contradictionPenalty": 0,
                        "evidenceGapPenalty": 0,
                        "communityVolume": 48,
                        "growthRate": 50,
                        "entityImportance": 80,
                        "crossPlatformPresence": 35,
                        "noveltyScore": 50,
                        "credibilityHint": 20,
                    },
                    reasons_json=[
                        "[DEV SEED] Official primary evidence supports the claim."
                    ],
                    limitations_json=[
                        "[DEV SEED] Fixture explanation; not live scoring output."
                    ],
                    evidence_gaps_json=[],
                ),
                ScoreExplanation(
                    target_type="claim",
                    target_id=signal_claim.id,
                    confidence_score=25,
                    signal_score=72,
                    status=ClaimStatus.unverified.value,
                    components_json={
                        "primarySourceScore": 0,
                        "independentSourceScore": 0,
                        "sourceReliabilityScore": 35,
                        "evidenceDirectnessScore": 0,
                        "recencyScore": 50,
                        "contradictionPenalty": 0,
                        "evidenceGapPenalty": 55,
                        "communityVolume": 90,
                        "growthRate": 50,
                        "entityImportance": 60,
                        "crossPlatformPresence": 70,
                        "noveltyScore": 50,
                        "credibilityHint": 25,
                    },
                    reasons_json=[
                        "[DEV SEED] Community discussion contributes to signal only."
                    ],
                    limitations_json=[
                        "[DEV SEED] Community-only evidence limits confidence.",
                        "[DEV SEED] Mentions do not count as supporting evidence.",
                        "[DEV SEED] Missing official confirmation remains open.",
                    ],
                    evidence_gaps_json=[
                        {
                            "gapType": EvidenceGapType.missing_official_confirmation.value,
                            "description": "[DEV SEED] Community signal requires official confirmation before any fact upgrade.",
                            "severity": EvidenceGapSeverity.blocking.value,
                            "status": "open",
                        }
                    ],
                ),
                ScoreExplanation(
                    target_type="claim",
                    target_id=disputed_claim.id,
                    confidence_score=28,
                    signal_score=78,
                    status=ClaimStatus.disputed.value,
                    components_json={
                        "primarySourceScore": 35,
                        "independentSourceScore": 45,
                        "sourceReliabilityScore": 79,
                        "evidenceDirectnessScore": 35,
                        "recencyScore": 50,
                        "contradictionPenalty": 80,
                        "evidenceGapPenalty": 0,
                        "communityVolume": 78,
                        "growthRate": 50,
                        "entityImportance": 65,
                        "crossPlatformPresence": 70,
                        "noveltyScore": 50,
                        "credibilityHint": 35,
                    },
                    reasons_json=[
                        "[DEV SEED] Support and official contradiction are both present."
                    ],
                    limitations_json=[
                        "[DEV SEED] Official contradiction prevents confirmed status."
                    ],
                    evidence_gaps_json=[],
                ),
                ScoreExplanation(
                    target_type="claim",
                    target_id=same_root_claim.id,
                    confidence_score=42,
                    signal_score=52,
                    status=ClaimStatus.supported.value,
                    components_json={
                        "primarySourceScore": 35,
                        "independentSourceScore": 45,
                        "sourceReliabilityScore": 60,
                        "evidenceDirectnessScore": 35,
                        "recencyScore": 50,
                        "contradictionPenalty": 0,
                        "evidenceGapPenalty": 0,
                        "communityVolume": 40,
                        "growthRate": 50,
                        "entityImportance": 60,
                        "crossPlatformPresence": 35,
                        "noveltyScore": 50,
                        "credibilityHint": 30,
                    },
                    reasons_json=["[DEV SEED] Several reports support the claim."],
                    limitations_json=[
                        "[DEV SEED] Multiple reports trace to one root source, so independence is limited."
                    ],
                    evidence_gaps_json=[],
                ),
                ScoreExplanation(
                    target_type="claim",
                    target_id=gap_claim.id,
                    confidence_score=22,
                    signal_score=35,
                    status=ClaimStatus.unverified.value,
                    components_json={
                        "primarySourceScore": 35,
                        "independentSourceScore": 45,
                        "sourceReliabilityScore": 70,
                        "evidenceDirectnessScore": 35,
                        "recencyScore": 50,
                        "contradictionPenalty": 0,
                        "evidenceGapPenalty": 95,
                        "communityVolume": 20,
                        "growthRate": 50,
                        "entityImportance": 55,
                        "crossPlatformPresence": 0,
                        "noveltyScore": 50,
                        "credibilityHint": 20,
                    },
                    reasons_json=["[DEV SEED] Secondary report is present."],
                    limitations_json=[
                        "[DEV SEED] Open blocking EvidenceGaps cap confidence.",
                        "[DEV SEED] Missing primary benchmark evidence remains unresolved.",
                    ],
                    evidence_gaps_json=[
                        {
                            "gapType": EvidenceGapType.missing_primary_source.value,
                            "description": "[DEV SEED] Claim needs primary benchmark evidence.",
                            "severity": EvidenceGapSeverity.blocking.value,
                            "status": "open",
                        }
                    ],
                ),
                ScoreExplanation(
                    target_type="event",
                    target_id=event.id,
                    confidence_score=72,
                    signal_score=48,
                    status=EventStatus.developing.value,
                    components_json={
                        "claimConfidenceAverage": 72,
                        "eventSignalScore": 48,
                        "claimCount": 3,
                        "disputedClaimCount": 0,
                    },
                    reasons_json=[
                        "[DEV SEED] Event combines confirmed, reported, and community-signal claims."
                    ],
                    limitations_json=[
                        "[DEV SEED] Fixture explanation; not live scoring output."
                    ],
                    evidence_gaps_json=[],
                ),
            ]
        )

        _mark_dev_seed_origins(db)
        db.commit()
        print("Inserted development-only seed data. It is not real pipeline output.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
