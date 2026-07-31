"""Add source-aware extraction review pipeline.

Revision ID: 0004_extraction_review_pipeline
Revises: 0003_source_aware_ingestion
Create Date: 2026-06-04
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004_extraction_review_pipeline"
down_revision: str | None = "0003_source_aware_ingestion"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

extraction_review_type = sa.Enum(
    "entity",
    "claim",
    "evidence_link",
    "contradiction",
    "evidence_gap",
    name="extraction_review_type",
    native_enum=False,
    create_constraint=True,
)
extraction_review_status = sa.Enum(
    "pending",
    "approved",
    "rejected",
    "needs_revision",
    "auto_approved",
    name="extraction_review_status",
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
    op.create_table(
        "extraction_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("raw_item_id", sa.Uuid(), nullable=False),
        sa.Column("status", pipeline_run_status, server_default="queued", nullable=False),
        sa.Column("provider_name", sa.Text(), nullable=True),
        sa.Column("model_name", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("input_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("output_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("error_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["raw_item_id"], ["raw_items.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_extraction_runs_raw_item_id", "extraction_runs", ["raw_item_id"])
    op.create_index("ix_extraction_runs_status", "extraction_runs", ["status"])
    op.create_index("ix_extraction_runs_started_at", "extraction_runs", ["started_at"])

    op.create_table(
        "extraction_run_steps",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("step_name", sa.Text(), nullable=False),
        sa.Column("status", pipeline_step_status, server_default="pending", nullable=False),
        sa.Column("input_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("output_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("error_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["extraction_runs.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_extraction_run_steps_run_id", "extraction_run_steps", ["run_id"])
    op.create_index("ix_extraction_run_steps_step_name", "extraction_run_steps", ["step_name"])
    op.create_index("ix_extraction_run_steps_status", "extraction_run_steps", ["status"])

    op.create_table(
        "extraction_review_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("raw_item_id", sa.Uuid(), nullable=False),
        sa.Column("review_type", extraction_review_type, nullable=False),
        sa.Column("status", extraction_review_status, server_default="pending", nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("validation_errors", sa.JSON(), nullable=True),
        sa.Column("reviewer_notes", sa.Text(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revised_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("entity_id", sa.Uuid(), nullable=True),
        sa.Column("claim_id", sa.Uuid(), nullable=True),
        sa.Column("evidence_id", sa.Uuid(), nullable=True),
        sa.Column("evidence_gap_id", sa.Uuid(), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["claim_id"], ["claims.id"]),
        sa.ForeignKeyConstraint(["entity_id"], ["entities.id"]),
        sa.ForeignKeyConstraint(["evidence_gap_id"], ["evidence_gaps.id"]),
        sa.ForeignKeyConstraint(["evidence_id"], ["evidence.id"]),
        sa.ForeignKeyConstraint(["raw_item_id"], ["raw_items.id"]),
        sa.ForeignKeyConstraint(["run_id"], ["extraction_runs.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_extraction_review_items_run_id", "extraction_review_items", ["run_id"])
    op.create_index("ix_extraction_review_items_raw_item_id", "extraction_review_items", ["raw_item_id"])
    op.create_index("ix_extraction_review_items_review_type", "extraction_review_items", ["review_type"])
    op.create_index("ix_extraction_review_items_status", "extraction_review_items", ["status"])


def downgrade() -> None:
    op.drop_index("ix_extraction_review_items_status", table_name="extraction_review_items")
    op.drop_index("ix_extraction_review_items_review_type", table_name="extraction_review_items")
    op.drop_index("ix_extraction_review_items_raw_item_id", table_name="extraction_review_items")
    op.drop_index("ix_extraction_review_items_run_id", table_name="extraction_review_items")
    op.drop_table("extraction_review_items")

    op.drop_index("ix_extraction_run_steps_status", table_name="extraction_run_steps")
    op.drop_index("ix_extraction_run_steps_step_name", table_name="extraction_run_steps")
    op.drop_index("ix_extraction_run_steps_run_id", table_name="extraction_run_steps")
    op.drop_table("extraction_run_steps")

    op.drop_index("ix_extraction_runs_started_at", table_name="extraction_runs")
    op.drop_index("ix_extraction_runs_status", table_name="extraction_runs")
    op.drop_index("ix_extraction_runs_raw_item_id", table_name="extraction_runs")
    op.drop_table("extraction_runs")
