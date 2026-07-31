from uuid import uuid4

import pytest
from pydantic import ValidationError

import app.models as models
from app.models import Base
from app.models.enums import ClaimStatus, ClaimType, DataOrigin, EventStatus, SourceType, SupportType
from app.schemas.claim import ClaimCreate
from app.schemas.community_signal import CommunitySignalCreate
from app.schemas.event import EventCreate
from app.schemas.evidence import EvidenceCreate
from app.schemas.source import SourceCreate

REQUIRED_TABLES = {
    "sources",
    "raw_items",
    "events",
    "event_items",
    "claims",
    "evidence",
    "entities",
    "event_entities",
    "claim_entities",
    "timeline_items",
    "community_signals",
    "watchlists",
    "watchlist_items",
    "source_registry",
    "source_relationships",
    "evidence_independence_groups",
    "evidence_gaps",
    "source_reliability_ledger",
    "pipeline_runs",
    "pipeline_step_logs",
    "ingestion_dry_runs",
    "real_data_trials",
    "extraction_runs",
    "extraction_run_steps",
    "extraction_review_items",
    "event_candidates",
    "event_candidate_items",
    "clustering_runs",
    "clustering_run_steps",
    "topic_runs",
    "query_plans",
    "source_plans",
    "topic_run_raw_items",
    "topic_run_events",
    "topic_run_claims",
    "intelligence_reports",
    "topic_graph_views",
}

CANONICAL_MODELS = {
    "Source",
    "RawItem",
    "Event",
    "Claim",
    "Evidence",
    "Entity",
    "TimelineItem",
    "CommunitySignal",
    "Watchlist",
    "WatchlistItem",
    "SourceRegistry",
    "SourceRelationship",
    "EvidenceIndependenceGroup",
    "EvidenceGap",
    "SourceReliabilityLedger",
    "PipelineRun",
    "PipelineStepLog",
    "IngestionDryRun",
    "RealDataTrial",
    "ExtractionRun",
    "ExtractionRunStep",
    "ExtractionReviewItem",
    "EventCandidate",
    "EventCandidateItem",
    "ClusteringRun",
    "ClusteringRunStep",
    "TopicRun",
    "QueryPlan",
    "SourcePlan",
    "TopicRunRawItem",
    "TopicRunEvent",
    "TopicRunClaim",
    "IntelligenceReport",
    "TopicGraphView",
}


def test_all_required_tables_exist() -> None:
    assert REQUIRED_TABLES.issubset(set(Base.metadata.tables))


def test_canonical_model_names_exist_in_code() -> None:
    for model_name in CANONICAL_MODELS:
        assert hasattr(models, model_name)


def test_canonical_models_are_registered_in_sqlalchemy_metadata() -> None:
    for model_name in CANONICAL_MODELS:
        model = getattr(models, model_name)
        assert model.__table__.metadata is Base.metadata
        assert model.__tablename__ in Base.metadata.tables


def test_enum_values_match_contract() -> None:
    assert {value.value for value in SourceType} == {
        "official",
        "government",
        "company",
        "academic",
        "news",
        "forum",
        "social",
        "github",
        "database",
    }
    assert {value.value for value in EventStatus} == {
        "weak_signal",
        "reported",
        "confirmed",
        "disputed",
        "debunked",
        "resolved",
        "developing",
    }
    assert {value.value for value in ClaimType} == {
        "verified_fact",
        "reported_claim",
        "community_signal",
        "opinion",
        "inference",
        "prediction",
        "disputed_claim",
    }
    assert {value.value for value in ClaimStatus} == {
        "confirmed",
        "supported",
        "unverified",
        "disputed",
        "contradicted",
        "false",
        "unclear",
    }
    assert {value.value for value in SupportType} == {
        "supports",
        "contradicts",
        "mentions",
        "context",
        "primary_evidence",
        "secondary_report",
    }
    assert {value.value for value in models.EvidenceLevel} == {
        "primary",
        "official_statement",
        "primary_record",
        "independent_report",
        "secondary_report",
        "expert_analysis",
        "community_signal",
        "social_signal",
        "unknown",
    }
    assert {value.value for value in models.SourceRelationshipType} == {
        "independent",
        "same_owner",
        "syndicated_from",
        "cites",
        "quotes",
        "copies",
        "derived_from",
        "republished_from",
        "unknown",
    }
    assert {value.value for value in models.EvidenceGapType} == {
        "missing_official_confirmation",
        "missing_independent_report",
        "missing_primary_source",
        "missing_technical_benchmark",
        "missing_contradiction_check",
        "missing_source_independence",
        "missing_domain_expert_analysis",
        "insufficient_direct_evidence",
        "only_community_signal",
        "only_secondary_reports",
    }
    assert {value.value for value in models.RawItemReviewStatus} == {
        "pending",
        "reviewed",
        "ignored",
        "event_candidate_created",
        "attached_to_event",
    }
    assert {value.value for value in DataOrigin} == {
        "seed",
        "fixture",
        "manual",
        "real_ingestion",
        "real_extraction",
        "review_approved",
        "imported",
    }
    assert {value.value for value in models.PipelineRunStatus} == {"queued", "running", "succeeded", "failed", "partial"}
    assert {value.value for value in models.PipelineStepStatus} == {"pending", "running", "succeeded", "failed", "skipped"}
    assert {value.value for value in models.PipelineJobType} == {"fetch_sources"}
    assert {value.value for value in models.TopicRunStatus} == {
        "pending",
        "planning",
        "discovering_sources",
        "ingesting",
        "extracting",
        "scoring",
        "clustering",
        "building_graph",
        "generating_report",
        "evaluating",
        "needs_review",
        "completed",
        "failed",
        "cancelled",
        "partial_success",
    }
    assert {value.value for value in models.ExtractionReviewType} == {"entity", "claim", "evidence_link", "contradiction", "evidence_gap"}
    assert {value.value for value in models.ExtractionReviewStatus} == {
        "pending",
        "approved",
        "rejected",
        "needs_revision",
        "auto_approved",
    }
    assert {value.value for value in models.EventCandidateReviewStatus} == {"pending", "approved", "rejected", "needs_revision", "merged"}


def test_invalid_source_type_is_rejected() -> None:
    with pytest.raises(ValidationError):
        SourceCreate(name="Bad source", url="https://example.invalid", source_type="blog")


def test_invalid_claim_type_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ClaimCreate(event_id=uuid4(), text="A broad unsupported statement.", claim_type="factish")


def test_invalid_support_type_is_rejected() -> None:
    with pytest.raises(ValidationError):
        EvidenceCreate(claim_id=uuid4(), source_id=uuid4(), support_type="proves_everything")


def test_claim_must_belong_to_event() -> None:
    event_id = Base.metadata.tables["claims"].c.event_id
    assert not event_id.nullable
    assert any(fk.column.table.name == "events" and fk.column.name == "id" for fk in event_id.foreign_keys)


def test_evidence_must_belong_to_claim_and_source() -> None:
    evidence = Base.metadata.tables["evidence"]
    assert not evidence.c.claim_id.nullable
    assert not evidence.c.source_id.nullable
    assert any(fk.column.table.name == "claims" for fk in evidence.c.claim_id.foreign_keys)
    assert any(fk.column.table.name == "sources" for fk in evidence.c.source_id.foreign_keys)


def test_source_intelligence_relationships_exist() -> None:
    registry = Base.metadata.tables["source_registry"]
    assert not registry.c.source_id.nullable
    assert any(fk.column.table.name == "sources" for fk in registry.c.source_id.foreign_keys)

    relationships = Base.metadata.tables["source_relationships"]
    assert any(fk.column.table.name == "sources" for fk in relationships.c.source_id.foreign_keys)
    assert any(fk.column.table.name == "sources" for fk in relationships.c.related_source_id.foreign_keys)

    groups = Base.metadata.tables["evidence_independence_groups"]
    assert any(fk.column.table.name == "claims" for fk in groups.c.claim_id.foreign_keys)
    assert any(fk.column.table.name == "sources" for fk in groups.c.root_source_id.foreign_keys)

    gaps = Base.metadata.tables["evidence_gaps"]
    assert any(fk.column.table.name == "claims" for fk in gaps.c.claim_id.foreign_keys)


def test_step5_pipeline_and_raw_item_review_relationships_exist() -> None:
    raw_items = Base.metadata.tables["raw_items"]
    assert "canonical_url" in raw_items.c
    assert "content_hash" in raw_items.c
    assert "ingestion_metadata" in raw_items.c
    assert "review_status" in raw_items.c
    assert "data_origin" in raw_items.c
    assert any(fk.column.table.name == "pipeline_runs" for fk in raw_items.c.pipeline_run_id.foreign_keys)
    assert any(fk.column.table.name == "raw_items" for fk in raw_items.c.duplicate_of_raw_item_id.foreign_keys)

    for table_name in ["events", "claims", "evidence", "entities", "community_signals", "timeline_items"]:
        assert "data_origin" in Base.metadata.tables[table_name].c

    pipeline_runs = Base.metadata.tables["pipeline_runs"]
    assert not pipeline_runs.c.job_type.nullable
    assert not pipeline_runs.c.status.nullable

    pipeline_steps = Base.metadata.tables["pipeline_step_logs"]
    assert any(fk.column.table.name == "pipeline_runs" for fk in pipeline_steps.c.run_id.foreign_keys)
    assert any(fk.column.table.name == "sources" for fk in pipeline_steps.c.source_id.foreign_keys)


def test_topic_run_raw_item_has_run_scoped_discovery_metadata() -> None:
    binding = Base.metadata.tables["topic_run_raw_items"]
    assert "discovery_metadata" in binding.c
    assert binding.c.discovery_metadata.nullable


def test_step6_extraction_review_relationships_exist() -> None:
    runs = Base.metadata.tables["extraction_runs"]
    assert any(fk.column.table.name == "raw_items" for fk in runs.c.raw_item_id.foreign_keys)
    assert not runs.c.status.nullable

    steps = Base.metadata.tables["extraction_run_steps"]
    assert any(fk.column.table.name == "extraction_runs" for fk in steps.c.run_id.foreign_keys)

    review = Base.metadata.tables["extraction_review_items"]
    assert not review.c.review_type.nullable
    assert not review.c.status.nullable
    assert any(fk.column.table.name == "extraction_runs" for fk in review.c.run_id.foreign_keys)
    assert any(fk.column.table.name == "raw_items" for fk in review.c.raw_item_id.foreign_keys)
    assert any(fk.column.table.name == "claims" for fk in review.c.claim_id.foreign_keys)
    assert any(fk.column.table.name == "evidence" for fk in review.c.evidence_id.foreign_keys)


def test_join_tables_exist_with_composite_primary_keys() -> None:
    assert {column.name for column in Base.metadata.tables["event_items"].primary_key.columns} == {"event_id", "raw_item_id"}
    assert {column.name for column in Base.metadata.tables["event_entities"].primary_key.columns} == {"event_id", "entity_id"}
    assert {column.name for column in Base.metadata.tables["claim_entities"].primary_key.columns} == {"claim_id", "entity_id"}


def test_confidence_and_signal_scores_are_separate_event_fields() -> None:
    event = Base.metadata.tables["events"]
    assert "confidence_score" in event.c
    assert "signal_score" in event.c
    assert event.c.confidence_score is not event.c.signal_score

    created = EventCreate(title="Score separation", confidence_score=80, signal_score=20)
    assert created.confidence_score != created.signal_score


def test_community_signal_is_not_confirmed_fact_schema() -> None:
    signal_table = Base.metadata.tables["community_signals"]
    assert "claim_type" not in signal_table.c
    assert "status" not in signal_table.c
    assert "confidence_score" not in signal_table.c

    signal = CommunitySignalCreate(platform="forum", topic="developer concern")
    assert signal.platform == "forum"

    claim = ClaimCreate(event_id=uuid4(), text="Community discussion exists.", claim_type="community_signal")
    assert claim.status == ClaimStatus.unverified
    assert ClaimType.community_signal != ClaimType.verified_fact


def test_required_indexes_exist() -> None:
    index_names = {index.name for table in Base.metadata.tables.values() for index in table.indexes}
    assert {
        "ix_raw_items_source_id",
        "ix_raw_items_url",
        "ix_raw_items_raw_hash",
        "ix_raw_items_canonical_url",
        "ix_raw_items_content_hash",
        "ix_raw_items_review_status",
        "ix_raw_items_pipeline_run_id",
        "ix_raw_items_published_at",
        "ix_raw_items_source_type",
        "ix_events_status",
        "ix_events_category",
        "ix_events_confidence_score",
        "ix_events_signal_score",
        "ix_events_last_updated_at",
        "ix_claims_event_id",
        "ix_claims_claim_type",
        "ix_claims_status",
        "ix_claims_confidence_score",
        "ix_evidence_claim_id",
        "ix_evidence_source_id",
        "ix_evidence_raw_item_id",
        "ix_evidence_support_type",
        "ix_source_registry_source_id",
        "ix_source_registry_source_type",
        "ix_source_registry_evidence_level",
        "ix_source_relationships_source_id",
        "ix_source_relationships_related_source_id",
        "ix_source_relationships_root_source_id",
        "ix_source_relationships_relationship_type",
        "ix_evidence_independence_groups_claim_id",
        "ix_evidence_independence_groups_root_source_id",
        "ix_evidence_gaps_claim_id",
        "ix_evidence_gaps_gap_type",
        "ix_evidence_gaps_status",
        "ix_source_reliability_ledger_source_id",
        "ix_source_reliability_ledger_domain",
        "ix_pipeline_runs_job_type",
        "ix_pipeline_runs_status",
        "ix_pipeline_runs_started_at",
        "ix_pipeline_step_logs_run_id",
        "ix_pipeline_step_logs_step_name",
        "ix_pipeline_step_logs_status",
    }.issubset(index_names)
