"""Add source-aware ingestion pipeline state.

Revision ID: 0003_source_aware_ingestion
Revises: 0002_source_intelligence_layer
Create Date: 2026-06-04
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003_source_aware_ingestion"
down_revision: str | None = "0002_source_intelligence_layer"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

pipeline_job_type = sa.Enum("fetch_sources", name="pipeline_job_type", native_enum=False, create_constraint=True)
pipeline_run_status = sa.Enum(
    "queued", "running", "succeeded", "failed", "partial", name="pipeline_run_status", native_enum=False, create_constraint=True
)
pipeline_step_status = sa.Enum(
    "pending", "running", "succeeded", "failed", "skipped", name="pipeline_step_status", native_enum=False, create_constraint=True
)
raw_item_review_status = sa.Enum(
    "pending",
    "reviewed",
    "ignored",
    "event_candidate_created",
    "attached_to_event",
    name="raw_item_review_status",
    native_enum=False,
    create_constraint=True,
)


def upgrade() -> None:
    op.create_table(
        "pipeline_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("job_type", pipeline_job_type, nullable=False),
        sa.Column("status", pipeline_run_status, server_default="queued", nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("fetched_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("inserted_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("duplicate_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("skipped_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("failed_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("parameters", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_pipeline_runs_job_type", "pipeline_runs", ["job_type"])
    op.create_index("ix_pipeline_runs_status", "pipeline_runs", ["status"])
    op.create_index("ix_pipeline_runs_started_at", "pipeline_runs", ["started_at"])

    op.add_column("raw_items", sa.Column("canonical_url", sa.Text(), nullable=True))
    op.add_column("raw_items", sa.Column("content_hash", sa.Text(), nullable=True))
    op.add_column("raw_items", sa.Column("ingestion_metadata", sa.JSON(), nullable=True))
    op.add_column("raw_items", sa.Column("review_status", raw_item_review_status, server_default="pending", nullable=False))
    op.add_column("raw_items", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("raw_items", sa.Column("review_notes", sa.Text(), nullable=True))
    op.add_column("raw_items", sa.Column("ignored_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("raw_items", sa.Column("duplicate_of_raw_item_id", sa.Uuid(), nullable=True))
    op.add_column("raw_items", sa.Column("pipeline_run_id", sa.Uuid(), nullable=True))
    op.create_foreign_key("fk_raw_items_duplicate_of_raw_item_id_raw_items", "raw_items", "raw_items", ["duplicate_of_raw_item_id"], ["id"])
    op.create_foreign_key("fk_raw_items_pipeline_run_id_pipeline_runs", "raw_items", "pipeline_runs", ["pipeline_run_id"], ["id"])
    op.create_index("ix_raw_items_canonical_url", "raw_items", ["canonical_url"])
    op.create_index("ix_raw_items_content_hash", "raw_items", ["content_hash"])
    op.create_index("ix_raw_items_review_status", "raw_items", ["review_status"])
    op.create_index("ix_raw_items_pipeline_run_id", "raw_items", ["pipeline_run_id"])

    op.create_table(
        "pipeline_step_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("step_name", sa.Text(), nullable=False),
        sa.Column("status", pipeline_step_status, server_default="pending", nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=True),
        sa.Column("input_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("output_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("error_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["pipeline_runs.id"]),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_pipeline_step_logs_run_id", "pipeline_step_logs", ["run_id"])
    op.create_index("ix_pipeline_step_logs_step_name", "pipeline_step_logs", ["step_name"])
    op.create_index("ix_pipeline_step_logs_status", "pipeline_step_logs", ["status"])


def downgrade() -> None:
    op.drop_index("ix_pipeline_step_logs_status", table_name="pipeline_step_logs")
    op.drop_index("ix_pipeline_step_logs_step_name", table_name="pipeline_step_logs")
    op.drop_index("ix_pipeline_step_logs_run_id", table_name="pipeline_step_logs")
    op.drop_table("pipeline_step_logs")

    op.drop_index("ix_raw_items_pipeline_run_id", table_name="raw_items")
    op.drop_index("ix_raw_items_review_status", table_name="raw_items")
    op.drop_index("ix_raw_items_content_hash", table_name="raw_items")
    op.drop_index("ix_raw_items_canonical_url", table_name="raw_items")
    op.drop_constraint("fk_raw_items_pipeline_run_id_pipeline_runs", "raw_items", type_="foreignkey")
    op.drop_constraint("fk_raw_items_duplicate_of_raw_item_id_raw_items", "raw_items", type_="foreignkey")
    op.drop_column("raw_items", "pipeline_run_id")
    op.drop_column("raw_items", "duplicate_of_raw_item_id")
    op.drop_column("raw_items", "ignored_at")
    op.drop_column("raw_items", "review_notes")
    op.drop_column("raw_items", "reviewed_at")
    op.drop_column("raw_items", "review_status")
    op.drop_column("raw_items", "ingestion_metadata")
    op.drop_column("raw_items", "content_hash")
    op.drop_column("raw_items", "canonical_url")

    op.drop_index("ix_pipeline_runs_started_at", table_name="pipeline_runs")
    op.drop_index("ix_pipeline_runs_status", table_name="pipeline_runs")
    op.drop_index("ix_pipeline_runs_job_type", table_name="pipeline_runs")
    op.drop_table("pipeline_runs")
