from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Numeric, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin
from app.models.enums import DataOrigin

if TYPE_CHECKING:
    from app.models.claim import Claim
    from app.models.event import Event
    from app.models.evidence import Evidence
    from app.models.raw_item import RawItem
    from app.models.source import Source


class TimelineItem(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "timeline_items"
    __table_args__ = (
        Index("ix_timeline_items_event_id", "event_id"),
        Index("ix_timeline_items_happened_at", "happened_at"),
        Index("ix_timeline_items_confidence_score", "confidence_score"),
        Index("ix_timeline_items_data_origin", "data_origin"),
    )

    event_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("events.id"), nullable=False)
    happened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    description: Mapped[str] = mapped_column(Text, nullable=False)
    source_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("sources.id"))
    raw_item_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("raw_items.id"))
    claim_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("claims.id"))
    evidence_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("evidence.id"))
    confidence_score: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    timeline_type: Mapped[str | None] = mapped_column(Text)
    data_origin: Mapped[DataOrigin] = mapped_column(
        Enum(DataOrigin, name="data_origin", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=DataOrigin.manual,
        server_default=DataOrigin.manual.value,
    )

    event: Mapped["Event"] = relationship(back_populates="timeline_items")
    source: Mapped["Source | None"] = relationship(back_populates="timeline_items")
    raw_item: Mapped["RawItem | None"] = relationship(back_populates="timeline_items")
    claim: Mapped["Claim | None"] = relationship(back_populates="timeline_items")
    evidence: Mapped["Evidence | None"] = relationship(back_populates="timeline_items")
