from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.enums import WatchlistTargetType


class WatchlistBase(BaseModel):
    user_id: UUID
    name: str
    description: str | None = None


class WatchlistCreate(WatchlistBase):
    pass


class WatchlistRead(WatchlistBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    updated_at: datetime


class WatchlistItemBase(BaseModel):
    watchlist_id: UUID
    target_type: WatchlistTargetType
    target_value: str
    entity_id: UUID | None = None
    event_id: UUID | None = None
    source_id: UUID | None = None


class WatchlistItemCreate(WatchlistItemBase):
    pass


class WatchlistItemRead(WatchlistItemBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime

