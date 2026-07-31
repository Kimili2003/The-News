from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import JSON, DateTime, Enum, ForeignKey, Index, Integer, Numeric, Text, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.core.time import utc_now
from app.db.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import GraphEdgeType, GraphNodeType, GraphRetrievalQueryType, PipelineRunStatus

if TYPE_CHECKING:
    from app.models.graph import GraphEdge


class GraphNode(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "graph_nodes"
    __table_args__ = (
        UniqueConstraint("node_type", "ref_id", name="uq_graph_nodes_node_type_ref_id"),
        Index("ix_graph_nodes_node_type", "node_type"),
        Index("ix_graph_nodes_ref_id", "ref_id"),
    )

    node_type: Mapped[GraphNodeType] = mapped_column(
        Enum(GraphNodeType, name="graph_node_type", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
    )
    ref_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), nullable=False)
    label: Mapped[str] = mapped_column(Text, nullable=False)
    properties_json: Mapped[dict | None] = mapped_column(JSON)

    outgoing_edges: Mapped[list["GraphEdge"]] = relationship(
        back_populates="source_node",
        cascade="all, delete-orphan",
        foreign_keys="GraphEdge.source_node_id",
    )
    incoming_edges: Mapped[list["GraphEdge"]] = relationship(
        back_populates="target_node",
        cascade="all, delete-orphan",
        foreign_keys="GraphEdge.target_node_id",
    )


class GraphEdge(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "graph_edges"
    __table_args__ = (
        UniqueConstraint("source_node_id", "target_node_id", "edge_type", name="uq_graph_edges_source_target_type"),
        Index("ix_graph_edges_source_node_id", "source_node_id"),
        Index("ix_graph_edges_target_node_id", "target_node_id"),
        Index("ix_graph_edges_edge_type", "edge_type"),
    )

    source_node_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("graph_nodes.id"), nullable=False)
    target_node_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("graph_nodes.id"), nullable=False)
    edge_type: Mapped[GraphEdgeType] = mapped_column(
        Enum(GraphEdgeType, name="graph_edge_type", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
    )
    weight: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=1, server_default=text("1"))
    confidence: Mapped[Decimal] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    properties_json: Mapped[dict | None] = mapped_column(JSON)

    source_node: Mapped["GraphNode"] = relationship(back_populates="outgoing_edges", foreign_keys=[source_node_id])
    target_node: Mapped["GraphNode"] = relationship(back_populates="incoming_edges", foreign_keys=[target_node_id])


class GraphBuildRun(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "graph_build_runs"
    __table_args__ = (
        Index("ix_graph_build_runs_status", "status"),
        Index("ix_graph_build_runs_started_at", "started_at"),
    )

    status: Mapped[PipelineRunStatus] = mapped_column(
        Enum(PipelineRunStatus, name="pipeline_run_status", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=PipelineRunStatus.queued,
        server_default=PipelineRunStatus.queued.value,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    nodes_created: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    edges_created: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    error_message: Mapped[str | None] = mapped_column(Text)
    build_metadata: Mapped[dict | None] = mapped_column("metadata", JSON)


class GraphRetrievalTrace(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "graph_retrieval_traces"
    __table_args__ = (
        Index("ix_graph_retrieval_traces_query_type", "query_type"),
        Index("ix_graph_retrieval_traces_created_at", "created_at"),
    )

    query_type: Mapped[GraphRetrievalQueryType] = mapped_column(
        Enum(GraphRetrievalQueryType, name="graph_retrieval_query_type", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
    )
    query_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    retrieved_node_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    retrieved_edge_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    evidence_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    claim_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    event_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    source_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    trace_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False)
