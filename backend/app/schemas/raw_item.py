from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.enums import DataOrigin, SourceType


class RawItemBase(BaseModel):
    source_id: UUID
    url: str
    title: str
    snippet: str | None = None
    raw_text: str | None = None
    author: str | None = None
    published_at: datetime | None = None
    language: str = "en"
    raw_hash: str | None = None
    source_type: SourceType
    data_origin: DataOrigin = DataOrigin.manual


class RawItemCreate(RawItemBase):
    pass


class RawItemRead(RawItemBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    fetched_at: datetime
    created_at: datetime
