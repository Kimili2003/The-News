from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import JSON, DateTime, Enum, ForeignKey, Index, Integer, Numeric, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import TopicRunStatus


class TopicRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "topic_runs"
    __table_args__ = (
        Index("ix_topic_runs_status", "status"),
        Index("ix_topic_runs_created_at", "created_at"),
    )

    user_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    topic: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_topic: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(Text, nullable=False, default="unknown", server_default="unknown")
    status: Mapped[TopicRunStatus] = mapped_column(
        Enum(TopicRunStatus, name="topic_run_status", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=TopicRunStatus.pending,
        server_default=TopicRunStatus.pending.value,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    query_plan_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    source_plan_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    raw_items_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    claims_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    evidence_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    events_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    graph_nodes_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    graph_edges_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    final_report_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    error_message: Mapped[str | None] = mapped_column(Text)
    topic_metadata: Mapped[dict | None] = mapped_column("metadata", JSON)

    query_plan: Mapped["QueryPlan | None"] = relationship(back_populates="topic_run", cascade="all, delete-orphan", uselist=False)
    source_plan: Mapped["SourcePlan | None"] = relationship(back_populates="topic_run", cascade="all, delete-orphan", uselist=False)
    raw_items: Mapped[list["TopicRunRawItem"]] = relationship(back_populates="topic_run", cascade="all, delete-orphan")
    events: Mapped[list["TopicRunEvent"]] = relationship(back_populates="topic_run", cascade="all, delete-orphan")
    claims: Mapped[list["TopicRunClaim"]] = relationship(back_populates="topic_run", cascade="all, delete-orphan")
    report: Mapped["IntelligenceReport | None"] = relationship(back_populates="topic_run", cascade="all, delete-orphan", uselist=False)
    graph_view: Mapped["TopicGraphView | None"] = relationship(back_populates="topic_run", cascade="all, delete-orphan", uselist=False)


class QueryPlan(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "query_plans"
    __table_args__ = (Index("ix_query_plans_topic_run_id", "topic_run_id", unique=True),)

    topic_run_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("topic_runs.id"), nullable=False)
    original_query: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_query: Mapped[str] = mapped_column(Text, nullable=False)
    expanded_queries: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    language_variants: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    entity_hints: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    topic_category: Mapped[str | None] = mapped_column(Text)
    plan_metadata: Mapped[dict | None] = mapped_column("metadata", JSON)

    topic_run: Mapped["TopicRun"] = relationship(back_populates="query_plan")


class SourcePlan(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "source_plans"
    __table_args__ = (Index("ix_source_plans_topic_run_id", "topic_run_id", unique=True),)

    topic_run_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("topic_runs.id"), nullable=False)
    allowed_source_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    blocked_source_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    source_types: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    policy_reasons: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    plan_metadata: Mapped[dict | None] = mapped_column("metadata", JSON)

    topic_run: Mapped["TopicRun"] = relationship(back_populates="source_plan")


class TopicRunRawItem(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "topic_run_raw_items"
    __table_args__ = (
        UniqueConstraint("topic_run_id", "raw_item_id", name="uq_topic_run_raw_item"),
        Index("ix_topic_run_raw_items_topic_run_id", "topic_run_id"),
        Index("ix_topic_run_raw_items_raw_item_id", "raw_item_id"),
    )

    topic_run_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("topic_runs.id"), nullable=False)
    raw_item_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("raw_items.id"), nullable=False)
    relevance_score: Mapped[float] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    discovery_query: Mapped[str | None] = mapped_column(Text)
    discovery_metadata: Mapped[dict | None] = mapped_column(JSON)
    source_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("sources.id"), nullable=False)

    topic_run: Mapped["TopicRun"] = relationship(back_populates="raw_items")
    raw_item = relationship("RawItem")
    source = relationship("Source")


class TopicRunEvent(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "topic_run_events"
    __table_args__ = (
        UniqueConstraint("topic_run_id", "event_id", name="uq_topic_run_event"),
        Index("ix_topic_run_events_topic_run_id", "topic_run_id"),
        Index("ix_topic_run_events_event_id", "event_id"),
    )

    topic_run_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("topic_runs.id"), nullable=False)
    event_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("events.id"), nullable=False)
    relevance_score: Mapped[float] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    reason: Mapped[str | None] = mapped_column(Text)

    topic_run: Mapped["TopicRun"] = relationship(back_populates="events")
    event = relationship("Event")


class TopicRunClaim(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "topic_run_claims"
    __table_args__ = (
        UniqueConstraint("topic_run_id", "claim_id", name="uq_topic_run_claim"),
        Index("ix_topic_run_claims_topic_run_id", "topic_run_id"),
        Index("ix_topic_run_claims_claim_id", "claim_id"),
    )

    topic_run_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("topic_runs.id"), nullable=False)
    claim_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("claims.id"), nullable=False)
    relevance_score: Mapped[float] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    reason: Mapped[str | None] = mapped_column(Text)

    topic_run: Mapped["TopicRun"] = relationship(back_populates="claims")
    claim = relationship("Claim")


class IntelligenceReport(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "intelligence_reports"
    __table_args__ = (Index("ix_intelligence_reports_topic_run_id", "topic_run_id", unique=True),)

    topic_run_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("topic_runs.id"), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    executive_summary: Mapped[str] = mapped_column(Text, nullable=False)
    confirmed_findings: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    reported_claims: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    community_signals: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    disputed_points: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    evidence_gaps: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    key_entities: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    timeline_summary: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    graph_summary: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    source_summary: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    confidence_summary: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    signal_summary: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    limitations: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    citations: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    report_metadata: Mapped[dict | None] = mapped_column("metadata", JSON)

    topic_run: Mapped["TopicRun"] = relationship(back_populates="report")


class TopicGraphView(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "topic_graph_views"
    __table_args__ = (Index("ix_topic_graph_views_topic_run_id", "topic_run_id", unique=True),)

    topic_run_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("topic_runs.id"), nullable=False)
    graph_build_run_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("graph_build_runs.id"))
    nodes_json: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    edges_json: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    layout_json: Mapped[dict | None] = mapped_column(JSON)

    topic_run: Mapped["TopicRun"] = relationship(back_populates="graph_view")
    graph_build_run = relationship("GraphBuildRun")
