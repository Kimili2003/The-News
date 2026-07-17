from decimal import Decimal

from sqlalchemy import ForeignKey, Numeric, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base


class EventItem(Base):
    __tablename__ = "event_items"

    event_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("events.id"), primary_key=True)
    raw_item_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("raw_items.id"), primary_key=True)
    relevance_score: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))

    event = relationship("Event", back_populates="event_items")
    raw_item = relationship("RawItem", back_populates="event_items")


class EventEntity(Base):
    __tablename__ = "event_entities"

    event_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("events.id"), primary_key=True)
    entity_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("entities.id"), primary_key=True)
    role: Mapped[str | None] = mapped_column(Text)

    event = relationship("Event", back_populates="event_entities")
    entity = relationship("Entity", back_populates="event_entities")


class ClaimEntity(Base):
    __tablename__ = "claim_entities"

    claim_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("claims.id"), primary_key=True)
    entity_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("entities.id"), primary_key=True)
    role: Mapped[str | None] = mapped_column(Text)

    claim = relationship("Claim", back_populates="claim_entities")
    entity = relationship("Entity", back_populates="claim_entities")
