from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.enums import ClaimStatus, ClaimType, DataOrigin


class ClaimBase(BaseModel):
    event_id: UUID
    text: str
    claim_type: ClaimType
    status: ClaimStatus = ClaimStatus.unverified
    confidence_score: Decimal = Decimal("0")
    evidence_count: int = 0
    contradiction_count: int = 0
    data_origin: DataOrigin = DataOrigin.manual


class ClaimCreate(ClaimBase):
    pass


class ClaimRead(ClaimBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    updated_at: datetime
