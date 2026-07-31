from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta

from sqlalchemy.orm import Session

from app.models import Event, EventCandidate, SourceType, SupportType
from app.services.clustering.raw_item_clusterer import COMMUNITY_SOURCE_TYPES, pair_scores, window_too_broad_without_overlap


@dataclass(slots=True)
class MergeGuardResult:
    allowed: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def evaluate_candidate_subjects(subjects) -> MergeGuardResult:
    errors: list[str] = []
    warnings: list[str] = []
    if not subjects:
        errors.append("Candidate has no clustered items.")
        return MergeGuardResult(False, errors, warnings)

    pairs = [pair_scores(left, right) for index, left in enumerate(subjects) for right in subjects[index + 1 :]]
    if any(not pair.should_cluster for pair in pairs):
        errors.append("At least one candidate item pair failed clustering guardrails.")
    if window_too_broad_without_overlap(subjects):
        errors.append("Candidate time window is too broad without strong claim and entity overlap.")

    for pair in pairs:
        if pair.entity_overlap >= 45 and pair.claim_similarity < 25 and pair.title_similarity < 35:
            errors.append("Shared broad entity is not enough to merge unrelated claims.")
        if pair.source_independence < 45 and pair.source_diversity >= 45:
            warnings.append("Source diversity is limited by source independence/root-source data.")

    source_types = {subject.source_type for subject in subjects}
    if source_types & COMMUNITY_SOURCE_TYPES and source_types - COMMUNITY_SOURCE_TYPES:
        if all(pair.claim_similarity < 35 for pair in pairs):
            errors.append("Community signal and official/media item describe different claims.")

    return MergeGuardResult(not errors, list(dict.fromkeys(errors)), list(dict.fromkeys(warnings)))


def evaluate_candidate_merge_into_event(db: Session, candidate: EventCandidate, event: Event) -> MergeGuardResult:
    errors: list[str] = []
    warnings: list[str] = []
    candidate_claims = [item.claim for item in candidate.items if item.claim]
    event_claims = list(event.claims)
    if candidate.time_window_start and candidate.time_window_end:
        if candidate.time_window_end - candidate.time_window_start > timedelta(days=30) and float(candidate.claim_overlap_score or 0) < 60:
            errors.append("Candidate time window is too broad for merge into an existing event.")

    if candidate_claims and event_claims:
        candidate_text = " ".join(claim.text for claim in candidate_claims)
        event_text = " ".join(claim.text for claim in event_claims)
        from app.services.clustering.raw_item_clusterer import token_similarity

        claim_similarity = token_similarity(candidate_text, event_text)
        candidate_entities = {link.entity_id for claim in candidate_claims for link in claim.claim_entities}
        event_entities = {link.entity_id for claim in event_claims for link in claim.claim_entities}
        candidate_broad = {
            link.entity_id
            for claim in candidate_claims
            for link in claim.claim_entities
            if link.entity and link.entity.entity_type in {"company", "organization", "source", "topic"}
        }
        event_broad = {
            link.entity_id
            for claim in event_claims
            for link in claim.claim_entities
            if link.entity and link.entity.entity_type in {"company", "organization", "source", "topic"}
        }
        shared_entities = candidate_entities & event_entities
        if claim_similarity < 25:
            errors.append("Candidate claims do not overlap the target event claims.")
        if shared_entities and shared_entities <= (candidate_broad | event_broad) and claim_similarity < 45:
            errors.append("Broad shared entity is not enough to merge unrelated events.")

    candidate_sources = {item.raw_item.source_id for item in candidate.items if item.raw_item}
    event_sources = {item.raw_item.source_id for item in event.event_items if item.raw_item}
    event_sources.update(evidence.source_id for claim in event.claims for evidence in claim.evidence_items)
    if event_sources and candidate_sources and not (candidate_sources & event_sources):
        warnings.append("Candidate has no evidence source overlap with the target event.")

    has_community = any(item.raw_item.source_type in COMMUNITY_SOURCE_TYPES for item in candidate.items if item.raw_item)
    has_official_fact = any(
        evidence.source
        and evidence.source.source_type in {SourceType.official, SourceType.company, SourceType.government}
        and evidence.support_type in {SupportType.primary_evidence, SupportType.supports}
        for claim in event.claims
        for evidence in claim.evidence_items
    )
    if has_community and has_official_fact and candidate_claims and event_claims:
        from app.services.clustering.raw_item_clusterer import token_similarity

        if token_similarity(" ".join(claim.text for claim in candidate_claims), " ".join(claim.text for claim in event_claims)) < 35:
            errors.append("Community signal describes a different claim than the target official fact.")

    return MergeGuardResult(not errors, list(dict.fromkeys(errors)), list(dict.fromkeys(warnings)))
