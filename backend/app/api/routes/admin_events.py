from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.schemas import EventLifecycleResponse, EventTimelineResponse
from app.api.serializers import timeline_item
from app.services import events_service
from app.services.timeline.lifecycle_status_calculator import calculate_lifecycle_status, recompute_lifecycle
from app.services.timeline.timeline_builder import rebuild_event_timeline

router = APIRouter(prefix="/admin/events", tags=["admin-events"])


@router.post("/{event_id}/rebuild-timeline", response_model=EventTimelineResponse)
def rebuild_timeline(event_id: UUID, db: Session = Depends(get_db)) -> dict:
    event = events_service._event_or_404(db, event_id)
    items = rebuild_event_timeline(db, event)
    db.commit()
    return {"eventId": event_id, "items": [timeline_item(item) for item in items]}


@router.post("/{event_id}/recompute-lifecycle", response_model=EventLifecycleResponse)
def recompute_event_lifecycle(event_id: UUID, db: Session = Depends(get_db)) -> dict:
    event = events_service._event_or_404(db, event_id)
    result = recompute_lifecycle(db, event)
    db.commit()
    return {"eventId": event_id, "status": result.status, "reasons": result.reasons, "limitations": result.limitations}
