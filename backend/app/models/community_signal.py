from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Numeric, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin
from app.models.enums import CommunityPlatform, DataOrigin, Sentiment

if TYPE_CHECKING:
    from app.models.event import Event
    from app.models.source import Source


class CommunitySignal(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "community_signals"
    __table_args__ = (
        Index("ix_community_signals_event_id", "event_id"),
        Index("ix_community_signals_platform", "platform"),
        Index("ix_community_signals_topic", "topic"),
        Index("ix_community_signals_volume_score", "volume_score"),
        Index("ix_community_signals_last_seen_at", "last_seen_at"),
        Index("ix_community_signals_data_origin", "data_origin"),
    )

    event_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("events.id"))
    source_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("sources.id"))
    platform: Mapped[CommunityPlatform] = mapped_column(
        Enum(CommunityPlatform, name="community_platform", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
    )
    topic: Mapped[str] = mapped_column(Text, nullable=False)
    volume_score: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    sentiment: Mapped[Sentiment] = mapped_column(
        Enum(Sentiment, name="sentiment", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=Sentiment.neutral,
        server_default=Sentiment.neutral.value,
    )
    credibility_score: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    first_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    data_origin: Mapped[DataOrigin] = mapped_column(
        Enum(DataOrigin, name="data_origin", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=DataOrigin.manual,
        server_default=DataOrigin.manual.value,
    )

    event: Mapped["Event | None"] = relationship(back_populates="community_signals")
    source: Mapped["Source | None"] = relationship(back_populates="community_signals")
