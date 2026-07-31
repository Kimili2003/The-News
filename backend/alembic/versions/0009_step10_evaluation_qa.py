"""Add Step 10 evaluation and QA tables.

Revision ID: 0009_step10_evaluation_qa
Revises: 0008_step9_ask_ai
Create Date: 2026-06-05
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0009_step10_evaluation_qa"
down_revision: str | None = "0008_step9_ask_ai"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

pipeline_run_status = sa.Enum(
    "queued", "running", "succeeded", "failed", "partial", name="pipeline_run_status", native_enum=False, create_constraint=True
)
evaluation_sample_type = sa.Enum(
    "event_clustering",
    "claim_extraction",
    "evidence_linking",
    "citation_correctness",
    "ask_answer",
    "graph_retrieval",
    "confidence_scoring",
    "signal_scoring",
    "source_policy",
    "contradiction_detection",
    name="evaluation_sample_type",
    native_enum=False,
    create_constraint=True,
)
evaluation_target_type = sa.Enum(
    "event",
    "claim",
    "evidence",
    "ask_run",
    "graph_trace",
    "source",
    "pipeline_run",
    name="evaluation_target_type",
    native_enum=False,
    create_constraint=True,
)
evaluation_sample_status = sa.Enum(
    "pending",
    "reviewed",
    "failed",
    "passed",
    "needs_fix",
    "ignored",
    name="evaluation_sample_status",
    native_enum=False,
    create_constraint=True,
)
evaluation_evaluator_type = sa.Enum(
    "automated", "manual", "hybrid", name="evaluation_evaluator_type", native_enum=False, create_constraint=True
)
qa_finding_severity = sa.Enum("low", "medium", "high", "critical", name="qa_finding_severity", native_enum=False, create_constraint=True)
qa_finding_category = sa.Enum(
    "fake_implementation",
    "unsupported_claim",
    "invalid_citation",
    "source_policy_violation",
    "community_signal_as_fact",
    "confidence_signal_mix",
    "graph_path_invalid",
    "ask_hallucination",
    "missing_test",
    "api_contract_mismatch",
    "frontend_misrepresentation",
    "scoring_error",
    "evidence_gap_hidden",
    "contradiction_hidden",
    name="qa_finding_category",
    native_enum=False,
    create_constraint=True,
)
qa_finding_status = sa.Enum("open", "resolved", "ignored", name="qa_finding_status", native_enum=False, create_constraint=True)


def upgrade() -> None:
    op.create_table(
        "evaluation_samples",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sample_type", evaluation_sample_type, nullable=False),
        sa.Column("target_type", evaluation_target_type, nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=True),
        sa.Column("event_id", sa.Uuid(), nullable=True),
        sa.Column("claim_id", sa.Uuid(), nullable=True),
        sa.Column("evidence_id", sa.Uuid(), nullable=True),
        sa.Column("ask_run_id", sa.Uuid(), nullable=True),
        sa.Column("graph_trace_id", sa.Uuid(), nullable=True),
        sa.Column("status", evaluation_sample_status, server_default="pending", nullable=False),
        sa.Column("assigned_to", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(["ask_run_id"], ["ask_runs.id"]),
        sa.ForeignKeyConstraint(["claim_id"], ["claims.id"]),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["evidence_id"], ["evidence.id"]),
        sa.ForeignKeyConstraint(["graph_trace_id"], ["graph_retrieval_traces.id"]),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_evaluation_samples_sample_type", "evaluation_samples", ["sample_type"])
    op.create_index("ix_evaluation_samples_target", "evaluation_samples", ["target_type", "target_id"])
    op.create_index("ix_evaluation_samples_status", "evaluation_samples", ["status"])
    op.create_index("ix_evaluation_samples_created_at", "evaluation_samples", ["created_at"])

    op.create_table(
        "evaluation_results",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sample_id", sa.Uuid(), nullable=False),
        sa.Column("metric_name", sa.Text(), nullable=False),
        sa.Column("score", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("passed", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("evaluator_type", evaluation_evaluator_type, server_default="automated", nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(["sample_id"], ["evaluation_samples.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_evaluation_results_sample_id", "evaluation_results", ["sample_id"])
    op.create_index("ix_evaluation_results_metric_name", "evaluation_results", ["metric_name"])
    op.create_index("ix_evaluation_results_passed", "evaluation_results", ["passed"])
    op.create_index("ix_evaluation_results_created_at", "evaluation_results", ["created_at"])

    op.create_table(
        "evaluation_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("run_type", sa.Text(), nullable=False),
        sa.Column("status", pipeline_run_status, server_default="running", nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("samples_created", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("samples_evaluated", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("pass_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("fail_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_evaluation_runs_run_type", "evaluation_runs", ["run_type"])
    op.create_index("ix_evaluation_runs_status", "evaluation_runs", ["status"])
    op.create_index("ix_evaluation_runs_started_at", "evaluation_runs", ["started_at"])

    op.create_table(
        "qa_findings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("severity", qa_finding_severity, nullable=False),
        sa.Column("category", qa_finding_category, nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("affected_file", sa.Text(), nullable=True),
        sa.Column("affected_object_type", sa.Text(), nullable=True),
        sa.Column("affected_object_id", sa.Uuid(), nullable=True),
        sa.Column("status", qa_finding_status, server_default="open", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution_notes", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_qa_findings_severity", "qa_findings", ["severity"])
    op.create_index("ix_qa_findings_category", "qa_findings", ["category"])
    op.create_index("ix_qa_findings_status", "qa_findings", ["status"])
    op.create_index("ix_qa_findings_created_at", "qa_findings", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_qa_findings_created_at", table_name="qa_findings")
    op.drop_index("ix_qa_findings_status", table_name="qa_findings")
    op.drop_index("ix_qa_findings_category", table_name="qa_findings")
    op.drop_index("ix_qa_findings_severity", table_name="qa_findings")
    op.drop_table("qa_findings")

    op.drop_index("ix_evaluation_runs_started_at", table_name="evaluation_runs")
    op.drop_index("ix_evaluation_runs_status", table_name="evaluation_runs")
    op.drop_index("ix_evaluation_runs_run_type", table_name="evaluation_runs")
    op.drop_table("evaluation_runs")

    op.drop_index("ix_evaluation_results_created_at", table_name="evaluation_results")
    op.drop_index("ix_evaluation_results_passed", table_name="evaluation_results")
    op.drop_index("ix_evaluation_results_metric_name", table_name="evaluation_results")
    op.drop_index("ix_evaluation_results_sample_id", table_name="evaluation_results")
    op.drop_table("evaluation_results")

    op.drop_index("ix_evaluation_samples_created_at", table_name="evaluation_samples")
    op.drop_index("ix_evaluation_samples_status", table_name="evaluation_samples")
    op.drop_index("ix_evaluation_samples_target", table_name="evaluation_samples")
    op.drop_index("ix_evaluation_samples_sample_type", table_name="evaluation_samples")
    op.drop_table("evaluation_samples")
