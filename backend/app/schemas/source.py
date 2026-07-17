from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.enums import SourceType


class SourceBase(BaseModel):
    name: str
    url: str | None = None
    source_type: SourceType
    reliability_score: Decimal = Decimal("50")
    domain_expertise: list[str] | None = None
    description: str | None = None
    political_bias: str | None = None
    country: str | None = None
    language: str | None = None
    terms_url: str | None = None


class SourceCreate(SourceBase):
    pass


class SourceRead(SourceBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    updated_at: datetime

