from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Enum, JSON, Numeric, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import SourceType

if TYPE_CHECKING:
    from app.models.community_signal import CommunitySignal
    from app.models.evidence import Evidence
    from app.models.raw_item import RawItem
    from app.models.source_intelligence import SourceRegistry, SourceRelationship, SourceReliabilityLedger
    from app.models.timeline_item import TimelineItem


class Source(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "sources"

    name: Mapped[str] = mapped_column(Text, nullable=False)
    url: Mapped[str | None] = mapped_column(Text)
    source_type: Mapped[SourceType] = mapped_column(
        Enum(SourceType, name="source_type", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
    )
    reliability_score: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=50, server_default=text("50"))
    domain_expertise: Mapped[list[str] | None] = mapped_column(JSON)
    description: Mapped[str | None] = mapped_column(Text)
    political_bias: Mapped[str | None] = mapped_column(String(120))
    country: Mapped[str | None] = mapped_column(String(120))
    language: Mapped[str | None] = mapped_column(String(32))
    terms_url: Mapped[str | None] = mapped_column(Text)
    extra_metadata: Mapped[dict | None] = mapped_column(JSON)

    raw_items: Mapped[list["RawItem"]] = relationship(back_populates="source", cascade="all, delete-orphan")
    evidence_items: Mapped[list["Evidence"]] = relationship(back_populates="source")
    timeline_items: Mapped[list["TimelineItem"]] = relationship(back_populates="source")
    community_signals: Mapped[list["CommunitySignal"]] = relationship(back_populates="source")
    registry: Mapped["SourceRegistry | None"] = relationship(back_populates="source", cascade="all, delete-orphan", uselist=False)
    source_relationships: Mapped[list["SourceRelationship"]] = relationship(
        back_populates="source",
        cascade="all, delete-orphan",
        foreign_keys="SourceRelationship.source_id",
    )
    reliability_ledger_entries: Mapped[list["SourceReliabilityLedger"]] = relationship(
        back_populates="source",
        cascade="all, delete-orphan",
    )
