from datetime import datetime

from sqlalchemy.orm import Session

from app.models import Event, TimelineItem


def log_lifecycle_transition(db: Session, event: Event, previous_status, result) -> TimelineItem:
    item = TimelineItem(
        event_id=event.id,
        happened_at=datetime.utcnow(),
        description=f"Lifecycle status changed from {previous_status.value} to {result.status.value}.",
        confidence_score=event.confidence_score,
        timeline_type="status_change",
        data_origin=event.data_origin,
    )
    db.add(item)
    db.flush()
    return item
