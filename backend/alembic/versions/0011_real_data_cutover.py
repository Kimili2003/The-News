"""Add Step 11.5 real-data cutover provenance.

Revision ID: 0011_real_data_cutover
Revises: 0010_watchlist_personalization
Create Date: 2026-06-05
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0011_real_data_cutover"
down_revision: str | None = "0010_watchlist_personalization"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

data_origin = sa.Enum(
    "seed",
    "fixture",
    "manual",
    "real_ingestion",
    "real_extraction",
    "review_approved",
    "imported",
    name="data_origin",
    native_enum=False,
    create_constraint=True,
)


def _add_origin(table_name: str, index_name: str) -> None:
    with op.batch_alter_table(table_name) as batch_op:
        batch_op.add_column(sa.Column("data_origin", data_origin, server_default="manual", nullable=False))
        batch_op.create_index(index_name, ["data_origin"])


def _drop_origin(table_name: str, index_name: str) -> None:
    with op.batch_alter_table(table_name) as batch_op:
        batch_op.drop_index(index_name)
        batch_op.drop_column("data_origin")


def _backfill_legacy_dev_seed_rows() -> None:
    op.execute("UPDATE raw_items SET data_origin = 'seed' WHERE title LIKE '[DEV SEED]%' OR raw_hash LIKE 'dev-seed-%'")
    op.execute("UPDATE events SET data_origin = 'seed' WHERE title LIKE '[DEV SEED]%'")
    op.execute("UPDATE entities SET data_origin = 'seed' WHERE name LIKE '[DEV SEED]%'")
    op.execute("UPDATE claims SET data_origin = 'seed' WHERE event_id IN (SELECT id FROM events WHERE data_origin = 'seed')")
    op.execute(
        """
        UPDATE evidence
        SET data_origin = 'seed'
        WHERE claim_id IN (SELECT id FROM claims WHERE data_origin = 'seed')
           OR raw_item_id IN (SELECT id FROM raw_items WHERE data_origin = 'seed')
        """
    )
    op.execute("UPDATE community_signals SET data_origin = 'seed' WHERE event_id IN (SELECT id FROM events WHERE data_origin = 'seed')")
    op.execute(
        """
        UPDATE timeline_items
        SET data_origin = 'seed'
        WHERE event_id IN (SELECT id FROM events WHERE data_origin = 'seed')
           OR raw_item_id IN (SELECT id FROM raw_items WHERE data_origin = 'seed')
           OR claim_id IN (SELECT id FROM claims WHERE data_origin = 'seed')
           OR evidence_id IN (SELECT id FROM evidence WHERE data_origin = 'seed')
        """
    )


def upgrade() -> None:
    _add_origin("raw_items", "ix_raw_items_data_origin")
    _add_origin("events", "ix_events_data_origin")
    _add_origin("claims", "ix_claims_data_origin")
    _add_origin("evidence", "ix_evidence_data_origin")
    _add_origin("entities", "ix_entities_data_origin")
    _add_origin("community_signals", "ix_community_signals_data_origin")
    _add_origin("timeline_items", "ix_timeline_items_data_origin")
    _backfill_legacy_dev_seed_rows()

    op.create_table(
        "ingestion_dry_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("fetched_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("duplicate_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("blocked_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("error_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("parameters", sa.JSON(), nullable=True),
        sa.Column("report", sa.JSON(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ingestion_dry_runs_created_at", "ingestion_dry_runs", ["created_at"])
    op.create_index("ix_ingestion_dry_runs_finished_at", "ingestion_dry_runs", ["finished_at"])

    op.create_table(
        "real_data_trials",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "queued", "running", "succeeded", "failed", "partial", name="pipeline_run_status", native_enum=False, create_constraint=True
            ),
            server_default="succeeded",
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("raw_items_inserted", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("duplicate_rate", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("extraction_sample_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("claim_support_accuracy", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("citation_correctness", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("unsupported_inference_rate", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("community_signal_as_fact_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("fake_graph_path_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("ask_ai_unsupported_answer_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("critical_findings_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_real_data_trials_started_at", "real_data_trials", ["started_at"])
    op.create_index("ix_real_data_trials_status", "real_data_trials", ["status"])


def downgrade() -> None:
    op.drop_index("ix_real_data_trials_status", table_name="real_data_trials")
    op.drop_index("ix_real_data_trials_started_at", table_name="real_data_trials")
    op.drop_table("real_data_trials")
    op.drop_index("ix_ingestion_dry_runs_finished_at", table_name="ingestion_dry_runs")
    op.drop_index("ix_ingestion_dry_runs_created_at", table_name="ingestion_dry_runs")
    op.drop_table("ingestion_dry_runs")
    _drop_origin("timeline_items", "ix_timeline_items_data_origin")
    _drop_origin("community_signals", "ix_community_signals_data_origin")
    _drop_origin("entities", "ix_entities_data_origin")
    _drop_origin("evidence", "ix_evidence_data_origin")
    _drop_origin("claims", "ix_claims_data_origin")
    _drop_origin("events", "ix_events_data_origin")
    _drop_origin("raw_items", "ix_raw_items_data_origin")
