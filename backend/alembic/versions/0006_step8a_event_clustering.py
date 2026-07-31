"""Add Step 8A event clustering candidates and timeline typing.

Revision ID: 0006_step8a_event_clustering
Revises: 0005_step7_scoring
Create Date: 2026-06-04
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006_step8a_event_clustering"
down_revision: str | None = "0005_step7_scoring"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

event_status = sa.Enum(
    "weak_signal",
    "reported",
    "confirmed",
    "disputed",
    "debunked",
    "resolved",
    "developing",
    name="event_status",
    native_enum=False,
    create_constraint=True,
)
event_candidate_review_status = sa.Enum(
    "pending",
    "approved",
    "rejected",
    "needs_revision",
    "merged",
    name="event_candidate_review_status",
    native_enum=False,
    create_constraint=True,
)
pipeline_run_status = sa.Enum(
    "queued", "running", "succeeded", "failed", "partial", name="pipeline_run_status", native_enum=False, create_constraint=True
)
pipeline_step_status = sa.Enum(
    "pending", "running", "succeeded", "failed", "skipped", name="pipeline_step_status", native_enum=False, create_constraint=True
)


def upgrade() -> None:
    op.add_column("timeline_items", sa.Column("timeline_type", sa.Text(), nullable=True))

    op.create_table(
        "event_candidates",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("status", event_status, server_default="developing", nullable=False),
        sa.Column("cluster_confidence", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("candidate_reason", sa.Text(), nullable=True),
        sa.Column("source_diversity_score", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("entity_overlap_score", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("claim_overlap_score", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("time_window_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("time_window_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_status", event_candidate_review_status, server_default="pending", nullable=False),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_event_candidates_review_status", "event_candidates", ["review_status"])
    op.create_index("ix_event_candidates_status", "event_candidates", ["status"])
    op.create_index("ix_event_candidates_time_window", "event_candidates", ["time_window_start", "time_window_end"])

    op.create_table(
        "event_candidate_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("event_candidate_id", sa.Uuid(), nullable=False),
        sa.Column("raw_item_id", sa.Uuid(), nullable=False),
        sa.Column("claim_id", sa.Uuid(), nullable=True),
        sa.Column("relevance_score", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["claim_id"], ["claims.id"]),
        sa.ForeignKeyConstraint(["event_candidate_id"], ["event_candidates.id"]),
        sa.ForeignKeyConstraint(["raw_item_id"], ["raw_items.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_event_candidate_items_candidate_id", "event_candidate_items", ["event_candidate_id"])
    op.create_index("ix_event_candidate_items_raw_item_id", "event_candidate_items", ["raw_item_id"])
    op.create_index("ix_event_candidate_items_claim_id", "event_candidate_items", ["claim_id"])

    op.create_table(
        "clustering_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("status", pipeline_run_status, server_default="queued", nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("raw_items_processed", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("claims_processed", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("candidates_created", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_clustering_runs_status", "clustering_runs", ["status"])
    op.create_index("ix_clustering_runs_started_at", "clustering_runs", ["started_at"])

    op.create_table(
        "clustering_run_steps",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("clustering_run_id", sa.Uuid(), nullable=False),
        sa.Column("step_name", sa.Text(), nullable=False),
        sa.Column("status", pipeline_step_status, server_default="pending", nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True),
        sa.Column("items_processed", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["clustering_run_id"], ["clustering_runs.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_clustering_run_steps_run_id", "clustering_run_steps", ["clustering_run_id"])
    op.create_index("ix_clustering_run_steps_step_name", "clustering_run_steps", ["step_name"])
    op.create_index("ix_clustering_run_steps_status", "clustering_run_steps", ["status"])


def downgrade() -> None:
    op.drop_index("ix_clustering_run_steps_status", table_name="clustering_run_steps")
    op.drop_index("ix_clustering_run_steps_step_name", table_name="clustering_run_steps")
    op.drop_index("ix_clustering_run_steps_run_id", table_name="clustering_run_steps")
    op.drop_table("clustering_run_steps")

    op.drop_index("ix_clustering_runs_started_at", table_name="clustering_runs")
    op.drop_index("ix_clustering_runs_status", table_name="clustering_runs")
    op.drop_table("clustering_runs")

    op.drop_index("ix_event_candidate_items_claim_id", table_name="event_candidate_items")
    op.drop_index("ix_event_candidate_items_raw_item_id", table_name="event_candidate_items")
    op.drop_index("ix_event_candidate_items_candidate_id", table_name="event_candidate_items")
    op.drop_table("event_candidate_items")

    op.drop_index("ix_event_candidates_time_window", table_name="event_candidates")
    op.drop_index("ix_event_candidates_status", table_name="event_candidates")
    op.drop_index("ix_event_candidates_review_status", table_name="event_candidates")
    op.drop_table("event_candidates")

    op.drop_column("timeline_items", "timeline_type")
