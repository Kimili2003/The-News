from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, Index, Numeric, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import DataOrigin, EventStatus

if TYPE_CHECKING:
    from app.models.associations import EventEntity, EventItem
    from app.models.claim import Claim
    from app.models.community_signal import CommunitySignal
    from app.models.timeline_item import TimelineItem


class Event(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "events"
    __table_args__ = (
        Index("ix_events_status", "status"),
        Index("ix_events_category", "category"),
        Index("ix_events_confidence_score", "confidence_score"),
        Index("ix_events_signal_score", "signal_score"),
        Index("ix_events_last_updated_at", "last_updated_at"),
        Index("ix_events_data_origin", "data_origin"),
    )

    title: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[EventStatus] = mapped_column(
        Enum(EventStatus, name="event_status", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=EventStatus.developing,
        server_default=EventStatus.developing.value,
    )
    importance_score: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    confidence_score: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    signal_score: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    first_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    data_origin: Mapped[DataOrigin] = mapped_column(
        Enum(DataOrigin, name="data_origin", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=DataOrigin.manual,
        server_default=DataOrigin.manual.value,
    )

    claims: Mapped[list["Claim"]] = relationship(back_populates="event", cascade="all, delete-orphan")
    event_items: Mapped[list["EventItem"]] = relationship(back_populates="event", cascade="all, delete-orphan")
    event_entities: Mapped[list["EventEntity"]] = relationship(back_populates="event", cascade="all, delete-orphan")
    timeline_items: Mapped[list["TimelineItem"]] = relationship(back_populates="event", cascade="all, delete-orphan")
    community_signals: Mapped[list["CommunitySignal"]] = relationship(back_populates="event")
