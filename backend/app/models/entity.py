from typing import TYPE_CHECKING

from sqlalchemy import JSON, Enum, Index, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import DataOrigin

if TYPE_CHECKING:
    from app.models.associations import ClaimEntity, EventEntity


class Entity(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "entities"
    __table_args__ = (
        Index("ix_entities_name", "name"),
        Index("ix_entities_entity_type", "entity_type"),
        Index("ix_entities_data_origin", "data_origin"),
    )

    name: Mapped[str] = mapped_column(Text, nullable=False)
    entity_type: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    aliases: Mapped[list[str] | None] = mapped_column(JSON)
    data_origin: Mapped[DataOrigin] = mapped_column(
        Enum(DataOrigin, name="data_origin", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=DataOrigin.manual,
        server_default=DataOrigin.manual.value,
    )

    event_entities: Mapped[list["EventEntity"]] = relationship(back_populates="entity", cascade="all, delete-orphan")
    claim_entities: Mapped[list["ClaimEntity"]] = relationship(back_populates="entity", cascade="all, delete-orphan")
