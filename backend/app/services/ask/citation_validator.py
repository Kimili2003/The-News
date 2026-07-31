import re
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.models import Evidence, GraphNodeType, SupportType
from app.services.ask.ask_schemas import Citation
from app.services.ask.metadata_filter_builder import source_policy_allows_support


@dataclass(frozen=True)
class CitationValidation:
    evidence: Evidence
    usage_type: str
    valid: bool
    notes: list[str]
    citation: Citation | None


def validate_citations(db: Session, context: dict) -> list[CitationValidation]:
    validations: list[CitationValidation] = []
    for usage_type, items in context["retrievedEvidenceObjects"].items():
        for item in items:
            evidence = item["evidence"]
            path = item["path"]
            valid, notes = _validate_one(db, evidence, usage_type, path)
            citation = _citation(evidence, notes) if valid else None
            validations.append(CitationValidation(evidence=evidence, usage_type=usage_type, valid=valid, notes=notes, citation=citation))
    return validations


def _validate_one(db: Session, evidence: Evidence, usage_type: str, path: dict) -> tuple[bool, list[str]]:
    notes = []
    if not _path_contains(path, GraphNodeType.evidence, evidence.id):
        notes.append("Evidence is not in the retrieved graph path.")
    if not _path_contains(path, GraphNodeType.source, evidence.source_id):
        notes.append("Evidence source is not connected in the retrieved graph path.")
    if usage_type == "supporting" and evidence.support_type not in {SupportType.supports, SupportType.primary_evidence}:
        notes.append("Evidence support type is not valid support.")
    if usage_type in {"mentions_only", "context"}:
        notes.append("Mentions/context evidence cannot be used as support.")
    if usage_type == "contradicting" and evidence.support_type != SupportType.contradicts:
        notes.append("Evidence support type is not a contradiction.")
    if usage_type == "supporting":
        allowed, policy_note = source_policy_allows_support(db, evidence)
        if not allowed:
            notes.append(policy_note or "Source policy disallows support.")
        elif policy_note:
            notes.append(policy_note)
    elif usage_type == "contradicting" and evidence.source.registry and not evidence.source.registry.can_confirm_facts:
        notes.append("Source policy does not allow this contradiction to establish facts.")
    if not _grounds_claim(evidence):
        notes.append("Evidence text does not ground the claim text closely enough.")
    hard_failures = [
        "not in the retrieved graph path",
        "not connected in the retrieved graph path",
        "not valid support",
        "cannot be used as support",
        "not a contradiction",
        "disallows",
        "does not allow",
        "fewer than two independent",
        "does not ground",
    ]
    return not any(any(fragment in note for fragment in hard_failures) for note in notes), notes


def _path_contains(path: dict, node_type: GraphNodeType, ref_id) -> bool:
    return any(node["nodeType"] == node_type and str(node["refId"]) == str(ref_id) for node in path.get("nodes", []))


def _grounds_claim(evidence: Evidence) -> bool:
    text = (evidence.evidence_text or "").lower()
    claim = (evidence.claim.text or "").lower()
    if not text or not claim:
        return False
    if claim in text or text in claim:
        return True
    claim_tokens = _tokens(claim)
    text_tokens = _tokens(text)
    if not claim_tokens:
        return False
    overlap = claim_tokens & text_tokens
    return len(overlap) >= min(2, len(claim_tokens))


def _tokens(value: str) -> set[str]:
    stop = {"the", "a", "an", "is", "are", "was", "were", "this", "that", "with", "and", "or", "to", "of", "in", "for", "new"}
    return {token for token in re.findall(r"[a-z0-9]+", value.lower()) if len(token) > 2 and token not in stop}


def _citation(evidence: Evidence, notes: list[str]) -> Citation:
    return Citation(
        evidenceId=evidence.id,
        claimId=evidence.claim_id,
        sourceId=evidence.source_id,
        sourceName=evidence.source.name,
        supportType=evidence.support_type.value,
        quote=evidence.evidence_text,
        url=evidence.url,
        validationNotes=notes,
    )
