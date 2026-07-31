"""Add Step 8B MVP evidence graph tables.

Revision ID: 0007_step8b_evidence_graph
Revises: 0006_step8a_event_clustering
Create Date: 2026-06-04
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0007_step8b_evidence_graph"
down_revision: str | None = "0006_step8a_event_clustering"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

pipeline_run_status = sa.Enum(
    "queued", "running", "succeeded", "failed", "partial", name="pipeline_run_status", native_enum=False, create_constraint=True
)
graph_node_type = sa.Enum(
    "event",
    "claim",
    "evidence",
    "source",
    "entity",
    "timeline_item",
    "community_signal",
    "evidence_gap",
    "source_registry",
    "source_group",
    name="graph_node_type",
    native_enum=False,
    create_constraint=True,
)
graph_edge_type = sa.Enum(
    "claim_belongs_to_event",
    "claim_supported_by_evidence",
    "claim_contradicted_by_evidence",
    "claim_mentioned_by_evidence",
    "claim_contextualized_by_evidence",
    "evidence_from_source",
    "evidence_from_raw_item",
    "event_involves_entity",
    "claim_mentions_entity",
    "event_has_timeline_item",
    "event_has_community_signal",
    "claim_has_evidence_gap",
    "source_derived_from_source",
    "source_independent_of_source",
    "source_has_registry",
    "event_related_to_event",
    "event_has_claim",
    name="graph_edge_type",
    native_enum=False,
    create_constraint=True,
)
graph_retrieval_query_type = sa.Enum(
    "claim_support_check",
    "contradiction_check",
    "source_comparison",
    "related_event_lookup",
    "entity_event_history",
    "evidence_gap_explanation",
    "community_signal_trace",
    name="graph_retrieval_query_type",
    native_enum=False,
    create_constraint=True,
)


def upgrade() -> None:
    op.create_table(
        "graph_nodes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("node_type", graph_node_type, nullable=False),
        sa.Column("ref_id", sa.Uuid(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("properties_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("node_type", "ref_id", name="uq_graph_nodes_node_type_ref_id"),
    )
    op.create_index("ix_graph_nodes_node_type", "graph_nodes", ["node_type"])
    op.create_index("ix_graph_nodes_ref_id", "graph_nodes", ["ref_id"])

    op.create_table(
        "graph_edges",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_node_id", sa.Uuid(), nullable=False),
        sa.Column("target_node_id", sa.Uuid(), nullable=False),
        sa.Column("edge_type", graph_edge_type, nullable=False),
        sa.Column("weight", sa.Numeric(), server_default=sa.text("1"), nullable=False),
        sa.Column("confidence", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("properties_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["source_node_id"], ["graph_nodes.id"]),
        sa.ForeignKeyConstraint(["target_node_id"], ["graph_nodes.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_node_id", "target_node_id", "edge_type", name="uq_graph_edges_source_target_type"),
    )
    op.create_index("ix_graph_edges_source_node_id", "graph_edges", ["source_node_id"])
    op.create_index("ix_graph_edges_target_node_id", "graph_edges", ["target_node_id"])
    op.create_index("ix_graph_edges_edge_type", "graph_edges", ["edge_type"])

    op.create_table(
        "graph_build_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("status", pipeline_run_status, server_default="queued", nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("nodes_created", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("edges_created", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_graph_build_runs_status", "graph_build_runs", ["status"])
    op.create_index("ix_graph_build_runs_started_at", "graph_build_runs", ["started_at"])

    op.create_table(
        "graph_retrieval_traces",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("query_type", graph_retrieval_query_type, nullable=False),
        sa.Column("query_payload", sa.JSON(), nullable=False),
        sa.Column("retrieved_node_ids", sa.JSON(), nullable=False),
        sa.Column("retrieved_edge_ids", sa.JSON(), nullable=False),
        sa.Column("evidence_ids", sa.JSON(), nullable=False),
        sa.Column("claim_ids", sa.JSON(), nullable=False),
        sa.Column("event_ids", sa.JSON(), nullable=False),
        sa.Column("source_ids", sa.JSON(), nullable=False),
        sa.Column("trace_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_graph_retrieval_traces_query_type", "graph_retrieval_traces", ["query_type"])
    op.create_index("ix_graph_retrieval_traces_created_at", "graph_retrieval_traces", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_graph_retrieval_traces_created_at", table_name="graph_retrieval_traces")
    op.drop_index("ix_graph_retrieval_traces_query_type", table_name="graph_retrieval_traces")
    op.drop_table("graph_retrieval_traces")

    op.drop_index("ix_graph_build_runs_started_at", table_name="graph_build_runs")
    op.drop_index("ix_graph_build_runs_status", table_name="graph_build_runs")
    op.drop_table("graph_build_runs")

    op.drop_index("ix_graph_edges_edge_type", table_name="graph_edges")
    op.drop_index("ix_graph_edges_target_node_id", table_name="graph_edges")
    op.drop_index("ix_graph_edges_source_node_id", table_name="graph_edges")
    op.drop_table("graph_edges")

    op.drop_index("ix_graph_nodes_ref_id", table_name="graph_nodes")
    op.drop_index("ix_graph_nodes_node_type", table_name="graph_nodes")
    op.drop_table("graph_nodes")
