from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import JSON, DateTime, Enum, ForeignKey, Index, Integer, Numeric, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.core.time import utc_now
from app.db.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import EventCandidateReviewStatus, EventStatus, PipelineRunStatus, PipelineStepStatus

if TYPE_CHECKING:
    from app.models.claim import Claim
    from app.models.raw_item import RawItem


class EventCandidate(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "event_candidates"
    __table_args__ = (
        Index("ix_event_candidates_review_status", "review_status"),
        Index("ix_event_candidates_status", "status"),
        Index("ix_event_candidates_time_window", "time_window_start", "time_window_end"),
    )

    title: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text)
    status: Mapped[EventStatus] = mapped_column(
        Enum(EventStatus, name="event_status", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=EventStatus.developing,
        server_default=EventStatus.developing.value,
    )
    cluster_confidence: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    candidate_reason: Mapped[str | None] = mapped_column(Text)
    source_diversity_score: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    entity_overlap_score: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    claim_overlap_score: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    time_window_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    time_window_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_status: Mapped[EventCandidateReviewStatus] = mapped_column(
        Enum(
            EventCandidateReviewStatus,
            name="event_candidate_review_status",
            native_enum=False,
            create_constraint=True,
            validate_strings=True,
        ),
        nullable=False,
        default=EventCandidateReviewStatus.pending,
        server_default=EventCandidateReviewStatus.pending.value,
    )
    candidate_metadata: Mapped[dict | None] = mapped_column("metadata", JSON)

    items: Mapped[list["EventCandidateItem"]] = relationship(back_populates="event_candidate", cascade="all, delete-orphan")


class EventCandidateItem(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "event_candidate_items"
    __table_args__ = (
        Index("ix_event_candidate_items_candidate_id", "event_candidate_id"),
        Index("ix_event_candidate_items_raw_item_id", "raw_item_id"),
        Index("ix_event_candidate_items_claim_id", "claim_id"),
    )

    event_candidate_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("event_candidates.id"), nullable=False)
    raw_item_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("raw_items.id"), nullable=False)
    claim_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("claims.id"))
    relevance_score: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    reason: Mapped[str | None] = mapped_column(Text)

    event_candidate: Mapped["EventCandidate"] = relationship(back_populates="items")
    raw_item: Mapped["RawItem"] = relationship()
    claim: Mapped["Claim | None"] = relationship()


class ClusteringRun(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "clustering_runs"
    __table_args__ = (
        Index("ix_clustering_runs_status", "status"),
        Index("ix_clustering_runs_started_at", "started_at"),
    )

    status: Mapped[PipelineRunStatus] = mapped_column(
        Enum(PipelineRunStatus, name="pipeline_run_status", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=PipelineRunStatus.queued,
        server_default=PipelineRunStatus.queued.value,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    raw_items_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    claims_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    candidates_created: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    error_message: Mapped[str | None] = mapped_column(Text)
    clustering_metadata: Mapped[dict | None] = mapped_column("metadata", JSON)

    steps: Mapped[list["ClusteringRunStep"]] = relationship(back_populates="run", cascade="all, delete-orphan")


class ClusteringRunStep(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "clustering_run_steps"
    __table_args__ = (
        Index("ix_clustering_run_steps_run_id", "clustering_run_id"),
        Index("ix_clustering_run_steps_step_name", "step_name"),
        Index("ix_clustering_run_steps_status", "status"),
    )

    clustering_run_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("clustering_runs.id"), nullable=False)
    step_name: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[PipelineStepStatus] = mapped_column(
        Enum(PipelineStepStatus, name="pipeline_step_status", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=PipelineStepStatus.pending,
        server_default=PipelineStepStatus.pending.value,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=utc_now, server_default=func.now())
    items_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    error_message: Mapped[str | None] = mapped_column(Text)
    step_metadata: Mapped[dict | None] = mapped_column("metadata", JSON)

    run: Mapped["ClusteringRun"] = relationship(back_populates="steps")
