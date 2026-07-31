from collections import defaultdict
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.orm import Session

from app.api.errors import api_error
from app.api.schemas import (
    EvidenceGapCreateRequest,
    EvidenceGapPatchRequest,
    SourceRegistryPatchRequest,
    SourceRegistryRequest,
    SourceRelationshipCreateRequest,
    SourceReliabilityLedgerCreateRequest,
    SourceUsageEvaluationRequest,
)
from app.api.serializers import (
    evidence_gap_item,
    evidence_independence_group_item,
    number,
    source_registry_item,
    source_relationship_item,
    source_reliability_ledger_item,
)
from app.core.time import utc_now
from app.models import (
    Claim,
    ClaimStatus,
    ClaimType,
    ConflictClassification,
    Event,
    Evidence,
    EvidenceGap,
    EvidenceGapSeverity,
    EvidenceGapStatus,
    EvidenceGapType,
    EvidenceIndependenceGroup,
    EvidenceLevel,
    Source,
    SourceRegistry,
    SourceRelationship,
    SourceRelationshipType,
    SourceReliabilityLedger,
    SourceType,
    SupportType,
    TosRiskLevel,
)

COMMUNITY_SOURCE_TYPES = {SourceType.forum, SourceType.social}
PRIMARY_CONFIRMING_SOURCE_TYPES = {
    SourceType.official,
    SourceType.government,
    SourceType.company,
    SourceType.academic,
    SourceType.github,
    SourceType.database,
}
CONFIRMING_EVIDENCE_LEVELS = {EvidenceLevel.primary, EvidenceLevel.official_statement, EvidenceLevel.primary_record}
SIGNAL_EVIDENCE_LEVELS = {EvidenceLevel.community_signal, EvidenceLevel.social_signal}
SUPPORTING_TYPES = {SupportType.supports, SupportType.primary_evidence, SupportType.secondary_report}
DERIVED_RELATIONSHIP_TYPES = {
    SourceRelationshipType.same_owner,
    SourceRelationshipType.syndicated_from,
    SourceRelationshipType.cites,
    SourceRelationshipType.quotes,
    SourceRelationshipType.copies,
    SourceRelationshipType.derived_from,
    SourceRelationshipType.republished_from,
}


@dataclass(frozen=True)
class PolicyTemplate:
    source_type: SourceType
    allowed_evidence_levels: list[EvidenceLevel]
    can_confirm_facts: bool
    can_generate_signals: bool
    requires_corroboration: bool
    max_claim_status_allowed: ClaimStatus
    confirmation_scopes: list[str]
    notes: str


POLICY_TEMPLATES: dict[SourceType, PolicyTemplate] = {
    SourceType.official: PolicyTemplate(
        SourceType.official,
        [EvidenceLevel.primary, EvidenceLevel.official_statement, EvidenceLevel.primary_record],
        True,
        False,
        False,
        ClaimStatus.confirmed,
        ["own_organization_only", "government_policy_domain"],
        "Official sources may confirm only statements within their authority.",
    ),
    SourceType.government: PolicyTemplate(
        SourceType.government,
        [EvidenceLevel.official_statement, EvidenceLevel.primary_record],
        True,
        False,
        False,
        ClaimStatus.confirmed,
        ["government_policy_domain"],
        "Government sources may confirm policy or regulatory records within their domain.",
    ),
    SourceType.company: PolicyTemplate(
        SourceType.company,
        [EvidenceLevel.primary, EvidenceLevel.official_statement],
        True,
        False,
        False,
        ClaimStatus.confirmed,
        ["own_organization_only"],
        "Company sources may confirm their own releases, statements, and records.",
    ),
    SourceType.academic: PolicyTemplate(
        SourceType.academic,
        [EvidenceLevel.primary_record, EvidenceLevel.expert_analysis],
        True,
        False,
        False,
        ClaimStatus.confirmed,
        ["academic_claims_only"],
        "Academic sources may confirm paper, benchmark, and research claims within scope.",
    ),
    SourceType.github: PolicyTemplate(
        SourceType.github,
        [EvidenceLevel.primary_record],
        True,
        True,
        False,
        ClaimStatus.confirmed,
        ["repository_activity_only"],
        "GitHub records may confirm repository activity, not adoption or market impact.",
    ),
    SourceType.database: PolicyTemplate(
        SourceType.database,
        [EvidenceLevel.primary_record],
        True,
        False,
        False,
        ClaimStatus.confirmed,
        ["dataset_record_only"],
        "Database records may confirm records contained in that dataset.",
    ),
    SourceType.news: PolicyTemplate(
        SourceType.news,
        [EvidenceLevel.independent_report, EvidenceLevel.secondary_report],
        False,
        True,
        True,
        ClaimStatus.supported,
        ["reported_claims_only"],
        "News may support reported claims; confirmed status needs primary or independent corroboration.",
    ),
    SourceType.forum: PolicyTemplate(
        SourceType.forum,
        [EvidenceLevel.community_signal],
        False,
        True,
        True,
        ClaimStatus.unverified,
        ["signal_only"],
        "Forum sources generate signals and cannot directly confirm facts.",
    ),
    SourceType.social: PolicyTemplate(
        SourceType.social,
        [EvidenceLevel.social_signal],
        False,
        True,
        True,
        ClaimStatus.unverified,
        ["signal_only"],
        "Social sources generate signals and cannot directly confirm facts.",
    ),
}


def _source_or_404(db: Session, source_id: UUID) -> Source:
    source = db.get(Source, source_id)
    if source is None:
        raise api_error(404, "SOURCE_NOT_FOUND", "Source was not found.", {"sourceId": str(source_id)})
    return source


def _claim_or_404(db: Session, claim_id: UUID) -> Claim:
    claim = db.get(Claim, claim_id)
    if claim is None:
        raise api_error(404, "CLAIM_NOT_FOUND", "Claim was not found.", {"claimId": str(claim_id)})
    return claim


def _event_or_404(db: Session, event_id: UUID) -> Event:
    event = db.get(Event, event_id)
    if event is None:
        raise api_error(404, "EVENT_NOT_FOUND", "Event was not found.", {"eventId": str(event_id)})
    return event


def _evidence_or_404(db: Session, evidence_id: UUID) -> Evidence:
    evidence = db.get(Evidence, evidence_id)
    if evidence is None:
        raise api_error(404, "EVIDENCE_NOT_FOUND", "Evidence was not found.", {"evidenceId": str(evidence_id)})
    return evidence


def _registry_or_404(db: Session, registry_id: UUID) -> SourceRegistry:
    registry = db.get(SourceRegistry, registry_id)
    if registry is None:
        raise api_error(404, "SOURCE_REGISTRY_NOT_FOUND", "Source registry record was not found.", {"registryId": str(registry_id)})
    return registry


def _registry_for_source(source: Source) -> SourceRegistry | None:
    return source.registry


def _template_item(template: PolicyTemplate) -> dict:
    return {
        "sourceType": template.source_type,
        "allowedEvidenceLevels": template.allowed_evidence_levels,
        "canConfirmFacts": template.can_confirm_facts,
        "canGenerateSignals": template.can_generate_signals,
        "requiresCorroboration": template.requires_corroboration,
        "maxClaimStatusAllowed": template.max_claim_status_allowed,
        "confirmationScopes": template.confirmation_scopes,
        "notes": template.notes,
    }


def _default_registry_values(source: Source) -> dict:
    template = POLICY_TEMPLATES[source.source_type]
    evidence_level = template.allowed_evidence_levels[0]
    return {
        "source_type": source.source_type,
        "evidence_level": evidence_level,
        "domain_expertise": source.domain_expertise,
        "reliability_prior": source.reliability_score,
        "can_confirm_facts": template.can_confirm_facts,
        "can_generate_signals": template.can_generate_signals,
        "requires_corroboration": template.requires_corroboration,
        "max_claim_status_allowed": template.max_claim_status_allowed,
        "confirmation_scope": template.confirmation_scopes[0],
        "ingestion_method": "unknown",
        "tos_risk_level": "unknown",
        "notes": template.notes,
    }


def _validate_registry_policy(source: Source, values: dict) -> None:
    source_type = values.get("source_type", source.source_type)
    can_confirm = values.get("can_confirm_facts", False)
    max_status = values.get("max_claim_status_allowed", ClaimStatus.unverified)
    evidence_level = values.get("evidence_level", EvidenceLevel.unknown)
    tos_risk = values.get("tos_risk_level", TosRiskLevel.unknown)
    if isinstance(tos_risk, str):
        tos_risk = TosRiskLevel(tos_risk)

    if source_type in COMMUNITY_SOURCE_TYPES and (can_confirm or max_status == ClaimStatus.confirmed):
        raise api_error(
            422,
            "INVALID_SOURCE_POLICY",
            "Forum and social sources cannot confirm facts or allow confirmed claim status.",
            {"sourceType": source_type.value},
        )
    if evidence_level in SIGNAL_EVIDENCE_LEVELS and (can_confirm or max_status == ClaimStatus.confirmed):
        raise api_error(
            422,
            "INVALID_SOURCE_POLICY",
            "Community and social signal evidence levels cannot confirm facts.",
            {"evidenceLevel": evidence_level.value},
        )
    if source_type == SourceType.news and max_status == ClaimStatus.confirmed:
        raise api_error(
            422,
            "INVALID_SOURCE_POLICY",
            "News sources cannot directly allow confirmed claim status without primary or independent corroboration.",
            {"sourceType": source_type.value},
        )
    if tos_risk == TosRiskLevel.prohibited:
        values["can_generate_signals"] = False
        values["can_confirm_facts"] = False


def list_source_registry(db: Session, *, limit: int, offset: int) -> dict:
    query = db.query(SourceRegistry)
    total = query.count()
    items = query.order_by(SourceRegistry.created_at.desc()).offset(offset).limit(limit).all()
    return {"items": [source_registry_item(item) for item in items], "limit": limit, "offset": offset, "total": total}


def get_source_registry(db: Session, registry_id: UUID) -> dict:
    return {"registry": source_registry_item(_registry_or_404(db, registry_id))}


def get_registry_for_source(db: Session, source_id: UUID) -> dict:
    source = _source_or_404(db, source_id)
    if source.registry is None:
        raise api_error(404, "SOURCE_REGISTRY_NOT_FOUND", "Source registry record was not found.", {"sourceId": str(source_id)})
    return {"registry": source_registry_item(source.registry)}


def create_registry_for_source(db: Session, source_id: UUID, payload: SourceRegistryRequest) -> dict:
    source = _source_or_404(db, source_id)
    if source.registry is not None:
        raise api_error(409, "SOURCE_REGISTRY_EXISTS", "Source already has a registry record.", {"sourceId": str(source_id)})
    values = {
        "source_id": source.id,
        "source_type": source.source_type,
        "evidence_level": payload.evidenceLevel,
        "domain_expertise": payload.domainExpertise if payload.domainExpertise is not None else source.domain_expertise,
        "reliability_prior": payload.reliabilityPrior,
        "can_confirm_facts": payload.canConfirmFacts,
        "can_generate_signals": payload.canGenerateSignals,
        "requires_corroboration": payload.requiresCorroboration,
        "max_claim_status_allowed": payload.maxClaimStatusAllowed,
        "confirmation_scope": payload.confirmationScope,
        "ingestion_method": payload.ingestionMethod,
        "tos_risk_level": payload.tosRiskLevel,
        "notes": payload.notes,
    }
    _validate_registry_policy(source, values)
    registry = SourceRegistry(**values)
    db.add(registry)
    db.commit()
    db.refresh(registry)
    return {"registry": source_registry_item(registry)}


def update_source_registry(db: Session, registry_id: UUID, payload: SourceRegistryPatchRequest) -> dict:
    registry = _registry_or_404(db, registry_id)
    update_data = payload.model_dump(exclude_unset=True)
    field_map = {
        "evidenceLevel": "evidence_level",
        "domainExpertise": "domain_expertise",
        "reliabilityPrior": "reliability_prior",
        "canConfirmFacts": "can_confirm_facts",
        "canGenerateSignals": "can_generate_signals",
        "requiresCorroboration": "requires_corroboration",
        "maxClaimStatusAllowed": "max_claim_status_allowed",
        "confirmationScope": "confirmation_scope",
        "ingestionMethod": "ingestion_method",
        "tosRiskLevel": "tos_risk_level",
    }
    merged = {
        "source_type": registry.source_type,
        "evidence_level": registry.evidence_level,
        "domain_expertise": registry.domain_expertise,
        "reliability_prior": registry.reliability_prior,
        "can_confirm_facts": registry.can_confirm_facts,
        "can_generate_signals": registry.can_generate_signals,
        "requires_corroboration": registry.requires_corroboration,
        "max_claim_status_allowed": registry.max_claim_status_allowed,
        "confirmation_scope": registry.confirmation_scope,
        "ingestion_method": registry.ingestion_method,
        "tos_risk_level": registry.tos_risk_level,
        "notes": registry.notes,
    }
    for field, value in update_data.items():
        merged[field_map.get(field, field)] = value
    _validate_registry_policy(registry.source, merged)
    for field, value in merged.items():
        setattr(registry, field, value)
    db.commit()
    db.refresh(registry)
    return {"registry": source_registry_item(registry)}


def list_source_usage_policies() -> dict:
    return {"items": [_template_item(template) for template in POLICY_TEMPLATES.values()]}


def get_source_usage_policy(source_type: SourceType) -> dict:
    return {"policy": _template_item(POLICY_TEMPLATES[source_type])}


def _effective_registry(source: Source) -> dict:
    if source.registry is None:
        return _default_registry_values(source)
    return {
        "source_type": source.registry.source_type,
        "evidence_level": source.registry.evidence_level,
        "domain_expertise": source.registry.domain_expertise,
        "reliability_prior": source.registry.reliability_prior,
        "can_confirm_facts": source.registry.can_confirm_facts,
        "can_generate_signals": source.registry.can_generate_signals,
        "requires_corroboration": source.registry.requires_corroboration,
        "max_claim_status_allowed": source.registry.max_claim_status_allowed,
        "confirmation_scope": source.registry.confirmation_scope,
        "ingestion_method": source.registry.ingestion_method,
        "tos_risk_level": source.registry.tos_risk_level,
    }


def _domain_tokens(values: list[str] | None) -> set[str]:
    return {value.lower().replace(" ", "_") for value in values or []}


def _domain_allowed(source: Source, registry: dict, claim_context: dict | None) -> bool:
    context = claim_context or {}
    scope = registry["confirmation_scope"]
    domain = str(context.get("domain") or context.get("claimDomain") or "").lower().replace(" ", "_")
    subject = str(context.get("subject") or context.get("organization") or "").lower()
    expertise = _domain_tokens(registry.get("domain_expertise") or source.domain_expertise)
    if scope in {"none", "signal_only", "reported_claims_only"}:
        return False
    if scope == "own_organization_only":
        return not subject or subject in source.name.lower()
    if scope == "government_policy_domain":
        return "policy" in domain or "regulation" in domain or domain in expertise or "ai_policy" in expertise
    if scope == "academic_claims_only":
        return domain in {"academic", "paper", "research", "benchmark", "technical_benchmark"} or domain in expertise
    if scope == "repository_activity_only":
        return domain in {"repository", "release", "repository_activity", "github"} or domain in expertise
    if scope == "dataset_record_only":
        return domain in {"database", "dataset", "record"} or domain in expertise
    return domain in expertise


def can_source_confirm_claim(source: Source, claim_context: dict | None = None) -> bool:
    registry = _effective_registry(source)
    if registry["tos_risk_level"] == TosRiskLevel.prohibited:
        return False
    if registry["source_type"] in COMMUNITY_SOURCE_TYPES:
        return False
    if registry["evidence_level"] in SIGNAL_EVIDENCE_LEVELS:
        return False
    if not registry["can_confirm_facts"]:
        return False
    if registry["source_type"] not in PRIMARY_CONFIRMING_SOURCE_TYPES:
        return False
    if registry["evidence_level"] not in CONFIRMING_EVIDENCE_LEVELS and registry["source_type"] != SourceType.academic:
        return False
    return _domain_allowed(source, registry, claim_context)


def can_source_generate_signal(source: Source) -> bool:
    registry = _effective_registry(source)
    if registry["tos_risk_level"] == TosRiskLevel.prohibited:
        return False
    return bool(
        registry["can_generate_signals"]
        or registry["source_type"] in {SourceType.news, SourceType.forum, SourceType.social, SourceType.github}
    )


def get_max_claim_status_allowed(source: Source, claim_context: dict | None = None) -> ClaimStatus:
    registry = _effective_registry(source)
    if can_source_confirm_claim(source, claim_context):
        return min_claim_status(registry["max_claim_status_allowed"], ClaimStatus.confirmed)
    if registry["source_type"] == SourceType.news or registry["evidence_level"] in {
        EvidenceLevel.independent_report,
        EvidenceLevel.secondary_report,
        EvidenceLevel.expert_analysis,
    }:
        return min_claim_status(registry["max_claim_status_allowed"], ClaimStatus.supported)
    return min_claim_status(registry["max_claim_status_allowed"], ClaimStatus.unverified)


def min_claim_status(configured: ClaimStatus, cap: ClaimStatus) -> ClaimStatus:
    rank = {
        ClaimStatus.false: 0,
        ClaimStatus.contradicted: 1,
        ClaimStatus.unclear: 2,
        ClaimStatus.unverified: 3,
        ClaimStatus.disputed: 4,
        ClaimStatus.supported: 5,
        ClaimStatus.confirmed: 6,
    }
    return configured if rank[configured] <= rank[cap] else cap


def requires_corroboration(source: Source, claim_context: dict | None = None, evidence: Evidence | None = None) -> bool:
    registry = _effective_registry(source)
    if registry["requires_corroboration"]:
        return True
    if registry["source_type"] in {SourceType.news, SourceType.forum, SourceType.social}:
        return True
    if registry["evidence_level"] in {EvidenceLevel.secondary_report, EvidenceLevel.independent_report, EvidenceLevel.unknown}:
        return True
    if evidence and evidence.support_type in {SupportType.mentions, SupportType.context, SupportType.secondary_report}:
        return True
    return not can_source_confirm_claim(source, claim_context)


def validate_source_usage_for_claim(
    source: Source, claim: Claim | None, evidence: Evidence | None, claim_context: dict | None = None
) -> dict:
    violations: list[str] = []
    notes: list[str] = []
    can_confirm = can_source_confirm_claim(source, claim_context)
    can_signal = can_source_generate_signal(source)
    max_status = get_max_claim_status_allowed(source, claim_context)
    corroboration = requires_corroboration(source, claim_context, evidence)
    registry = _effective_registry(source)

    if registry["tos_risk_level"] == TosRiskLevel.prohibited:
        violations.append("Source has prohibited terms-of-service risk and must not be ingested.")
    if claim and claim.status == ClaimStatus.confirmed and not can_confirm:
        violations.append("Source cannot confirm this claim within its authority and domain scope.")
    if claim and claim.claim_type == ClaimType.community_signal and claim.status == ClaimStatus.confirmed:
        violations.append("Community signal claims cannot be configured or treated as confirmed facts.")
    if (
        evidence
        and evidence.support_type == SupportType.mentions
        and claim
        and claim.status in {ClaimStatus.confirmed, ClaimStatus.supported}
    ):
        violations.append("Evidence classified as mentions cannot be treated as support.")
    if corroboration:
        notes.append("Corroboration is required before upgrading claim status.")
    if can_signal and not can_confirm:
        notes.append("Source may contribute signal without increasing confidence as confirmation.")

    return {
        "canConfirmClaim": can_confirm,
        "canGenerateSignal": can_signal,
        "maxClaimStatusAllowed": max_status,
        "requiresCorroboration": corroboration,
        "allowed": not violations,
        "violations": violations,
        "notes": notes,
    }


def evaluate_source_usage(db: Session, payload: SourceUsageEvaluationRequest) -> dict:
    source = _source_or_404(db, payload.sourceId)
    claim = _claim_or_404(db, payload.claimId) if payload.claimId else None
    evidence = _evidence_or_404(db, payload.evidenceId) if payload.evidenceId else None
    result = validate_source_usage_for_claim(source, claim, evidence, payload.claimContext)
    return {
        "sourceId": source.id,
        "claimId": claim.id if claim else None,
        "evidenceId": evidence.id if evidence else None,
        **result,
    }


def list_source_relationships(db: Session, source_id: UUID) -> dict:
    _source_or_404(db, source_id)
    items = db.query(SourceRelationship).filter(SourceRelationship.source_id == source_id).all()
    return {"sourceId": source_id, "items": [source_relationship_item(item) for item in items]}


def create_source_relationship(db: Session, payload: SourceRelationshipCreateRequest) -> dict:
    _source_or_404(db, payload.sourceId)
    _source_or_404(db, payload.relatedSourceId)
    if payload.rootSourceId is not None:
        _source_or_404(db, payload.rootSourceId)
    relationship = SourceRelationship(
        source_id=payload.sourceId,
        related_source_id=payload.relatedSourceId,
        relationship_type=payload.relationshipType,
        root_source_id=payload.rootSourceId,
        confidence_score=payload.confidenceScore,
        notes=payload.notes,
    )
    db.add(relationship)
    db.flush()
    affected_claim_ids = [
        claim_id for (claim_id,) in (db.query(Evidence.claim_id).filter(Evidence.source_id == payload.sourceId).distinct().all())
    ]
    db.commit()
    for claim_id in affected_claim_ids:
        recompute_claim_independence(db, claim_id)
    db.refresh(relationship)
    return {"relationship": source_relationship_item(relationship)}


def _relationship_for_source(db: Session, source_id: UUID) -> SourceRelationship | None:
    return (
        db.query(SourceRelationship)
        .filter(SourceRelationship.source_id == source_id)
        .order_by(SourceRelationship.updated_at.desc())
        .first()
    )


def _root_for_source(db: Session, source_id: UUID) -> tuple[UUID, bool, str | None]:
    relationship = _relationship_for_source(db, source_id)
    if relationship is None or relationship.relationship_type == SourceRelationshipType.independent:
        return source_id, True, None
    if relationship.relationship_type == SourceRelationshipType.unknown:
        return (
            relationship.root_source_id or source_id,
            False,
            "Unknown relationship is not counted as independent high-confidence support.",
        )
    if relationship.relationship_type in DERIVED_RELATIONSHIP_TYPES:
        return relationship.root_source_id or relationship.related_source_id, False, f"Source is {relationship.relationship_type.value}."
    return source_id, False, "Source independence could not be established."


def recompute_claim_independence(db: Session, claim_id: UUID) -> dict:
    claim = _claim_or_404(db, claim_id)
    db.query(EvidenceIndependenceGroup).filter(EvidenceIndependenceGroup.claim_id == claim_id).delete()

    grouped: dict[UUID, dict] = {}
    for evidence in claim.evidence_items:
        root_id, independent, note = _root_for_source(db, evidence.source_id)
        bucket = grouped.setdefault(
            root_id,
            {
                "evidence_ids": [],
                "independent_source_ids": set(),
                "derived_source_ids": set(),
                "notes": set(),
            },
        )
        bucket["evidence_ids"].append(str(evidence.id))
        if independent:
            bucket["independent_source_ids"].add(evidence.source_id)
        else:
            bucket["derived_source_ids"].add(evidence.source_id)
        if note:
            bucket["notes"].add(note)

    for root_id, bucket in grouped.items():
        independent_count = 1 if bucket["independent_source_ids"] else 0
        derived_count = len(bucket["derived_source_ids"])
        db.add(
            EvidenceIndependenceGroup(
                claim_id=claim_id,
                root_source_id=root_id,
                evidence_ids=bucket["evidence_ids"],
                independent_source_count=independent_count,
                derived_source_count=derived_count,
                notes=" ".join(sorted(bucket["notes"])) or None,
            )
        )
    db.commit()
    return get_claim_independence(db, claim_id)


def get_claim_independence(db: Session, claim_id: UUID) -> dict:
    _claim_or_404(db, claim_id)
    groups = db.query(EvidenceIndependenceGroup).filter(EvidenceIndependenceGroup.claim_id == claim_id).all()
    return {
        "claimId": claim_id,
        "independentSourceCount": sum(group.independent_source_count for group in groups),
        "derivedSourceCount": sum(group.derived_source_count for group in groups),
        "groups": [evidence_independence_group_item(group) for group in groups],
    }


def list_evidence_gaps(db: Session, claim_id: UUID) -> dict:
    _claim_or_404(db, claim_id)
    items = db.query(EvidenceGap).filter(EvidenceGap.claim_id == claim_id).order_by(EvidenceGap.created_at.asc()).all()
    return {"claimId": claim_id, "items": [evidence_gap_item(item) for item in items]}


def create_evidence_gap(db: Session, claim_id: UUID, payload: EvidenceGapCreateRequest) -> dict:
    _claim_or_404(db, claim_id)
    gap = EvidenceGap(
        claim_id=claim_id,
        gap_type=payload.gapType,
        description=payload.description,
        required_source_type=payload.requiredSourceType,
        required_evidence_level=payload.requiredEvidenceLevel,
        severity=payload.severity,
    )
    db.add(gap)
    db.commit()
    db.refresh(gap)
    return {"gap": evidence_gap_item(gap)}


def update_evidence_gap(db: Session, gap_id: UUID, payload: EvidenceGapPatchRequest) -> dict:
    gap = db.get(EvidenceGap, gap_id)
    if gap is None:
        raise api_error(404, "EVIDENCE_GAP_NOT_FOUND", "Evidence gap was not found.", {"gapId": str(gap_id)})
    update_data = payload.model_dump(exclude_unset=True)
    field_map = {"resolutionNotes": "resolution_notes"}
    for field, value in update_data.items():
        setattr(gap, field_map.get(field, field), value)
    if payload.status == EvidenceGapStatus.resolved and gap.resolved_at is None:
        gap.resolved_at = utc_now()
    db.commit()
    db.refresh(gap)
    return {"gap": evidence_gap_item(gap)}


def create_required_gaps_for_claim(db: Session, claim_id: UUID) -> list[EvidenceGap]:
    claim = _claim_or_404(db, claim_id)
    existing = {gap.gap_type for gap in claim.evidence_gaps if gap.status == EvidenceGapStatus.open}
    support_types = {evidence.support_type for evidence in claim.evidence_items}
    source_types = {evidence.source.source_type for evidence in claim.evidence_items}
    gaps: list[EvidenceGap] = []
    if claim.claim_type == ClaimType.community_signal and SourceType.official not in source_types:
        gaps.append(
            EvidenceGap(
                claim_id=claim_id,
                gap_type=EvidenceGapType.missing_official_confirmation,
                description="Community signal lacks official confirmation.",
                required_source_type=SourceType.official,
                required_evidence_level=EvidenceLevel.official_statement,
                severity=EvidenceGapSeverity.blocking,
            )
        )
    if support_types and support_types <= {SupportType.secondary_report}:
        gaps.append(
            EvidenceGap(
                claim_id=claim_id,
                gap_type=EvidenceGapType.missing_primary_source,
                description="Claim is supported only by secondary reports and needs primary evidence.",
                required_evidence_level=EvidenceLevel.primary,
                severity=EvidenceGapSeverity.high,
            )
        )
    if not any(evidence.support_type == SupportType.contradicts for evidence in claim.evidence_items):
        gaps.append(
            EvidenceGap(
                claim_id=claim_id,
                gap_type=EvidenceGapType.missing_contradiction_check,
                description="No contradiction check evidence is present for this claim.",
                severity=EvidenceGapSeverity.medium,
            )
        )
    new_gaps = [gap for gap in gaps if gap.gap_type not in existing]
    db.add_all(new_gaps)
    db.commit()
    return new_gaps


def list_reliability_ledger(db: Session, source_id: UUID) -> dict:
    _source_or_404(db, source_id)
    items = (
        db.query(SourceReliabilityLedger)
        .filter(SourceReliabilityLedger.source_id == source_id)
        .order_by(SourceReliabilityLedger.created_at.asc())
        .all()
    )
    return {"sourceId": source_id, "items": [source_reliability_ledger_item(item) for item in items]}


def create_reliability_ledger_entry(db: Session, source_id: UUID, payload: SourceReliabilityLedgerCreateRequest) -> dict:
    _source_or_404(db, source_id)
    entry = SourceReliabilityLedger(
        source_id=source_id,
        domain=payload.domain,
        historical_accuracy=payload.historicalAccuracy,
        correction_rate=payload.correctionRate,
        primary_source_citation_rate=payload.primarySourceCitationRate,
        contradiction_rate=payload.contradictionRate,
        signal_usefulness=payload.signalUsefulness,
        sample_size=payload.sampleSize,
        confidence_interval=payload.confidenceInterval,
        last_evaluated_at=payload.lastEvaluatedAt,
        notes=payload.notes,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return {"ledgerEntry": source_reliability_ledger_item(entry)}


def reliability_summary(db: Session, source_id: UUID) -> dict:
    source = _source_or_404(db, source_id)
    entries = db.query(SourceReliabilityLedger).filter(SourceReliabilityLedger.source_id == source_id).all()
    domains: dict[str, dict] = {}
    for entry in entries:
        current = domains.setdefault(
            entry.domain,
            {
                "entryCount": 0,
                "sampleSize": 0,
                "historicalAccuracy": 0.0,
                "correctionRate": 0.0,
                "primarySourceCitationRate": 0.0,
                "contradictionRate": 0.0,
                "signalUsefulness": 0.0,
            },
        )
        current["entryCount"] += 1
        current["sampleSize"] += entry.sample_size
        current["historicalAccuracy"] += number(entry.historical_accuracy)
        current["correctionRate"] += number(entry.correction_rate)
        current["primarySourceCitationRate"] += number(entry.primary_source_citation_rate)
        current["contradictionRate"] += number(entry.contradiction_rate)
        current["signalUsefulness"] += number(entry.signal_usefulness)
    for summary in domains.values():
        count = summary["entryCount"] or 1
        for key in ["historicalAccuracy", "correctionRate", "primarySourceCitationRate", "contradictionRate", "signalUsefulness"]:
            summary[key] = round(summary[key] / count, 2)
    return {"sourceId": source_id, "domains": domains, "currentReliabilityScore": number(source.reliability_score)}


def _group_sources_for_event(db: Session, evidence_items: list[Evidence]) -> dict[str, dict]:
    groups: dict[str, dict] = {}
    for evidence in evidence_items:
        root_id, independent, note = _root_for_source(db, evidence.source_id)
        group_id = str(root_id)
        source = evidence.source
        group = groups.setdefault(
            group_id,
            {
                "groupId": group_id,
                "rootSourceId": root_id,
                "sourceIds": [],
                "sourceNames": [],
                "sourceTypes": [],
                "independent": independent,
                "notes": set(),
            },
        )
        if source.id not in group["sourceIds"]:
            group["sourceIds"].append(source.id)
            group["sourceNames"].append(source.name)
            group["sourceTypes"].append(source.source_type)
        group["independent"] = bool(group["independent"] and independent)
        if note:
            group["notes"].add(note)
    return groups


def _classification_for(support_types: set[SupportType]) -> ConflictClassification:
    if SupportType.contradicts in support_types:
        return ConflictClassification.contradicts
    if support_types & {SupportType.supports, SupportType.primary_evidence, SupportType.secondary_report}:
        return ConflictClassification.supports
    if SupportType.mentions in support_types:
        return ConflictClassification.mentions
    if SupportType.context in support_types:
        return ConflictClassification.context
    return ConflictClassification.no_evidence


def source_conflict_matrix(db: Session, event_id: UUID) -> dict:
    event = _event_or_404(db, event_id)
    claims = list(event.claims)
    evidence_items = [evidence for claim in claims for evidence in claim.evidence_items]
    groups = _group_sources_for_event(db, evidence_items)

    matrix = []
    evidence_by_claim_group: dict[tuple[UUID, str], list[Evidence]] = defaultdict(list)
    for evidence in evidence_items:
        root_id, _, _ = _root_for_source(db, evidence.source_id)
        evidence_by_claim_group[(evidence.claim_id, str(root_id))].append(evidence)

    for claim in claims:
        for group_id, group in groups.items():
            cell_evidence = evidence_by_claim_group.get((claim.id, group_id), [])
            support_types = {evidence.support_type for evidence in cell_evidence}
            classification = _classification_for(support_types)
            note = "No evidence from this source group."
            if classification == ConflictClassification.mentions:
                note = "Evidence mentions the claim but does not support it."
            elif classification == ConflictClassification.contradicts:
                note = "Contradiction evidence is present and must remain visible."
            elif classification == ConflictClassification.supports:
                note = "Supporting evidence is present."
            elif classification == ConflictClassification.context:
                note = "Context evidence is present without direct support."
            if not group["independent"]:
                note = f"{note} Source group is not independently confirmed."
            matrix.append(
                {
                    "claimId": claim.id,
                    "sourceGroupId": group_id,
                    "classification": classification,
                    "evidenceIds": [evidence.id for evidence in cell_evidence],
                    "supportTypes": list(support_types),
                    "notes": note,
                }
            )

    return {
        "eventId": event_id,
        "claims": [
            {
                "claimId": claim.id,
                "text": claim.text,
                "claimType": claim.claim_type,
                "status": claim.status,
                "confidenceScore": number(claim.confidence_score),
            }
            for claim in claims
        ],
        "sourceGroups": [
            {
                "groupId": group["groupId"],
                "rootSourceId": group["rootSourceId"],
                "sourceIds": group["sourceIds"],
                "sourceNames": group["sourceNames"],
                "sourceTypes": group["sourceTypes"],
                "independent": group["independent"],
            }
            for group in groups.values()
        ],
        "matrix": matrix,
    }
