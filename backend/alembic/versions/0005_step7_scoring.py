"""Add Step 7 scoring runs and explanations.

Revision ID: 0005_step7_scoring
Revises: 0004_extraction_review_pipeline
Create Date: 2026-06-04
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005_step7_scoring"
down_revision: str | None = "0004_extraction_review_pipeline"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

pipeline_run_status = sa.Enum(
    "queued", "running", "succeeded", "failed", "partial", name="pipeline_run_status", native_enum=False, create_constraint=True
)
pipeline_step_status = sa.Enum(
    "pending", "running", "succeeded", "failed", "skipped", name="pipeline_step_status", native_enum=False, create_constraint=True
)


def upgrade() -> None:
    op.create_table(
        "scoring_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("target_type", sa.Text(), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=True),
        sa.Column("status", pipeline_run_status, server_default="queued", nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("claims_scored", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("events_updated", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_scoring_runs_target", "scoring_runs", ["target_type", "target_id"])
    op.create_index("ix_scoring_runs_status", "scoring_runs", ["status"])
    op.create_index("ix_scoring_runs_started_at", "scoring_runs", ["started_at"])

    op.create_table(
        "scoring_run_steps",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("scoring_run_id", sa.Uuid(), nullable=False),
        sa.Column("step_name", sa.Text(), nullable=False),
        sa.Column("status", pipeline_step_status, server_default="pending", nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True),
        sa.Column("items_processed", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["scoring_run_id"], ["scoring_runs.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_scoring_run_steps_scoring_run_id", "scoring_run_steps", ["scoring_run_id"])
    op.create_index("ix_scoring_run_steps_step_name", "scoring_run_steps", ["step_name"])
    op.create_index("ix_scoring_run_steps_status", "scoring_run_steps", ["status"])

    op.create_table(
        "score_explanations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("target_type", sa.Text(), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("confidence_score", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("signal_score", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("components_json", sa.JSON(), nullable=False),
        sa.Column("reasons_json", sa.JSON(), nullable=False),
        sa.Column("limitations_json", sa.JSON(), nullable=False),
        sa.Column("evidence_gaps_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_score_explanations_target", "score_explanations", ["target_type", "target_id"])
    op.create_index("ix_score_explanations_created_at", "score_explanations", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_score_explanations_created_at", table_name="score_explanations")
    op.drop_index("ix_score_explanations_target", table_name="score_explanations")
    op.drop_table("score_explanations")

    op.drop_index("ix_scoring_run_steps_status", table_name="scoring_run_steps")
    op.drop_index("ix_scoring_run_steps_step_name", table_name="scoring_run_steps")
    op.drop_index("ix_scoring_run_steps_scoring_run_id", table_name="scoring_run_steps")
    op.drop_table("scoring_run_steps")

    op.drop_index("ix_scoring_runs_started_at", table_name="scoring_runs")
    op.drop_index("ix_scoring_runs_status", table_name="scoring_runs")
    op.drop_index("ix_scoring_runs_target", table_name="scoring_runs")
    op.drop_table("scoring_runs")
