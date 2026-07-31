from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Numeric, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.core.time import utc_now
from app.db.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.claim import Claim
    from app.models.evidence import Evidence
    from app.models.source import Source


class AskRun(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "ask_runs"
    __table_args__ = (
        Index("ix_ask_runs_query_type", "query_type"),
        Index("ix_ask_runs_status", "status"),
        Index("ix_ask_runs_started_at", "started_at"),
        Index("ix_ask_runs_graph_trace_id", "graph_trace_id"),
    )

    question: Mapped[str] = mapped_column(Text, nullable=False)
    query_type: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="running", server_default="running")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    direct_answer_mode: Mapped[str | None] = mapped_column(Text)
    confidence_score: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    signal_score: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    graph_trace_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("graph_retrieval_traces.id"))
    retrieval_trace_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("graph_retrieval_traces.id"))
    error_message: Mapped[str | None] = mapped_column(Text)
    ask_metadata: Mapped[dict | None] = mapped_column("metadata", JSON)

    evidence_links: Mapped[list["AskRunEvidence"]] = relationship(back_populates="ask_run", cascade="all, delete-orphan")


class AskRunEvidence(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "ask_run_evidence"
    __table_args__ = (
        Index("ix_ask_run_evidence_ask_run_id", "ask_run_id"),
        Index("ix_ask_run_evidence_evidence_id", "evidence_id"),
        Index("ix_ask_run_evidence_usage_type", "usage_type"),
    )

    ask_run_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("ask_runs.id"), nullable=False)
    evidence_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("evidence.id"))
    claim_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("claims.id"))
    source_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("sources.id"))
    usage_type: Mapped[str] = mapped_column(Text, nullable=False)
    citation_valid: Mapped[bool] = mapped_column(nullable=False, default=False, server_default=text("false"))
    validation_notes: Mapped[str | None] = mapped_column(Text)

    ask_run: Mapped["AskRun"] = relationship(back_populates="evidence_links")
    evidence: Mapped["Evidence | None"] = relationship()
    claim: Mapped["Claim | None"] = relationship()
    source: Mapped["Source | None"] = relationship()
