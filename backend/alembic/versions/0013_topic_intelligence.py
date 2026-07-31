"""Add topic intelligence workflow tables.

Revision ID: 0013_topic_intelligence
Revises: 0012_watchlist_item_updated_at
Create Date: 2026-06-05
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0013_topic_intelligence"
down_revision: str | None = "0012_watchlist_item_updated_at"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

topic_run_status = sa.Enum(
    "pending",
    "planning",
    "discovering_sources",
    "ingesting",
    "extracting",
    "scoring",
    "clustering",
    "building_graph",
    "generating_report",
    "evaluating",
    "needs_review",
    "completed",
    "failed",
    "partial_success",
    name="topic_run_status",
    native_enum=False,
    create_constraint=True,
)


def upgrade() -> None:
    op.create_table(
        "topic_runs",
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("topic", sa.Text(), nullable=False),
        sa.Column("normalized_topic", sa.Text(), nullable=False),
        sa.Column("language", sa.Text(), server_default="unknown", nullable=False),
        sa.Column("status", topic_run_status, server_default="pending", nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("query_plan_id", sa.Uuid(), nullable=True),
        sa.Column("source_plan_id", sa.Uuid(), nullable=True),
        sa.Column("raw_items_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("claims_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("evidence_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("events_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("graph_nodes_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("graph_edges_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("final_report_id", sa.Uuid(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_topic_runs_status", "topic_runs", ["status"])
    op.create_index("ix_topic_runs_created_at", "topic_runs", ["created_at"])

    op.create_table(
        "query_plans",
        sa.Column("topic_run_id", sa.Uuid(), nullable=False),
        sa.Column("original_query", sa.Text(), nullable=False),
        sa.Column("normalized_query", sa.Text(), nullable=False),
        sa.Column("expanded_queries", sa.JSON(), nullable=False),
        sa.Column("language_variants", sa.JSON(), nullable=False),
        sa.Column("entity_hints", sa.JSON(), nullable=False),
        sa.Column("topic_category", sa.Text(), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["topic_run_id"], ["topic_runs.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_query_plans_topic_run_id", "query_plans", ["topic_run_id"], unique=True)

    op.create_table(
        "source_plans",
        sa.Column("topic_run_id", sa.Uuid(), nullable=False),
        sa.Column("allowed_source_ids", sa.JSON(), nullable=False),
        sa.Column("blocked_source_ids", sa.JSON(), nullable=False),
        sa.Column("source_types", sa.JSON(), nullable=False),
        sa.Column("policy_reasons", sa.JSON(), nullable=False),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["topic_run_id"], ["topic_runs.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_source_plans_topic_run_id", "source_plans", ["topic_run_id"], unique=True)

    op.create_table(
        "topic_run_raw_items",
        sa.Column("topic_run_id", sa.Uuid(), nullable=False),
        sa.Column("raw_item_id", sa.Uuid(), nullable=False),
        sa.Column("relevance_score", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("discovery_query", sa.Text(), nullable=True),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["raw_item_id"], ["raw_items.id"]),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"]),
        sa.ForeignKeyConstraint(["topic_run_id"], ["topic_runs.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("topic_run_id", "raw_item_id", name="uq_topic_run_raw_item"),
    )
    op.create_index("ix_topic_run_raw_items_topic_run_id", "topic_run_raw_items", ["topic_run_id"])
    op.create_index("ix_topic_run_raw_items_raw_item_id", "topic_run_raw_items", ["raw_item_id"])

    op.create_table(
        "topic_run_events",
        sa.Column("topic_run_id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("relevance_score", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["topic_run_id"], ["topic_runs.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("topic_run_id", "event_id", name="uq_topic_run_event"),
    )
    op.create_index("ix_topic_run_events_topic_run_id", "topic_run_events", ["topic_run_id"])
    op.create_index("ix_topic_run_events_event_id", "topic_run_events", ["event_id"])

    op.create_table(
        "topic_run_claims",
        sa.Column("topic_run_id", sa.Uuid(), nullable=False),
        sa.Column("claim_id", sa.Uuid(), nullable=False),
        sa.Column("relevance_score", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["claim_id"], ["claims.id"]),
        sa.ForeignKeyConstraint(["topic_run_id"], ["topic_runs.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("topic_run_id", "claim_id", name="uq_topic_run_claim"),
    )
    op.create_index("ix_topic_run_claims_topic_run_id", "topic_run_claims", ["topic_run_id"])
    op.create_index("ix_topic_run_claims_claim_id", "topic_run_claims", ["claim_id"])

    op.create_table(
        "intelligence_reports",
        sa.Column("topic_run_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("executive_summary", sa.Text(), nullable=False),
        sa.Column("confirmed_findings", sa.JSON(), nullable=False),
        sa.Column("reported_claims", sa.JSON(), nullable=False),
        sa.Column("community_signals", sa.JSON(), nullable=False),
        sa.Column("disputed_points", sa.JSON(), nullable=False),
        sa.Column("evidence_gaps", sa.JSON(), nullable=False),
        sa.Column("key_entities", sa.JSON(), nullable=False),
        sa.Column("timeline_summary", sa.JSON(), nullable=False),
        sa.Column("graph_summary", sa.JSON(), nullable=False),
        sa.Column("source_summary", sa.JSON(), nullable=False),
        sa.Column("confidence_summary", sa.JSON(), nullable=False),
        sa.Column("signal_summary", sa.JSON(), nullable=False),
        sa.Column("limitations", sa.JSON(), nullable=False),
        sa.Column("citations", sa.JSON(), nullable=False),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["topic_run_id"], ["topic_runs.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_intelligence_reports_topic_run_id", "intelligence_reports", ["topic_run_id"], unique=True)

    op.create_table(
        "topic_graph_views",
        sa.Column("topic_run_id", sa.Uuid(), nullable=False),
        sa.Column("graph_build_run_id", sa.Uuid(), nullable=True),
        sa.Column("nodes_json", sa.JSON(), nullable=False),
        sa.Column("edges_json", sa.JSON(), nullable=False),
        sa.Column("layout_json", sa.JSON(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["graph_build_run_id"], ["graph_build_runs.id"]),
        sa.ForeignKeyConstraint(["topic_run_id"], ["topic_runs.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_topic_graph_views_topic_run_id", "topic_graph_views", ["topic_run_id"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_topic_graph_views_topic_run_id", table_name="topic_graph_views")
    op.drop_table("topic_graph_views")
    op.drop_index("ix_intelligence_reports_topic_run_id", table_name="intelligence_reports")
    op.drop_table("intelligence_reports")
    op.drop_index("ix_topic_run_claims_claim_id", table_name="topic_run_claims")
    op.drop_index("ix_topic_run_claims_topic_run_id", table_name="topic_run_claims")
    op.drop_table("topic_run_claims")
    op.drop_index("ix_topic_run_events_event_id", table_name="topic_run_events")
    op.drop_index("ix_topic_run_events_topic_run_id", table_name="topic_run_events")
    op.drop_table("topic_run_events")
    op.drop_index("ix_topic_run_raw_items_raw_item_id", table_name="topic_run_raw_items")
    op.drop_index("ix_topic_run_raw_items_topic_run_id", table_name="topic_run_raw_items")
    op.drop_table("topic_run_raw_items")
    op.drop_index("ix_source_plans_topic_run_id", table_name="source_plans")
    op.drop_table("source_plans")
    op.drop_index("ix_query_plans_topic_run_id", table_name="query_plans")
    op.drop_table("query_plans")
    op.drop_index("ix_topic_runs_created_at", table_name="topic_runs")
    op.drop_index("ix_topic_runs_status", table_name="topic_runs")
    op.drop_table("topic_runs")
