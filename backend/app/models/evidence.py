from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Numeric, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.core.time import utc_now
from app.db.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin
from app.models.enums import DataOrigin, SupportType

if TYPE_CHECKING:
    from app.models.claim import Claim
    from app.models.raw_item import RawItem
    from app.models.source import Source
    from app.models.timeline_item import TimelineItem


class Evidence(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "evidence"
    __table_args__ = (
        Index("ix_evidence_claim_id", "claim_id"),
        Index("ix_evidence_source_id", "source_id"),
        Index("ix_evidence_raw_item_id", "raw_item_id"),
        Index("ix_evidence_support_type", "support_type"),
        Index("ix_evidence_data_origin", "data_origin"),
    )

    claim_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("claims.id"), nullable=False)
    source_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("sources.id"), nullable=False)
    raw_item_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("raw_items.id"))
    url: Mapped[str | None] = mapped_column(Text)
    evidence_text: Mapped[str | None] = mapped_column(Text)
    support_type: Mapped[SupportType] = mapped_column(
        Enum(SupportType, name="support_type", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
    )
    source_reliability_score: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=50, server_default=text("50"))
    extracted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False)
    data_origin: Mapped[DataOrigin] = mapped_column(
        Enum(DataOrigin, name="data_origin", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=DataOrigin.manual,
        server_default=DataOrigin.manual.value,
    )

    claim: Mapped["Claim"] = relationship(back_populates="evidence_items")
    source: Mapped["Source"] = relationship(back_populates="evidence_items")
    raw_item: Mapped["RawItem | None"] = relationship(back_populates="evidence_items")
    timeline_items: Mapped[list["TimelineItem"]] = relationship(back_populates="evidence")
