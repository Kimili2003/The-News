from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import JSON, DateTime, Enum, ForeignKey, Index, Integer, Numeric, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.core.time import utc_now
from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import (
    ClaimStatus,
    EvidenceGapSeverity,
    EvidenceGapStatus,
    EvidenceGapType,
    EvidenceLevel,
    IngestionMethod,
    SourceRelationshipType,
    SourceType,
    TosRiskLevel,
)

if TYPE_CHECKING:
    from app.models.claim import Claim
    from app.models.source import Source


class SourceRegistry(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "source_registry"
    __table_args__ = (
        Index("ix_source_registry_source_id", "source_id", unique=True),
        Index("ix_source_registry_source_type", "source_type"),
        Index("ix_source_registry_evidence_level", "evidence_level"),
    )

    source_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("sources.id"), nullable=False)
    source_type: Mapped[SourceType] = mapped_column(
        Enum(SourceType, name="source_type", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
    )
    evidence_level: Mapped[EvidenceLevel] = mapped_column(
        Enum(EvidenceLevel, name="evidence_level", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=EvidenceLevel.unknown,
        server_default=EvidenceLevel.unknown.value,
    )
    domain_expertise: Mapped[list[str] | None] = mapped_column(JSON)
    reliability_prior: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=50, server_default=text("50"))
    can_confirm_facts: Mapped[bool] = mapped_column(nullable=False, default=False, server_default=text("false"))
    can_generate_signals: Mapped[bool] = mapped_column(nullable=False, default=False, server_default=text("false"))
    requires_corroboration: Mapped[bool] = mapped_column(nullable=False, default=True, server_default=text("true"))
    max_claim_status_allowed: Mapped[ClaimStatus] = mapped_column(
        Enum(ClaimStatus, name="claim_status", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=ClaimStatus.unverified,
        server_default=ClaimStatus.unverified.value,
    )
    confirmation_scope: Mapped[str] = mapped_column(Text, nullable=False, default="none", server_default="none")
    ingestion_method: Mapped[IngestionMethod] = mapped_column(
        Enum(IngestionMethod, name="ingestion_method", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=IngestionMethod.unknown,
        server_default=IngestionMethod.unknown.value,
    )
    tos_risk_level: Mapped[TosRiskLevel] = mapped_column(
        Enum(TosRiskLevel, name="tos_risk_level", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=TosRiskLevel.unknown,
        server_default=TosRiskLevel.unknown.value,
    )
    notes: Mapped[str | None] = mapped_column(Text)

    source: Mapped["Source"] = relationship(back_populates="registry")


class SourceRelationship(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "source_relationships"
    __table_args__ = (
        Index("ix_source_relationships_source_id", "source_id"),
        Index("ix_source_relationships_related_source_id", "related_source_id"),
        Index("ix_source_relationships_root_source_id", "root_source_id"),
        Index("ix_source_relationships_relationship_type", "relationship_type"),
    )

    source_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("sources.id"), nullable=False)
    related_source_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("sources.id"), nullable=False)
    relationship_type: Mapped[SourceRelationshipType] = mapped_column(
        Enum(SourceRelationshipType, name="source_relationship_type", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=SourceRelationshipType.unknown,
        server_default=SourceRelationshipType.unknown.value,
    )
    root_source_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("sources.id"))
    confidence_score: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    notes: Mapped[str | None] = mapped_column(Text)

    source: Mapped["Source"] = relationship(foreign_keys=[source_id], back_populates="source_relationships")
    related_source: Mapped["Source"] = relationship(foreign_keys=[related_source_id])
    root_source: Mapped["Source | None"] = relationship(foreign_keys=[root_source_id])


class EvidenceIndependenceGroup(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "evidence_independence_groups"
    __table_args__ = (
        Index("ix_evidence_independence_groups_claim_id", "claim_id"),
        Index("ix_evidence_independence_groups_root_source_id", "root_source_id"),
    )

    claim_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("claims.id"), nullable=False)
    root_source_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("sources.id"), nullable=False)
    evidence_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    independent_source_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    derived_source_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    notes: Mapped[str | None] = mapped_column(Text)

    claim: Mapped["Claim"] = relationship(back_populates="independence_groups")
    root_source: Mapped["Source"] = relationship()


class EvidenceGap(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "evidence_gaps"
    __table_args__ = (
        Index("ix_evidence_gaps_claim_id", "claim_id"),
        Index("ix_evidence_gaps_gap_type", "gap_type"),
        Index("ix_evidence_gaps_status", "status"),
    )

    claim_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("claims.id"), nullable=False)
    gap_type: Mapped[EvidenceGapType] = mapped_column(
        Enum(EvidenceGapType, name="evidence_gap_type", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    required_source_type: Mapped[SourceType | None] = mapped_column(
        Enum(SourceType, name="source_type", native_enum=False, create_constraint=True, validate_strings=True)
    )
    required_evidence_level: Mapped[EvidenceLevel | None] = mapped_column(
        Enum(EvidenceLevel, name="evidence_level", native_enum=False, create_constraint=True, validate_strings=True)
    )
    severity: Mapped[EvidenceGapSeverity] = mapped_column(
        Enum(EvidenceGapSeverity, name="evidence_gap_severity", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=EvidenceGapSeverity.medium,
        server_default=EvidenceGapSeverity.medium.value,
    )
    status: Mapped[EvidenceGapStatus] = mapped_column(
        Enum(EvidenceGapStatus, name="evidence_gap_status", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=EvidenceGapStatus.open,
        server_default=EvidenceGapStatus.open.value,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_notes: Mapped[str | None] = mapped_column(Text)

    claim: Mapped["Claim"] = relationship(back_populates="evidence_gaps")


class SourceReliabilityLedger(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "source_reliability_ledger"
    __table_args__ = (
        Index("ix_source_reliability_ledger_source_id", "source_id"),
        Index("ix_source_reliability_ledger_domain", "domain"),
    )

    source_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("sources.id"), nullable=False)
    domain: Mapped[str] = mapped_column(Text, nullable=False)
    historical_accuracy: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    correction_rate: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    primary_source_citation_rate: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    contradiction_rate: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    signal_usefulness: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    sample_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    confidence_interval: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    last_evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(Text)

    source: Mapped["Source"] = relationship(back_populates="reliability_ledger_entries")
