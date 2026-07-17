from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.enums import DataOrigin


class TimelineItemBase(BaseModel):
    event_id: UUID
    happened_at: datetime | None = None
    description: str
    source_id: UUID | None = None
    raw_item_id: UUID | None = None
    claim_id: UUID | None = None
    evidence_id: UUID | None = None
    confidence_score: Decimal = Decimal("0")
    data_origin: DataOrigin = DataOrigin.manual


class TimelineItemCreate(TimelineItemBase):
    pass


class TimelineItemRead(TimelineItemBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
