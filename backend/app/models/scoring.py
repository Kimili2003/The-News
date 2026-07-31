from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import JSON, DateTime, Enum, ForeignKey, Index, Integer, Numeric, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.core.time import utc_now
from app.db.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin
from app.models.enums import PipelineRunStatus, PipelineStepStatus

if TYPE_CHECKING:
    pass


class ScoringRun(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "scoring_runs"
    __table_args__ = (
        Index("ix_scoring_runs_target", "target_type", "target_id"),
        Index("ix_scoring_runs_status", "status"),
        Index("ix_scoring_runs_started_at", "started_at"),
    )

    target_type: Mapped[str] = mapped_column(Text, nullable=False)
    target_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True))
    status: Mapped[PipelineRunStatus] = mapped_column(
        Enum(PipelineRunStatus, name="pipeline_run_status", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=PipelineRunStatus.queued,
        server_default=PipelineRunStatus.queued.value,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    claims_scored: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    events_updated: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    error_message: Mapped[str | None] = mapped_column(Text)
    scoring_metadata: Mapped[dict | None] = mapped_column("metadata", JSON)

    steps: Mapped[list["ScoringRunStep"]] = relationship(back_populates="run", cascade="all, delete-orphan")


class ScoringRunStep(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "scoring_run_steps"
    __table_args__ = (
        Index("ix_scoring_run_steps_scoring_run_id", "scoring_run_id"),
        Index("ix_scoring_run_steps_step_name", "step_name"),
        Index("ix_scoring_run_steps_status", "status"),
    )

    scoring_run_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("scoring_runs.id"), nullable=False)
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

    run: Mapped["ScoringRun"] = relationship(back_populates="steps")


class ScoreExplanation(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "score_explanations"
    __table_args__ = (
        Index("ix_score_explanations_target", "target_type", "target_id"),
        Index("ix_score_explanations_created_at", "created_at"),
    )

    target_type: Mapped[str] = mapped_column(Text, nullable=False)
    target_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    confidence_score: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    signal_score: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    status: Mapped[str] = mapped_column(Text, nullable=False)
    components_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    reasons_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    limitations_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    evidence_gaps_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
