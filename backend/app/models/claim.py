from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Enum, ForeignKey, Index, Integer, Numeric, Text
from sqlalchemy import text as sa_text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import ClaimStatus, ClaimType, DataOrigin

if TYPE_CHECKING:
    from app.models.associations import ClaimEntity
    from app.models.event import Event
    from app.models.evidence import Evidence
    from app.models.source_intelligence import EvidenceGap, EvidenceIndependenceGroup
    from app.models.timeline_item import TimelineItem


class Claim(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "claims"
    __table_args__ = (
        Index("ix_claims_event_id", "event_id"),
        Index("ix_claims_claim_type", "claim_type"),
        Index("ix_claims_status", "status"),
        Index("ix_claims_confidence_score", "confidence_score"),
        Index("ix_claims_data_origin", "data_origin"),
    )

    event_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("events.id"), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    claim_type: Mapped[ClaimType] = mapped_column(
        Enum(ClaimType, name="claim_type", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
    )
    status: Mapped[ClaimStatus] = mapped_column(
        Enum(ClaimStatus, name="claim_status", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=ClaimStatus.unverified,
        server_default=ClaimStatus.unverified.value,
    )
    confidence_score: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=sa_text("0"))
    evidence_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=sa_text("0"))
    contradiction_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=sa_text("0"))
    data_origin: Mapped[DataOrigin] = mapped_column(
        Enum(DataOrigin, name="data_origin", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=DataOrigin.manual,
        server_default=DataOrigin.manual.value,
    )

    event: Mapped["Event"] = relationship(back_populates="claims")
    evidence_items: Mapped[list["Evidence"]] = relationship(back_populates="claim", cascade="all, delete-orphan")
    claim_entities: Mapped[list["ClaimEntity"]] = relationship(back_populates="claim", cascade="all, delete-orphan")
    timeline_items: Mapped[list["TimelineItem"]] = relationship(back_populates="claim")
    independence_groups: Mapped[list["EvidenceIndependenceGroup"]] = relationship(
        back_populates="claim",
        cascade="all, delete-orphan",
    )
    evidence_gaps: Mapped[list["EvidenceGap"]] = relationship(back_populates="claim", cascade="all, delete-orphan")
