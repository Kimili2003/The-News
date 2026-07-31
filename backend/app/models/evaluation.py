from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import JSON, DateTime, Enum, ForeignKey, Index, Integer, Numeric, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.core.time import utc_now
from app.db.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin
from app.models.enums import (
    EvaluationEvaluatorType,
    EvaluationSampleStatus,
    EvaluationSampleType,
    EvaluationTargetType,
    PipelineRunStatus,
    QAFindingCategory,
    QAFindingSeverity,
    QAFindingStatus,
)

if TYPE_CHECKING:
    from app.models.ask import AskRun
    from app.models.claim import Claim
    from app.models.event import Event
    from app.models.evidence import Evidence
    from app.models.graph import GraphRetrievalTrace
    from app.models.source import Source


class EvaluationSample(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "evaluation_samples"
    __table_args__ = (
        Index("ix_evaluation_samples_sample_type", "sample_type"),
        Index("ix_evaluation_samples_target", "target_type", "target_id"),
        Index("ix_evaluation_samples_status", "status"),
        Index("ix_evaluation_samples_created_at", "created_at"),
    )

    sample_type: Mapped[EvaluationSampleType] = mapped_column(
        Enum(EvaluationSampleType, name="evaluation_sample_type", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
    )
    target_type: Mapped[EvaluationTargetType] = mapped_column(
        Enum(EvaluationTargetType, name="evaluation_target_type", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
    )
    target_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    source_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("sources.id"))
    event_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("events.id"))
    claim_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("claims.id"))
    evidence_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("evidence.id"))
    ask_run_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("ask_runs.id"))
    graph_trace_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("graph_retrieval_traces.id"))
    status: Mapped[EvaluationSampleStatus] = mapped_column(
        Enum(EvaluationSampleStatus, name="evaluation_sample_status", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=EvaluationSampleStatus.pending,
        server_default=EvaluationSampleStatus.pending.value,
    )
    assigned_to: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sample_metadata: Mapped[dict | None] = mapped_column("metadata", JSON)

    source: Mapped["Source | None"] = relationship()
    event: Mapped["Event | None"] = relationship()
    claim: Mapped["Claim | None"] = relationship()
    evidence: Mapped["Evidence | None"] = relationship()
    ask_run: Mapped["AskRun | None"] = relationship()
    graph_trace: Mapped["GraphRetrievalTrace | None"] = relationship()
    results: Mapped[list["EvaluationResult"]] = relationship(back_populates="sample", cascade="all, delete-orphan")


class EvaluationResult(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "evaluation_results"
    __table_args__ = (
        Index("ix_evaluation_results_sample_id", "sample_id"),
        Index("ix_evaluation_results_metric_name", "metric_name"),
        Index("ix_evaluation_results_passed", "passed"),
        Index("ix_evaluation_results_created_at", "created_at"),
    )

    sample_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("evaluation_samples.id"), nullable=False)
    metric_name: Mapped[str] = mapped_column(Text, nullable=False)
    score: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    passed: Mapped[bool] = mapped_column(nullable=False, default=False, server_default=text("false"))
    evaluator_type: Mapped[EvaluationEvaluatorType] = mapped_column(
        Enum(EvaluationEvaluatorType, name="evaluation_evaluator_type", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=EvaluationEvaluatorType.automated,
        server_default=EvaluationEvaluatorType.automated.value,
    )
    notes: Mapped[str | None] = mapped_column(Text)
    result_metadata: Mapped[dict | None] = mapped_column("metadata", JSON)

    sample: Mapped["EvaluationSample"] = relationship(back_populates="results")


class EvaluationRun(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "evaluation_runs"
    __table_args__ = (
        Index("ix_evaluation_runs_run_type", "run_type"),
        Index("ix_evaluation_runs_status", "status"),
        Index("ix_evaluation_runs_started_at", "started_at"),
    )

    run_type: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[PipelineRunStatus] = mapped_column(
        Enum(PipelineRunStatus, name="pipeline_run_status", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=PipelineRunStatus.running,
        server_default=PipelineRunStatus.running.value,
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    samples_created: Mapped[int] = mapped_column(nullable=False, default=0, server_default=text("0"))
    samples_evaluated: Mapped[int] = mapped_column(nullable=False, default=0, server_default=text("0"))
    pass_count: Mapped[int] = mapped_column(nullable=False, default=0, server_default=text("0"))
    fail_count: Mapped[int] = mapped_column(nullable=False, default=0, server_default=text("0"))
    error_message: Mapped[str | None] = mapped_column(Text)
    run_metadata: Mapped[dict | None] = mapped_column("metadata", JSON)


class QAFinding(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "qa_findings"
    __table_args__ = (
        Index("ix_qa_findings_severity", "severity"),
        Index("ix_qa_findings_category", "category"),
        Index("ix_qa_findings_status", "status"),
        Index("ix_qa_findings_created_at", "created_at"),
    )

    severity: Mapped[QAFindingSeverity] = mapped_column(
        Enum(QAFindingSeverity, name="qa_finding_severity", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
    )
    category: Mapped[QAFindingCategory] = mapped_column(
        Enum(QAFindingCategory, name="qa_finding_category", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    affected_file: Mapped[str | None] = mapped_column(Text)
    affected_object_type: Mapped[str | None] = mapped_column(Text)
    affected_object_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True))
    status: Mapped[QAFindingStatus] = mapped_column(
        Enum(QAFindingStatus, name="qa_finding_status", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=QAFindingStatus.open,
        server_default=QAFindingStatus.open.value,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_notes: Mapped[str | None] = mapped_column(Text)


class RealDataTrial(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "real_data_trials"
    __table_args__ = (
        Index("ix_real_data_trials_started_at", "started_at"),
        Index("ix_real_data_trials_status", "status"),
    )

    status: Mapped[PipelineRunStatus] = mapped_column(
        Enum(PipelineRunStatus, name="pipeline_run_status", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=PipelineRunStatus.succeeded,
        server_default=PipelineRunStatus.succeeded.value,
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    raw_items_inserted: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    duplicate_rate: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    extraction_sample_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    claim_support_accuracy: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    citation_correctness: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    unsupported_inference_rate: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    community_signal_as_fact_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    fake_graph_path_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    ask_ai_unsupported_answer_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    critical_findings_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    trial_metadata: Mapped[dict | None] = mapped_column("metadata", JSON)
