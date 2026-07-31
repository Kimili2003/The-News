from enum import StrEnum


class SourceType(StrEnum):
    official = "official"
    government = "government"
    company = "company"
    academic = "academic"
    news = "news"
    forum = "forum"
    social = "social"
    github = "github"
    database = "database"


class EventStatus(StrEnum):
    weak_signal = "weak_signal"
    reported = "reported"
    confirmed = "confirmed"
    disputed = "disputed"
    debunked = "debunked"
    resolved = "resolved"
    developing = "developing"


class ClaimType(StrEnum):
    verified_fact = "verified_fact"
    reported_claim = "reported_claim"
    community_signal = "community_signal"
    opinion = "opinion"
    inference = "inference"
    prediction = "prediction"
    disputed_claim = "disputed_claim"


class ClaimStatus(StrEnum):
    confirmed = "confirmed"
    supported = "supported"
    unverified = "unverified"
    disputed = "disputed"
    contradicted = "contradicted"
    false = "false"
    unclear = "unclear"


class SupportType(StrEnum):
    supports = "supports"
    contradicts = "contradicts"
    mentions = "mentions"
    context = "context"
    primary_evidence = "primary_evidence"
    secondary_report = "secondary_report"


class CommunityPlatform(StrEnum):
    hackernews = "hackernews"
    reddit = "reddit"
    github = "github"
    x = "x"
    forum = "forum"


class Sentiment(StrEnum):
    positive = "positive"
    negative = "negative"
    mixed = "mixed"
    neutral = "neutral"


class WatchlistTargetType(StrEnum):
    entity = "entity"
    company = "company"
    person = "person"
    policy = "policy"
    topic = "topic"
    source = "source"
    technology = "technology"
    paper = "paper"
    lab = "lab"
    region = "region"
    product = "product"
    model = "model"
    repo = "repo"
    organization = "organization"


class WatchlistMatchMode(StrEnum):
    exact = "exact"
    alias = "alias"
    semantic = "semantic"
    source = "source"
    entity_graph = "entity_graph"
    topic_keyword = "topic_keyword"


class WatchlistMatchedObjectType(StrEnum):
    event = "event"
    claim = "claim"
    evidence = "evidence"
    entity = "entity"
    source = "source"


class EvidenceLevel(StrEnum):
    primary = "primary"
    official_statement = "official_statement"
    primary_record = "primary_record"
    independent_report = "independent_report"
    secondary_report = "secondary_report"
    expert_analysis = "expert_analysis"
    community_signal = "community_signal"
    social_signal = "social_signal"
    unknown = "unknown"


class IngestionMethod(StrEnum):
    rss = "rss"
    api = "api"
    manual = "manual"
    webhook = "webhook"
    scraper_allowed = "scraper_allowed"
    scraper_restricted = "scraper_restricted"
    dataset = "dataset"
    unknown = "unknown"


class TosRiskLevel(StrEnum):
    low = "low"
    medium = "medium"
    high = "high"
    prohibited = "prohibited"
    unknown = "unknown"


class DataOrigin(StrEnum):
    seed = "seed"
    fixture = "fixture"
    manual = "manual"
    real_ingestion = "real_ingestion"
    real_extraction = "real_extraction"
    review_approved = "review_approved"
    imported = "imported"


class SourceRelationshipType(StrEnum):
    independent = "independent"
    same_owner = "same_owner"
    syndicated_from = "syndicated_from"
    cites = "cites"
    quotes = "quotes"
    copies = "copies"
    derived_from = "derived_from"
    republished_from = "republished_from"
    unknown = "unknown"


class EvidenceGapType(StrEnum):
    missing_official_confirmation = "missing_official_confirmation"
    missing_independent_report = "missing_independent_report"
    missing_primary_source = "missing_primary_source"
    missing_technical_benchmark = "missing_technical_benchmark"
    missing_contradiction_check = "missing_contradiction_check"
    missing_source_independence = "missing_source_independence"
    missing_domain_expert_analysis = "missing_domain_expert_analysis"
    insufficient_direct_evidence = "insufficient_direct_evidence"
    only_community_signal = "only_community_signal"
    only_secondary_reports = "only_secondary_reports"


class EvidenceGapSeverity(StrEnum):
    low = "low"
    medium = "medium"
    high = "high"
    blocking = "blocking"


class EvidenceGapStatus(StrEnum):
    open = "open"
    resolved = "resolved"
    waived = "waived"


class ConflictClassification(StrEnum):
    supports = "supports"
    contradicts = "contradicts"
    mentions = "mentions"
    context = "context"
    no_evidence = "no_evidence"


class RawItemReviewStatus(StrEnum):
    pending = "pending"
    reviewed = "reviewed"
    ignored = "ignored"
    event_candidate_created = "event_candidate_created"
    attached_to_event = "attached_to_event"


class PipelineRunStatus(StrEnum):
    queued = "queued"
    running = "running"
    succeeded = "succeeded"
    failed = "failed"
    partial = "partial"


class PipelineStepStatus(StrEnum):
    pending = "pending"
    running = "running"
    succeeded = "succeeded"
    failed = "failed"
    skipped = "skipped"


class PipelineJobType(StrEnum):
    fetch_sources = "fetch_sources"


class TopicRunStatus(StrEnum):
    pending = "pending"
    planning = "planning"
    discovering_sources = "discovering_sources"
    ingesting = "ingesting"
    extracting = "extracting"
    scoring = "scoring"
    clustering = "clustering"
    building_graph = "building_graph"
    generating_report = "generating_report"
    evaluating = "evaluating"
    needs_review = "needs_review"
    completed = "completed"
    failed = "failed"
    cancelled = "cancelled"
    partial_success = "partial_success"


class ExtractionReviewType(StrEnum):
    entity = "entity"
    claim = "claim"
    evidence_link = "evidence_link"
    contradiction = "contradiction"
    evidence_gap = "evidence_gap"


class ExtractionReviewStatus(StrEnum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"
    needs_revision = "needs_revision"
    auto_approved = "auto_approved"


class EventCandidateReviewStatus(StrEnum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"
    needs_revision = "needs_revision"
    merged = "merged"


class GraphNodeType(StrEnum):
    event = "event"
    claim = "claim"
    evidence = "evidence"
    source = "source"
    entity = "entity"
    timeline_item = "timeline_item"
    community_signal = "community_signal"
    evidence_gap = "evidence_gap"
    source_registry = "source_registry"
    source_group = "source_group"


class GraphEdgeType(StrEnum):
    claim_belongs_to_event = "claim_belongs_to_event"
    claim_supported_by_evidence = "claim_supported_by_evidence"
    claim_contradicted_by_evidence = "claim_contradicted_by_evidence"
    claim_mentioned_by_evidence = "claim_mentioned_by_evidence"
    claim_contextualized_by_evidence = "claim_contextualized_by_evidence"
    evidence_from_source = "evidence_from_source"
    evidence_from_raw_item = "evidence_from_raw_item"
    event_involves_entity = "event_involves_entity"
    claim_mentions_entity = "claim_mentions_entity"
    event_has_timeline_item = "event_has_timeline_item"
    event_has_community_signal = "event_has_community_signal"
    claim_has_evidence_gap = "claim_has_evidence_gap"
    source_derived_from_source = "source_derived_from_source"
    source_independent_of_source = "source_independent_of_source"
    source_has_registry = "source_has_registry"
    event_related_to_event = "event_related_to_event"
    event_has_claim = "event_has_claim"


class GraphRetrievalQueryType(StrEnum):
    claim_support_check = "claim_support_check"
    contradiction_check = "contradiction_check"
    source_comparison = "source_comparison"
    related_event_lookup = "related_event_lookup"
    entity_event_history = "entity_event_history"
    evidence_gap_explanation = "evidence_gap_explanation"
    community_signal_trace = "community_signal_trace"


class EvaluationSampleType(StrEnum):
    event_clustering = "event_clustering"
    claim_extraction = "claim_extraction"
    evidence_linking = "evidence_linking"
    citation_correctness = "citation_correctness"
    ask_answer = "ask_answer"
    graph_retrieval = "graph_retrieval"
    confidence_scoring = "confidence_scoring"
    signal_scoring = "signal_scoring"
    source_policy = "source_policy"
    contradiction_detection = "contradiction_detection"


class EvaluationTargetType(StrEnum):
    event = "event"
    claim = "claim"
    evidence = "evidence"
    ask_run = "ask_run"
    graph_trace = "graph_trace"
    source = "source"
    pipeline_run = "pipeline_run"


class EvaluationSampleStatus(StrEnum):
    pending = "pending"
    reviewed = "reviewed"
    failed = "failed"
    passed = "passed"
    needs_fix = "needs_fix"
    ignored = "ignored"


class EvaluationEvaluatorType(StrEnum):
    automated = "automated"
    manual = "manual"
    hybrid = "hybrid"


class QAFindingSeverity(StrEnum):
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class QAFindingCategory(StrEnum):
    fake_implementation = "fake_implementation"
    unsupported_claim = "unsupported_claim"
    invalid_citation = "invalid_citation"
    source_policy_violation = "source_policy_violation"
    community_signal_as_fact = "community_signal_as_fact"
    confidence_signal_mix = "confidence_signal_mix"
    graph_path_invalid = "graph_path_invalid"
    ask_hallucination = "ask_hallucination"
    missing_test = "missing_test"
    api_contract_mismatch = "api_contract_mismatch"
    frontend_misrepresentation = "frontend_misrepresentation"
    scoring_error = "scoring_error"
    evidence_gap_hidden = "evidence_gap_hidden"
    contradiction_hidden = "contradiction_hidden"


class QAFindingStatus(StrEnum):
    open = "open"
    resolved = "resolved"
    ignored = "ignored"
