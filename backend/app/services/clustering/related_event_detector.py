from sqlalchemy.orm import Session

from app.api.serializers import entity_ref
from app.models import Event
from app.services.clustering.raw_item_clusterer import token_similarity
from app.services.data_origin_guard import claim_lineage_allowed, event_lineage_allowed, evidence_lineage_allowed, raw_item_lineage_allowed


def related_events(db: Session, event: Event, limit: int = 20) -> list[dict]:
    entity_ids = {link.entity_id for link in event.event_entities}
    source_ids = {item.raw_item.source_id for item in event.event_items if item.raw_item and raw_item_lineage_allowed(item.raw_item)}
    source_ids.update(
        evidence.source_id
        for claim in event.claims
        if claim_lineage_allowed(claim)
        for evidence in claim.evidence_items
        if evidence_lineage_allowed(evidence)
    )
    claim_text = " ".join(claim.text for claim in event.claims if claim_lineage_allowed(claim))

    candidates = [candidate for candidate in db.query(Event).filter(Event.id != event.id).all() if event_lineage_allowed(candidate)]
    scored: list[tuple[float, Event, list]] = []
    for candidate in candidates:
        score = 0.0
        candidate_entity_ids = {link.entity_id for link in candidate.event_entities}
        shared_entity_ids = entity_ids & candidate_entity_ids
        if shared_entity_ids:
            score += min(35, len(shared_entity_ids) * 15)

        candidate_sources = {
            item.raw_item.source_id for item in candidate.event_items if item.raw_item and raw_item_lineage_allowed(item.raw_item)
        }
        candidate_sources.update(
            evidence.source_id
            for claim in candidate.claims
            if claim_lineage_allowed(claim)
            for evidence in claim.evidence_items
            if evidence_lineage_allowed(evidence)
        )
        if source_ids & candidate_sources:
            score += 20

        candidate_claim_text = " ".join(claim.text for claim in candidate.claims if claim_lineage_allowed(claim))
        claim_score = token_similarity(claim_text, candidate_claim_text)
        if claim_score >= 35:
            score += min(35, claim_score * 0.35)

        shared_links = [link for link in candidate.event_entities if link.entity_id in shared_entity_ids]
        if (shared_links and score >= 15) or (score >= 25 and (claim_score >= 35 or source_ids & candidate_sources)):
            scored.append((score, candidate, shared_links))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [
        {
            "id": related.id,
            "title": related.title,
            "status": related.status,
            "confidenceScore": float(related.confidence_score),
            "signalScore": float(related.signal_score),
            "sharedEntities": [entity_ref(link.entity, link.role) for link in shared_links],
        }
        for _, related, shared_links in scored[:limit]
    ]
