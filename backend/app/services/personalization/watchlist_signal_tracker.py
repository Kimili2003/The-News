from uuid import UUID

from sqlalchemy.orm import Session

from app.api.serializers import event_list_item
from app.models import Event
from app.models.enums import EventStatus, WatchlistMatchedObjectType
from app.services import events_service
from app.services.data_origin_guard import event_lineage_allowed
from app.services.personalization.watchlist_matcher import event_ids_for_watchlist, reasons_for_object


def rising_signals_for_watchlist(db: Session, watchlist_id: UUID, *, min_signal: float = 60) -> list[dict]:
    event_ids = event_ids_for_watchlist(db, watchlist_id)
    if not event_ids:
        return []
    events = (
        db.query(Event)
        .filter(
            Event.id.in_(event_ids),
            Event.signal_score >= min_signal,
            Event.status.in_([EventStatus.weak_signal, EventStatus.reported, EventStatus.developing]),
        )
        .all()
    )
    items = []
    for event in events:
        if not event_lineage_allowed(event):
            continue
        payload = event_list_item(event, *events_service._event_counts(event))
        payload["matchReasons"] = reasons_for_object(db, watchlist_id, WatchlistMatchedObjectType.event, event.id)
        payload["warning"] = "High signal does not mean confirmed."
        items.append(payload)
    return sorted(items, key=lambda item: item["signalScore"], reverse=True)


def list_watchlist_signals(db: Session, watchlist_id: UUID) -> dict:
    return {"items": rising_signals_for_watchlist(db, watchlist_id)}
