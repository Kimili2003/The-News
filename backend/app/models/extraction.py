from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import JSON, DateTime, Enum, ForeignKey, Index, Integer, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.core.time import utc_now
from app.db.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin
from app.models.enums import ExtractionReviewStatus, ExtractionReviewType, PipelineRunStatus, PipelineStepStatus

if TYPE_CHECKING:
    from app.models.raw_item import RawItem


class ExtractionRun(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "extraction_runs"
    __table_args__ = (
        Index("ix_extraction_runs_raw_item_id", "raw_item_id"),
        Index("ix_extraction_runs_status", "status"),
        Index("ix_extraction_runs_started_at", "started_at"),
    )

    raw_item_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("raw_items.id"), nullable=False)
    status: Mapped[PipelineRunStatus] = mapped_column(
        Enum(PipelineRunStatus, name="pipeline_run_status", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=PipelineRunStatus.queued,
        server_default=PipelineRunStatus.queued.value,
    )
    provider_name: Mapped[str | None] = mapped_column(Text)
    model_name: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    input_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    output_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    error_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    error_message: Mapped[str | None] = mapped_column(Text)
    extraction_metadata: Mapped[dict | None] = mapped_column("metadata", JSON)

    raw_item: Mapped["RawItem"] = relationship(back_populates="extraction_runs")
    steps: Mapped[list["ExtractionRunStep"]] = relationship(back_populates="run", cascade="all, delete-orphan")
    review_items: Mapped[list["ExtractionReviewItem"]] = relationship(back_populates="run", cascade="all, delete-orphan")


class ExtractionRunStep(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "extraction_run_steps"
    __table_args__ = (
        Index("ix_extraction_run_steps_run_id", "run_id"),
        Index("ix_extraction_run_steps_step_name", "step_name"),
        Index("ix_extraction_run_steps_status", "status"),
    )

    run_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("extraction_runs.id"), nullable=False)
    step_name: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[PipelineStepStatus] = mapped_column(
        Enum(PipelineStepStatus, name="pipeline_step_status", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=PipelineStepStatus.pending,
        server_default=PipelineStepStatus.pending.value,
    )
    input_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    output_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    error_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    message: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict | None] = mapped_column(JSON)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=utc_now, server_default=func.now())

    run: Mapped["ExtractionRun"] = relationship(back_populates="steps")


class ExtractionReviewItem(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "extraction_review_items"
    __table_args__ = (
        Index("ix_extraction_review_items_run_id", "run_id"),
        Index("ix_extraction_review_items_raw_item_id", "raw_item_id"),
        Index("ix_extraction_review_items_review_type", "review_type"),
        Index("ix_extraction_review_items_status", "status"),
    )

    run_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("extraction_runs.id"), nullable=False)
    raw_item_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("raw_items.id"), nullable=False)
    review_type: Mapped[ExtractionReviewType] = mapped_column(
        Enum(ExtractionReviewType, name="extraction_review_type", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
    )
    status: Mapped[ExtractionReviewStatus] = mapped_column(
        Enum(ExtractionReviewStatus, name="extraction_review_status", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=ExtractionReviewStatus.pending,
        server_default=ExtractionReviewStatus.pending.value,
    )
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    validation_errors: Mapped[list | None] = mapped_column(JSON)
    reviewer_notes: Mapped[str | None] = mapped_column(Text)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revised_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    entity_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("entities.id"))
    claim_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("claims.id"))
    evidence_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("evidence.id"))
    evidence_gap_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("evidence_gaps.id"))
    extraction_metadata: Mapped[dict | None] = mapped_column("metadata", JSON)

    run: Mapped["ExtractionRun"] = relationship(back_populates="review_items")
    raw_item: Mapped["RawItem"] = relationship(back_populates="extraction_review_items")
