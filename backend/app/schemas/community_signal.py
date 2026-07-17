from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.enums import CommunityPlatform, DataOrigin, Sentiment


class CommunitySignalBase(BaseModel):
    event_id: UUID | None = None
    source_id: UUID | None = None
    platform: CommunityPlatform
    topic: str
    volume_score: Decimal = Decimal("0")
    sentiment: Sentiment = Sentiment.neutral
    credibility_score: Decimal = Decimal("0")
    first_seen_at: datetime | None = None
    last_seen_at: datetime | None = None
    data_origin: DataOrigin = DataOrigin.manual


class CommunitySignalCreate(CommunitySignalBase):
    pass


class CommunitySignalRead(CommunitySignalBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
