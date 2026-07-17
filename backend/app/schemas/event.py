from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.enums import DataOrigin, EventStatus


class EventBase(BaseModel):
    title: str
    summary: str | None = None
    category: str | None = None
    status: EventStatus = EventStatus.developing
    importance_score: Decimal = Decimal("0")
    confidence_score: Decimal = Decimal("0")
    signal_score: Decimal = Decimal("0")
    first_seen_at: datetime | None = None
    last_updated_at: datetime | None = None
    data_origin: DataOrigin = DataOrigin.manual


class EventCreate(EventBase):
    pass


class EventRead(EventBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    updated_at: datetime
