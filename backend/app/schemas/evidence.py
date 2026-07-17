from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.enums import DataOrigin, SupportType


class EvidenceBase(BaseModel):
    claim_id: UUID
    source_id: UUID
    raw_item_id: UUID | None = None
    url: str | None = None
    evidence_text: str | None = None
    support_type: SupportType
    source_reliability_score: Decimal = Decimal("50")
    data_origin: DataOrigin = DataOrigin.manual


class EvidenceCreate(EvidenceBase):
    pass


class EvidenceRead(EvidenceBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    extracted_at: datetime
    created_at: datetime
