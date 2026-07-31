"""Mark legacy development seed records as seed-origin data.

This script does not insert development data. It only reclassifies existing
`[DEV SEED]` records that may have been created before the `data_origin`
column existed.
"""

from pathlib import Path
from sys import path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
path.insert(0, str(BACKEND))

from app.db.session import SessionLocal
from app.models import (
    Claim,
    CommunitySignal,
    DataOrigin,
    Entity,
    Event,
    Evidence,
    RawItem,
    TimelineItem,
)


def mark_dev_data(db) -> dict[str, int]:
    counts = {
        "rawItems": 0,
        "events": 0,
        "claims": 0,
        "evidence": 0,
        "entities": 0,
        "communitySignals": 0,
        "timelineItems": 0,
    }

    dev_raw_items = db.query(RawItem).filter(RawItem.title.like("[DEV SEED]%")).all()
    for item in dev_raw_items:
        item.data_origin = DataOrigin.seed
        item.ingestion_metadata = {
            **(item.ingestion_metadata or {}),
            "dataOrigin": DataOrigin.seed.value,
            "seed": True,
            "fixture": True,
        }
    counts["rawItems"] = len(dev_raw_items)
    dev_raw_item_ids = [item.id for item in dev_raw_items]

    dev_events = db.query(Event).filter(Event.title.like("[DEV SEED]%")).all()
    for item in dev_events:
        item.data_origin = DataOrigin.seed
    counts["events"] = len(dev_events)
    dev_event_ids = [item.id for item in dev_events]

    dev_entities = db.query(Entity).filter(Entity.name.like("[DEV SEED]%")).all()
    for item in dev_entities:
        item.data_origin = DataOrigin.seed
    counts["entities"] = len(dev_entities)

    if dev_event_ids:
        dev_claims = db.query(Claim).filter(Claim.event_id.in_(dev_event_ids)).all()
        for item in dev_claims:
            item.data_origin = DataOrigin.seed
        counts["claims"] = len(dev_claims)

        dev_signals = (
            db.query(CommunitySignal)
            .filter(CommunitySignal.event_id.in_(dev_event_ids))
            .all()
        )
        for item in dev_signals:
            item.data_origin = DataOrigin.seed
        counts["communitySignals"] = len(dev_signals)

        dev_timeline_items = (
            db.query(TimelineItem)
            .filter(TimelineItem.event_id.in_(dev_event_ids))
            .all()
        )
        for item in dev_timeline_items:
            item.data_origin = DataOrigin.seed
        counts["timelineItems"] = len(dev_timeline_items)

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
        dev_evidence = evidence_query.all()
        for item in dev_evidence:
            item.data_origin = DataOrigin.seed
        counts["evidence"] = len(dev_evidence)

    return counts


def main() -> None:
    db = SessionLocal()
    try:
        counts = mark_dev_data(db)
        db.commit()
        print(f"Marked legacy development data as seed: {counts}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
