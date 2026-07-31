from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import JSON, DateTime, Enum, ForeignKey, Index, Integer, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.core.time import utc_now
from app.db.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin
from app.models.enums import PipelineJobType, PipelineRunStatus, PipelineStepStatus

if TYPE_CHECKING:
    from app.models.raw_item import RawItem


class PipelineRun(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "pipeline_runs"
    __table_args__ = (
        Index("ix_pipeline_runs_job_type", "job_type"),
        Index("ix_pipeline_runs_status", "status"),
        Index("ix_pipeline_runs_started_at", "started_at"),
    )

    job_type: Mapped[PipelineJobType] = mapped_column(
        Enum(PipelineJobType, name="pipeline_job_type", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
    )
    status: Mapped[PipelineRunStatus] = mapped_column(
        Enum(PipelineRunStatus, name="pipeline_run_status", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=PipelineRunStatus.queued,
        server_default=PipelineRunStatus.queued.value,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    fetched_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    inserted_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    duplicate_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    skipped_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    error_message: Mapped[str | None] = mapped_column(Text)
    parameters: Mapped[dict | None] = mapped_column(JSON)

    steps: Mapped[list["PipelineStepLog"]] = relationship(back_populates="run", cascade="all, delete-orphan")
    raw_items: Mapped[list["RawItem"]] = relationship(back_populates="pipeline_run")


class PipelineStepLog(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "pipeline_step_logs"
    __table_args__ = (
        Index("ix_pipeline_step_logs_run_id", "run_id"),
        Index("ix_pipeline_step_logs_step_name", "step_name"),
        Index("ix_pipeline_step_logs_status", "status"),
    )

    run_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("pipeline_runs.id"), nullable=False)
    step_name: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[PipelineStepStatus] = mapped_column(
        Enum(PipelineStepStatus, name="pipeline_step_status", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=PipelineStepStatus.pending,
        server_default=PipelineStepStatus.pending.value,
    )
    source_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("sources.id"))
    input_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    output_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    error_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    message: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict | None] = mapped_column(JSON)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=utc_now, server_default=func.now())

    run: Mapped["PipelineRun"] = relationship(back_populates="steps")


class IngestionDryRun(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "ingestion_dry_runs"
    __table_args__ = (
        Index("ix_ingestion_dry_runs_created_at", "created_at"),
        Index("ix_ingestion_dry_runs_finished_at", "finished_at"),
    )

    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    fetched_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    duplicate_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    blocked_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    error_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    parameters: Mapped[dict | None] = mapped_column(JSON)
    report: Mapped[dict | None] = mapped_column(JSON)
