from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.enums import DataOrigin


class EntityBase(BaseModel):
    name: str
    entity_type: str
    description: str | None = None
    aliases: list[str] | None = None
    data_origin: DataOrigin = DataOrigin.manual


class EntityCreate(EntityBase):
    pass


class EntityRead(EntityBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    updated_at: datetime
