from decimal import Decimal

from uuid import UUID

from app.models import (
    Claim,
    ClusteringRun,
    ClusteringRunStep,
    Entity,
    Event,
    EventCandidate,
    EventCandidateItem,
    Evidence,
    EvidenceGap,
    EvidenceIndependenceGroup,
    ExtractionReviewItem,
    ExtractionRun,
    ExtractionRunStep,
    GraphBuildRun,
    PipelineRun,
    PipelineStepLog,
    QueryPlan,
    RawItem,
    ScoreExplanation,
    ScoringRun,
    ScoringRunStep,
    Source,
    SourcePlan,
    SourceRegistry,
    SourceRelationship,
    SourceReliabilityLedger,
    TimelineItem,
    TopicGraphView,
    TopicRun,
    IntelligenceReport,
)
from app.models.enums import SourceType
from app.services.scoring.scoring_audit_logger import STATUS_ALIASES, STEP_STATUS_ALIASES


def number(value: Decimal | int | float | None) -> float:
    if value is None:
        return 0.0
    return float(value)


def source_type_counts() -> dict[str, int]:
    return {source_type.value: 0 for source_type in SourceType}


def entity_ref(entity: Entity, role: str | None = None) -> dict:
    return {
        "id": entity.id,
        "name": entity.name,
        "entityType": entity.entity_type,
        "role": role,
    }


def source_brief(source: Source) -> dict:
    return {
        "id": source.id,
        "name": source.name,
        "sourceType": source.source_type,
        "reliabilityScore": number(source.reliability_score),
    }


def source_item(source: Source) -> dict:
    return {
        **source_brief(source),
        "url": source.url,
        "domainExpertise": source.domain_expertise,
        "createdAt": source.created_at,
        "updatedAt": source.updated_at,
    }


def claim_item(claim: Claim) -> dict:
    return {
        "id": claim.id,
        "eventId": claim.event_id,
        "text": claim.text,
        "claimType": claim.claim_type,
        "status": claim.status,
        "confidenceScore": number(claim.confidence_score),
        "evidenceCount": claim.evidence_count,
        "contradictionCount": claim.contradiction_count,
        "createdAt": claim.created_at,
        "updatedAt": claim.updated_at,
    }


def evidence_item(evidence: Evidence) -> dict:
    return {
        "id": evidence.id,
        "claimId": evidence.claim_id,
        "sourceId": evidence.source_id,
        "rawItemId": evidence.raw_item_id,
        "url": evidence.url,
        "evidenceText": evidence.evidence_text,
        "supportType": evidence.support_type,
        "sourceReliabilityScore": number(evidence.source_reliability_score),
        "extractedAt": evidence.extracted_at,
        "source": source_brief(evidence.source),
    }


def timeline_item(item: TimelineItem) -> dict:
    return {
        "id": item.id,
        "eventId": item.event_id,
        "happenedAt": item.happened_at,
        "description": item.description,
        "sourceId": item.source_id,
        "rawItemId": item.raw_item_id,
        "claimId": item.claim_id,
        "evidenceId": item.evidence_id,
        "confidenceScore": number(item.confidence_score),
        "timelineType": item.timeline_type,
        "createdAt": item.created_at,
    }


def event_list_item(event: Event, claim_count: int, evidence_count: int, source_count: int, disputed_claim_count: int) -> dict:
    return {
        "id": event.id,
        "title": event.title,
        "summary": event.summary,
        "category": event.category,
        "status": event.status,
        "importanceScore": number(event.importance_score),
        "confidenceScore": number(event.confidence_score),
        "signalScore": number(event.signal_score),
        "firstSeenAt": event.first_seen_at,
        "lastUpdatedAt": event.last_updated_at,
        "claimCount": claim_count,
        "evidenceCount": evidence_count,
        "sourceCount": source_count,
        "disputedClaimCount": disputed_claim_count,
    }


def source_registry_item(registry: SourceRegistry) -> dict:
    return {
        "id": registry.id,
        "sourceId": registry.source_id,
        "sourceType": registry.source_type,
        "evidenceLevel": registry.evidence_level,
        "domainExpertise": registry.domain_expertise,
        "reliabilityPrior": number(registry.reliability_prior),
        "canConfirmFacts": registry.can_confirm_facts,
        "canGenerateSignals": registry.can_generate_signals,
        "requiresCorroboration": registry.requires_corroboration,
        "maxClaimStatusAllowed": registry.max_claim_status_allowed,
        "confirmationScope": registry.confirmation_scope,
        "ingestionMethod": registry.ingestion_method,
        "tosRiskLevel": registry.tos_risk_level,
        "notes": registry.notes,
        "createdAt": registry.created_at,
        "updatedAt": registry.updated_at,
    }


def source_relationship_item(relationship: SourceRelationship) -> dict:
    return {
        "id": relationship.id,
        "sourceId": relationship.source_id,
        "relatedSourceId": relationship.related_source_id,
        "relationshipType": relationship.relationship_type,
        "rootSourceId": relationship.root_source_id,
        "confidenceScore": number(relationship.confidence_score),
        "notes": relationship.notes,
        "createdAt": relationship.created_at,
        "updatedAt": relationship.updated_at,
    }


def _uuid_list(values: list[str | UUID]) -> list[UUID]:
    return [value if isinstance(value, UUID) else UUID(value) for value in values]


def evidence_independence_group_item(group: EvidenceIndependenceGroup) -> dict:
    return {
        "id": group.id,
        "claimId": group.claim_id,
        "rootSourceId": group.root_source_id,
        "evidenceIds": _uuid_list(group.evidence_ids),
        "independentSourceCount": group.independent_source_count,
        "derivedSourceCount": group.derived_source_count,
        "notes": group.notes,
        "createdAt": group.created_at,
        "updatedAt": group.updated_at,
    }


def evidence_gap_item(gap: EvidenceGap) -> dict:
    return {
        "id": gap.id,
        "claimId": gap.claim_id,
        "gapType": gap.gap_type,
        "description": gap.description,
        "requiredSourceType": gap.required_source_type,
        "requiredEvidenceLevel": gap.required_evidence_level,
        "severity": gap.severity,
        "status": gap.status,
        "createdAt": gap.created_at,
        "resolvedAt": gap.resolved_at,
        "resolutionNotes": gap.resolution_notes,
    }


def source_reliability_ledger_item(entry: SourceReliabilityLedger) -> dict:
    return {
        "id": entry.id,
        "sourceId": entry.source_id,
        "domain": entry.domain,
        "historicalAccuracy": number(entry.historical_accuracy),
        "correctionRate": number(entry.correction_rate),
        "primarySourceCitationRate": number(entry.primary_source_citation_rate),
        "contradictionRate": number(entry.contradiction_rate),
        "signalUsefulness": number(entry.signal_usefulness),
        "sampleSize": entry.sample_size,
        "confidenceInterval": number(entry.confidence_interval),
        "lastEvaluatedAt": entry.last_evaluated_at,
        "notes": entry.notes,
        "createdAt": entry.created_at,
        "updatedAt": entry.updated_at,
    }


def query_plan_item(plan: QueryPlan) -> dict:
    metadata = plan.plan_metadata or {}
    return {
        "id": plan.id,
        "topicRunId": plan.topic_run_id,
        "topic": plan.original_query,
        "normalizedTopic": plan.normalized_query,
        "expandedQueries": plan.expanded_queries or [],
        "requiredSourceTypes": metadata.get("requiredSourceTypes", []),
        "excludedTerms": metadata.get("excludedTerms", []),
        "strategy": metadata.get("strategy", {}),
        "createdAt": plan.created_at,
    }


def source_plan_item(plan: SourcePlan) -> dict:
    detail = (plan.plan_metadata or {}).get("sourcePlan") or {}
    return {
        "id": plan.id,
        "topicRunId": plan.topic_run_id,
        "sourceId": detail.get("sourceId"),
        "sourceName": detail.get("sourceName", "Source plan"),
        "decision": detail.get("decision", "allowed" if plan.allowed_source_ids else "skipped"),
        "reason": detail.get("reason", "planned"),
        "canConfirmFacts": detail.get("canConfirmFacts", False),
        "canGenerateSignal": detail.get("canGenerateSignal", False),
        "ingestionMethod": detail.get("ingestionMethod"),
        "tosRiskLevel": detail.get("tosRiskLevel"),
        "registryPolicy": detail.get("registryPolicy"),
        "usagePolicy": detail.get("usagePolicy"),
        "createdAt": plan.created_at,
    }


def source_plan_items(plan: SourcePlan | None) -> list[dict]:
    if plan is None:
        return []
    details = (plan.plan_metadata or {}).get("sourcePlans")
    if not details:
        return [source_plan_item(plan)]
    return [
        {
            "id": plan.id,
            "topicRunId": plan.topic_run_id,
            "sourceId": detail.get("sourceId"),
            "sourceName": detail.get("sourceName", "Source plan"),
            "decision": detail.get("decision", "skipped"),
            "reason": detail.get("reason", "planned"),
            "canConfirmFacts": detail.get("canConfirmFacts", False),
            "canGenerateSignal": detail.get("canGenerateSignal", False),
            "ingestionMethod": detail.get("ingestionMethod"),
            "tosRiskLevel": detail.get("tosRiskLevel"),
            "registryPolicy": detail.get("registryPolicy"),
            "usagePolicy": detail.get("usagePolicy"),
            "createdAt": plan.created_at,
        }
        for detail in details
    ]


def intelligence_report_item(report: IntelligenceReport) -> dict:
    metadata = report.report_metadata or {}
    sections = metadata.get("sections") or [
        {"title": "Structured findings", "items": report.confirmed_findings or []},
        {"title": "Reported claims", "items": report.reported_claims or []},
        {"title": "Community signals", "items": report.community_signals or []},
        {"title": "Disputed points", "items": report.disputed_points or []},
        {"title": "Evidence gaps", "items": report.evidence_gaps or []},
        {"title": "Source policy exclusions", "items": metadata.get("sourcePolicyExclusions", [])},
    ]
    return {
        "id": report.id,
        "topicRunId": report.topic_run_id,
        "title": report.title,
        "summary": report.executive_summary,
        "sections": sections,
        "citations": report.citations or [],
        "limitations": report.limitations or [],
        "generatedAt": report.created_at,
        "createdAt": report.created_at,
    }


def topic_graph_view_item(view: TopicGraphView) -> dict:
    layout = view.layout_json or {}
    return {
        "id": view.id,
        "topicRunId": view.topic_run_id,
        "summary": layout.get("summary", {}),
        "nodes": view.nodes_json or [],
        "edges": view.edges_json or [],
        "limitations": layout.get("limitations", []),
        "createdAt": view.created_at,
    }


def topic_run_item(run: TopicRun, *, include_details: bool = True) -> dict:
    metadata = run.topic_metadata or {}
    return {
        "id": run.id,
        "topic": run.topic,
        "normalizedTopic": run.normalized_topic,
        "status": run.status,
        "startedAt": run.started_at,
        "finishedAt": run.finished_at,
        "parameters": metadata.get("parameters"),
        "limitations": metadata.get("limitations", []),
        "errorMessage": run.error_message,
        "createdAt": run.created_at,
        "updatedAt": run.updated_at,
        "queryPlan": query_plan_item(run.query_plan) if include_details and run.query_plan else None,
        "sourcePlans": source_plan_items(run.source_plan) if include_details else [],
        "report": intelligence_report_item(run.report) if include_details and run.report else None,
        "graphView": topic_graph_view_item(run.graph_view) if include_details and run.graph_view else None,
    }


def raw_item_item(item: RawItem) -> dict:
    ingestion_metadata = item.ingestion_metadata or {}
    return {
        "id": item.id,
        "sourceId": item.source_id,
        "sourceType": item.source_type,
        "url": item.url,
        "canonicalUrl": item.canonical_url,
        "title": item.title,
        "snippet": item.snippet,
        "rawText": item.raw_text,
        "author": item.author,
        "publishedAt": item.published_at,
        "fetchedAt": item.fetched_at,
        "language": item.language,
        "rawHash": item.raw_hash,
        "contentHash": item.content_hash,
        "reviewStatus": item.review_status,
        "dataOrigin": item.data_origin,
        "reviewedAt": item.reviewed_at,
        "reviewNotes": item.review_notes,
        "ignoredAt": item.ignored_at,
        "duplicateOfRawItemId": item.duplicate_of_raw_item_id,
        "pipelineRunId": item.pipeline_run_id,
        "ingestionMetadata": item.ingestion_metadata,
        "adminMetadata": {
            "dataOrigin": item.data_origin.value,
            "isSeedOrFixture": item.data_origin.value in {"seed", "fixture"},
            "sourceCanConfirmFacts": ingestion_metadata.get("sourceCanConfirmFacts"),
            "sourceCanGenerateSignals": ingestion_metadata.get("sourceCanGenerateSignals"),
            "classificationBoundary": ingestion_metadata.get("classificationBoundary"),
            "duplicateCandidateCount": len(ingestion_metadata.get("duplicateCandidates") or []),
        },
        "createdAt": item.created_at,
        "source": source_brief(item.source),
    }


def pipeline_step_log_item(step: PipelineStepLog) -> dict:
    return {
        "id": step.id,
        "runId": step.run_id,
        "stepName": step.step_name,
        "status": step.status,
        "sourceId": step.source_id,
        "inputCount": step.input_count,
        "outputCount": step.output_count,
        "errorCount": step.error_count,
        "message": step.message,
        "details": step.details,
        "startedAt": step.started_at,
        "finishedAt": step.finished_at,
        "createdAt": step.created_at,
    }


def pipeline_run_item(run: PipelineRun) -> dict:
    steps = sorted(run.steps, key=lambda step: step.created_at)
    return {
        "id": run.id,
        "jobType": run.job_type,
        "status": run.status,
        "startedAt": run.started_at,
        "finishedAt": run.finished_at,
        "sourceCount": run.source_count,
        "fetchedCount": run.fetched_count,
        "insertedCount": run.inserted_count,
        "duplicateCount": run.duplicate_count,
        "skippedCount": run.skipped_count,
        "failedCount": run.failed_count,
        "errorMessage": run.error_message,
        "parameters": run.parameters,
        "createdAt": run.created_at,
        "steps": [pipeline_step_log_item(step) for step in steps],
    }


def extraction_run_step_item(step: ExtractionRunStep) -> dict:
    return {
        "id": step.id,
        "runId": step.run_id,
        "extractionRunId": step.run_id,
        "stepName": step.step_name,
        "status": step.status,
        "inputCount": step.input_count,
        "outputCount": step.output_count,
        "errorCount": step.error_count,
        "itemsProcessed": step.output_count,
        "message": step.message,
        "errorMessage": step.message if step.error_count else None,
        "details": step.details,
        "metadata": step.details,
        "startedAt": step.started_at,
        "finishedAt": step.finished_at,
        "createdAt": step.created_at,
    }


def scoring_run_step_item(step: ScoringRunStep) -> dict:
    return {
        "id": step.id,
        "scoringRunId": step.scoring_run_id,
        "stepName": step.step_name,
        "status": step.status,
        "statusAlias": STEP_STATUS_ALIASES.get(step.status, step.status.value),
        "startedAt": step.started_at,
        "finishedAt": step.finished_at,
        "itemsProcessed": step.items_processed,
        "errorMessage": step.error_message,
        "metadata": step.step_metadata,
        "createdAt": step.created_at,
    }


def scoring_run_item(run: ScoringRun) -> dict:
    steps = sorted(run.steps, key=lambda step: step.created_at)
    return {
        "id": run.id,
        "targetType": run.target_type,
        "targetId": run.target_id,
        "status": run.status,
        "statusAlias": STATUS_ALIASES.get(run.status, run.status.value),
        "startedAt": run.started_at,
        "finishedAt": run.finished_at,
        "claimsScored": run.claims_scored,
        "eventsUpdated": run.events_updated,
        "errorMessage": run.error_message,
        "metadata": run.scoring_metadata,
        "createdAt": run.created_at,
        "steps": [scoring_run_step_item(step) for step in steps],
    }


def event_candidate_item(item: EventCandidateItem) -> dict:
    return {
        "id": item.id,
        "eventCandidateId": item.event_candidate_id,
        "rawItemId": item.raw_item_id,
        "claimId": item.claim_id,
        "relevanceScore": number(item.relevance_score),
        "reason": item.reason,
        "createdAt": item.created_at,
        "rawItem": raw_item_item(item.raw_item) if item.raw_item else None,
        "claim": claim_item(item.claim) if item.claim else None,
    }


def event_candidate_item_payload(candidate: EventCandidate, include_items: bool = True) -> dict:
    return {
        "id": candidate.id,
        "title": candidate.title,
        "summary": candidate.summary,
        "status": candidate.status,
        "clusterConfidence": number(candidate.cluster_confidence),
        "candidateReason": candidate.candidate_reason,
        "sourceDiversityScore": number(candidate.source_diversity_score),
        "entityOverlapScore": number(candidate.entity_overlap_score),
        "claimOverlapScore": number(candidate.claim_overlap_score),
        "timeWindowStart": candidate.time_window_start,
        "timeWindowEnd": candidate.time_window_end,
        "reviewStatus": candidate.review_status,
        "metadata": candidate.candidate_metadata,
        "createdAt": candidate.created_at,
        "updatedAt": candidate.updated_at,
        "items": [event_candidate_item(item) for item in candidate.items] if include_items else [],
    }


def clustering_run_step_item(step: ClusteringRunStep) -> dict:
    return {
        "id": step.id,
        "clusteringRunId": step.clustering_run_id,
        "stepName": step.step_name,
        "status": step.status,
        "statusAlias": STEP_STATUS_ALIASES.get(step.status, step.status.value),
        "startedAt": step.started_at,
        "finishedAt": step.finished_at,
        "itemsProcessed": step.items_processed,
        "errorMessage": step.error_message,
        "metadata": step.step_metadata,
        "createdAt": step.created_at,
    }


def clustering_run_item(run: ClusteringRun) -> dict:
    steps = sorted(run.steps, key=lambda step: step.created_at)
    return {
        "id": run.id,
        "status": run.status,
        "statusAlias": STATUS_ALIASES.get(run.status, run.status.value),
        "startedAt": run.started_at,
        "finishedAt": run.finished_at,
        "rawItemsProcessed": run.raw_items_processed,
        "claimsProcessed": run.claims_processed,
        "candidatesCreated": run.candidates_created,
        "errorMessage": run.error_message,
        "metadata": run.clustering_metadata,
        "createdAt": run.created_at,
        "steps": [clustering_run_step_item(step) for step in steps],
    }


def graph_build_run_item(run: GraphBuildRun) -> dict:
    return {
        "id": run.id,
        "status": run.status,
        "startedAt": run.started_at,
        "finishedAt": run.finished_at,
        "nodesCreated": run.nodes_created,
        "edgesCreated": run.edges_created,
        "errorMessage": run.error_message,
        "metadata": run.build_metadata,
        "createdAt": run.created_at,
    }


def score_payload(explanation: ScoreExplanation) -> dict:
    confidence_score = number(explanation.confidence_score)
    signal_score = number(explanation.signal_score)
    return {
        "id": explanation.id,
        "targetType": explanation.target_type,
        "targetId": explanation.target_id,
        "claimId": explanation.target_id if explanation.target_type == "claim" else None,
        "eventId": explanation.target_id if explanation.target_type == "event" else None,
        "confidenceScore": confidence_score,
        "confidenceBand": _score_band(confidence_score),
        "signalScore": signal_score,
        "signalBand": _score_band(signal_score),
        "status": explanation.status,
        "components": explanation.components_json,
        "reasons": explanation.reasons_json,
        "limitations": explanation.limitations_json,
        "evidenceGaps": explanation.evidence_gaps_json,
        "createdAt": explanation.created_at,
    }


def _score_band(score: float) -> str:
    if score >= 85:
        return "high"
    if score >= 65:
        return "medium_high"
    if score >= 45:
        return "medium"
    if score >= 25:
        return "low"
    return "very_low"


def extraction_review_item(review_item: ExtractionReviewItem) -> dict:
    return {
        "id": review_item.id,
        "runId": review_item.run_id,
        "extractionRunId": review_item.run_id,
        "rawItemId": review_item.raw_item_id,
        "reviewType": review_item.review_type,
        "status": review_item.status,
        "payload": review_item.payload,
        "proposedPayload": review_item.payload,
        "validationErrors": review_item.validation_errors,
        "reviewerNotes": review_item.reviewer_notes,
        "approvedAt": review_item.approved_at,
        "rejectedAt": review_item.rejected_at,
        "revisedAt": review_item.revised_at,
        "reviewedAt": review_item.approved_at or review_item.rejected_at or review_item.revised_at,
        "entityId": review_item.entity_id,
        "claimId": review_item.claim_id,
        "evidenceId": review_item.evidence_id,
        "evidenceGapId": review_item.evidence_gap_id,
        "metadata": review_item.extraction_metadata,
        "createdAt": review_item.created_at,
    }


def extraction_run_item(run: ExtractionRun, include_review_items: bool = True) -> dict:
    steps = sorted(run.steps, key=lambda step: step.created_at)
    review_items = sorted(run.review_items, key=lambda item: item.created_at) if include_review_items else []
    metadata = run.extraction_metadata or {}
    return {
        "id": run.id,
        "rawItemId": run.raw_item_id,
        "status": run.status,
        "providerName": run.provider_name,
        "modelName": run.model_name,
        "startedAt": run.started_at,
        "finishedAt": run.finished_at,
        "inputCount": run.input_count,
        "outputCount": run.output_count,
        "errorCount": run.error_count,
        "entitiesExtracted": metadata.get("entities_extracted", 0),
        "claimsExtracted": metadata.get("claims_extracted", 0),
        "evidenceItemsExtracted": metadata.get("evidence_items_extracted", 0),
        "contradictionsDetected": metadata.get("contradictions_detected", 0),
        "rejectedItems": metadata.get("rejected_items", 0),
        "errorMessage": run.error_message,
        "metadata": metadata,
        "createdAt": run.created_at,
        "steps": [extraction_run_step_item(step) for step in steps],
        "reviewItems": [extraction_review_item(item) for item in review_items],
    }
