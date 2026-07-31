from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID

from app.models import Claim, RawItem, SourceRelationshipType, SourceType

STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "by",
    "for",
    "from",
    "in",
    "into",
    "is",
    "it",
    "its",
    "new",
    "of",
    "on",
    "or",
    "over",
    "says",
    "the",
    "to",
    "with",
}
COMMUNITY_SOURCE_TYPES = {SourceType.forum, SourceType.social}
OFFICIAL_SOURCE_TYPES = {SourceType.official, SourceType.company, SourceType.government}


@dataclass(slots=True)
class ClusterSubject:
    raw_item: RawItem
    claims: list[Claim] = field(default_factory=list)
    entity_ids: set[UUID] = field(default_factory=set)
    broad_entity_ids: set[UUID] = field(default_factory=set)
    category: str | None = None
    independent_root_source_ids: set[UUID] = field(default_factory=set)

    @property
    def source_id(self) -> UUID:
        return self.raw_item.source_id

    @property
    def happened_at(self) -> datetime | None:
        return self.raw_item.published_at or self.raw_item.fetched_at or self.raw_item.created_at

    @property
    def source_type(self) -> SourceType:
        return self.raw_item.source_type

    @property
    def text(self) -> str:
        return " ".join(part for part in [self.raw_item.title, self.raw_item.snippet, self.raw_item.raw_text] if part)

    @property
    def claim_text(self) -> str:
        return " ".join(claim.text for claim in self.claims)

    @property
    def has_official_source(self) -> bool:
        return self.source_type in OFFICIAL_SOURCE_TYPES

    @property
    def is_community_source(self) -> bool:
        return self.source_type in COMMUNITY_SOURCE_TYPES


@dataclass(slots=True)
class PairScores:
    title_similarity: float
    text_similarity: float
    claim_similarity: float
    entity_overlap: float
    source_diversity: float
    time_proximity: float
    category_match: float
    source_independence: float
    should_cluster: bool
    reasons: list[str]

    @property
    def combined(self) -> float:
        return clamp(
            self.title_similarity * 0.18
            + self.text_similarity * 0.10
            + self.claim_similarity * 0.24
            + self.entity_overlap * 0.18
            + self.source_diversity * 0.10
            + self.time_proximity * 0.10
            + self.category_match * 0.04
            + self.source_independence * 0.06
        )


def clamp(value: float, low: float = 0, high: float = 100) -> float:
    return max(low, min(high, value))


def token_set(text: str | None) -> set[str]:
    if not text:
        return set()
    return {token for token in re.findall(r"[a-z0-9][a-z0-9._-]*", text.lower()) if token not in STOPWORDS and len(token) > 1}


def token_similarity(left: str | None, right: str | None) -> float:
    left_tokens = token_set(left)
    right_tokens = token_set(right)
    if not left_tokens or not right_tokens:
        return 0
    return 100 * len(left_tokens & right_tokens) / len(left_tokens | right_tokens)


def time_proximity_score(left: datetime | None, right: datetime | None) -> float:
    if not left or not right:
        return 45
    delta_days = abs((left - right).total_seconds()) / 86400
    if delta_days <= 2:
        return 100
    if delta_days <= 7:
        return 75
    if delta_days <= 30:
        return 45
    if delta_days <= 90:
        return 15
    return 0


def source_diversity_score(subjects: list[ClusterSubject]) -> float:
    source_ids = {subject.source_id for subject in subjects}
    source_types = {subject.source_type for subject in subjects}
    if not source_ids:
        return 0
    diversity = min(100, len(source_ids) * 25 + max(0, len(source_types) - 1) * 15)
    community_only = all(subject.is_community_source for subject in subjects)
    if community_only:
        diversity = min(diversity, 45)
    return float(diversity)


def source_independence_score(subjects: list[ClusterSubject]) -> float:
    roots = set()
    for subject in subjects:
        roots.update(subject.independent_root_source_ids)
        if not subject.independent_root_source_ids:
            roots.add(subject.source_id)
    if not roots:
        return 0
    if len(roots) >= 3:
        return 100
    if len(roots) == 2:
        return 70
    return 35 if len(subjects) > 1 else 20


def root_source_id(raw_item: RawItem) -> UUID:
    source = raw_item.source
    if not source:
        return raw_item.source_id
    for relationship in source.source_relationships:
        if (
            relationship.relationship_type
            in {
                SourceRelationshipType.derived_from,
                SourceRelationshipType.republished_from,
                SourceRelationshipType.syndicated_from,
                SourceRelationshipType.copies,
                SourceRelationshipType.same_owner,
            }
            and relationship.root_source_id
        ):
            return relationship.root_source_id
    return raw_item.source_id


def pair_scores(left: ClusterSubject, right: ClusterSubject) -> PairScores:
    title = token_similarity(left.raw_item.title, right.raw_item.title)
    text = token_similarity(left.text, right.text)
    claim = token_similarity(left.claim_text, right.claim_text)
    entity_ids = left.entity_ids | right.entity_ids
    shared_entities = left.entity_ids & right.entity_ids
    entity = 0 if not entity_ids else 100 * len(shared_entities) / len(entity_ids)
    diversity = source_diversity_score([left, right])
    independence = source_independence_score([left, right])
    time_score = time_proximity_score(left.happened_at, right.happened_at)
    category = 100 if left.category and right.category and left.category == right.category else 0

    only_broad_shared_entity = bool(shared_entities) and shared_entities <= (left.broad_entity_ids | right.broad_entity_ids) and claim < 35
    distant = time_score == 0
    title_alone = title >= 55 and claim < 25 and entity < 25
    entity_alone = entity >= 55 and claim < 25 and title < 35 and text < 35
    community_official_different_claim = (left.is_community_source != right.is_community_source) and claim < 35 and entity < 45

    reasons: list[str] = []
    if title >= 55:
        reasons.append("title_similarity")
    if text >= 55:
        reasons.append("text_similarity")
    if claim >= 55:
        reasons.append("claim_similarity")
    if entity >= 45:
        reasons.append("entity_overlap")
    if diversity >= 55:
        reasons.append("source_diversity")
    if independence >= 70:
        reasons.append("source_independence")
    if time_score >= 75:
        reasons.append("time_proximity")
    if category:
        reasons.append("category_match")

    should_cluster = False
    if not only_broad_shared_entity and not title_alone and not entity_alone and not community_official_different_claim:
        if distant:
            should_cluster = claim >= 70 and entity >= 45
        elif time_score >= 45:
            should_cluster = (
                claim >= 55
                or (title >= 50 and (claim >= 30 or entity >= 35))
                or (entity >= 55 and claim >= 35)
                or (text >= 60 and (claim >= 30 or entity >= 35))
            )

    return PairScores(
        title_similarity=title,
        text_similarity=text,
        claim_similarity=claim,
        entity_overlap=entity,
        source_diversity=diversity,
        time_proximity=time_score,
        category_match=category,
        source_independence=independence,
        should_cluster=should_cluster,
        reasons=reasons,
    )


def group_subjects(subjects: list[ClusterSubject]) -> list[list[ClusterSubject]]:
    clusters: list[list[ClusterSubject]] = []
    assigned: set[UUID] = set()
    for subject in subjects:
        if subject.raw_item.id in assigned:
            continue
        cluster = [subject]
        assigned.add(subject.raw_item.id)
        changed = True
        while changed:
            changed = False
            for candidate in subjects:
                if candidate.raw_item.id in assigned:
                    continue
                if any(pair_scores(existing, candidate).should_cluster for existing in cluster):
                    cluster.append(candidate)
                    assigned.add(candidate.raw_item.id)
                    changed = True
        clusters.append(cluster)
    return clusters


def cluster_window(subjects: list[ClusterSubject]) -> tuple[datetime | None, datetime | None]:
    dates = [subject.happened_at for subject in subjects if subject.happened_at]
    if not dates:
        return None, None
    return min(dates), max(dates)


def window_too_broad_without_overlap(subjects: list[ClusterSubject], max_days: int = 30) -> bool:
    start, end = cluster_window(subjects)
    if not start or not end or end - start <= timedelta(days=max_days):
        return False
    pairs = [pair_scores(left, right) for index, left in enumerate(subjects) for right in subjects[index + 1 :]]
    return not any(pair.claim_similarity >= 70 and pair.entity_overlap >= 45 for pair in pairs)


def decimal_score(value: float) -> Decimal:
    return Decimal(str(round(clamp(value), 2)))
