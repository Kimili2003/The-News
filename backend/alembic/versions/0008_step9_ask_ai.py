"""Add Step 9 Ask AI trace tables.

Revision ID: 0008_step9_ask_ai
Revises: 0007_step8b_evidence_graph
Create Date: 2026-06-05
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0008_step9_ask_ai"
down_revision: str | None = "0007_step8b_evidence_graph"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ask_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("query_type", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default="running", nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("direct_answer_mode", sa.Text(), nullable=True),
        sa.Column("confidence_score", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("signal_score", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("graph_trace_id", sa.Uuid(), nullable=True),
        sa.Column("retrieval_trace_id", sa.Uuid(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["graph_trace_id"], ["graph_retrieval_traces.id"]),
        sa.ForeignKeyConstraint(["retrieval_trace_id"], ["graph_retrieval_traces.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ask_runs_query_type", "ask_runs", ["query_type"])
    op.create_index("ix_ask_runs_status", "ask_runs", ["status"])
    op.create_index("ix_ask_runs_started_at", "ask_runs", ["started_at"])
    op.create_index("ix_ask_runs_graph_trace_id", "ask_runs", ["graph_trace_id"])

    op.create_table(
        "ask_run_evidence",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("ask_run_id", sa.Uuid(), nullable=False),
        sa.Column("evidence_id", sa.Uuid(), nullable=True),
        sa.Column("claim_id", sa.Uuid(), nullable=True),
        sa.Column("source_id", sa.Uuid(), nullable=True),
        sa.Column("usage_type", sa.Text(), nullable=False),
        sa.Column("citation_valid", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("validation_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["ask_run_id"], ["ask_runs.id"]),
        sa.ForeignKeyConstraint(["claim_id"], ["claims.id"]),
        sa.ForeignKeyConstraint(["evidence_id"], ["evidence.id"]),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ask_run_evidence_ask_run_id", "ask_run_evidence", ["ask_run_id"])
    op.create_index("ix_ask_run_evidence_evidence_id", "ask_run_evidence", ["evidence_id"])
    op.create_index("ix_ask_run_evidence_usage_type", "ask_run_evidence", ["usage_type"])


def downgrade() -> None:
    op.drop_index("ix_ask_run_evidence_usage_type", table_name="ask_run_evidence")
    op.drop_index("ix_ask_run_evidence_evidence_id", table_name="ask_run_evidence")
    op.drop_index("ix_ask_run_evidence_ask_run_id", table_name="ask_run_evidence")
    op.drop_table("ask_run_evidence")

    op.drop_index("ix_ask_runs_graph_trace_id", table_name="ask_runs")
    op.drop_index("ix_ask_runs_started_at", table_name="ask_runs")
    op.drop_index("ix_ask_runs_status", table_name="ask_runs")
    op.drop_index("ix_ask_runs_query_type", table_name="ask_runs")
    op.drop_table("ask_runs")
