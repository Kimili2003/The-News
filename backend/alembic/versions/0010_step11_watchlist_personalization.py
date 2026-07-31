"""Add Step 11 watchlist personalization tables.

Revision ID: 0010_watchlist_personalization
Revises: 0009_step10_evaluation_qa
Create Date: 2026-06-05
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0010_watchlist_personalization"
down_revision: str | None = "0009_step10_evaluation_qa"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

watchlist_match_mode = sa.Enum(
    "exact",
    "alias",
    "semantic",
    "source",
    "entity_graph",
    "topic_keyword",
    name="watchlist_match_mode",
    native_enum=False,
    create_constraint=True,
)
watchlist_matched_object_type = sa.Enum(
    "event", "claim", "evidence", "entity", "source", name="watchlist_matched_object_type", native_enum=False, create_constraint=True
)
watchlist_target_type = sa.Enum(
    "entity",
    "company",
    "person",
    "policy",
    "topic",
    "source",
    "technology",
    "paper",
    "lab",
    "region",
    "product",
    "model",
    "repo",
    "organization",
    name="watchlist_target_type",
    native_enum=False,
    create_constraint=True,
)


def upgrade() -> None:
    op.drop_constraint(op.f("ck_watchlist_items_watchlist_target_type"), "watchlist_items", type_="check")
    op.create_check_constraint(
        op.f("ck_watchlist_items_watchlist_target_type"),
        "watchlist_items",
        "target_type IN ('entity', 'company', 'person', 'policy', 'topic', 'source', 'technology', 'paper', 'lab', 'region', 'product', 'model', 'repo', 'organization')",
    )
    with op.batch_alter_table("watchlist_items") as batch_op:
        batch_op.add_column(sa.Column("match_mode", watchlist_match_mode, server_default="exact", nullable=False))
        batch_op.add_column(sa.Column("target_entity_id", sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column("target_source_id", sa.Uuid(), nullable=True))
        batch_op.create_foreign_key("fk_watchlist_items_target_entity_id_entities", "entities", ["target_entity_id"], ["id"])
        batch_op.create_foreign_key("fk_watchlist_items_target_source_id_sources", "sources", ["target_source_id"], ["id"])
        batch_op.create_index("ix_watchlist_items_watchlist_id", ["watchlist_id"])
        batch_op.create_index("ix_watchlist_items_target_type", ["target_type"])
        batch_op.create_index("ix_watchlist_items_entity_id", ["entity_id"])
        batch_op.create_index("ix_watchlist_items_source_id", ["source_id"])

    op.create_table(
        "watchlist_preferences",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("watchlist_id", sa.Uuid(), nullable=False),
        sa.Column("min_confidence", sa.Numeric(), nullable=True),
        sa.Column("min_signal", sa.Numeric(), nullable=True),
        sa.Column("include_community_signals", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("include_disputed_claims", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("include_evidence_gaps", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("preferred_source_types", sa.JSON(), nullable=True),
        sa.Column("muted_source_types", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["watchlist_id"], ["watchlists.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_watchlist_preferences_watchlist_id", "watchlist_preferences", ["watchlist_id"], unique=True)

    op.create_table(
        "watchlist_matches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("watchlist_id", sa.Uuid(), nullable=False),
        sa.Column("watchlist_item_id", sa.Uuid(), nullable=False),
        sa.Column("target_type", watchlist_target_type, nullable=False),
        sa.Column("target_value", sa.Text(), nullable=False),
        sa.Column("matched_object_type", watchlist_matched_object_type, nullable=False),
        sa.Column("matched_object_id", sa.Uuid(), nullable=False),
        sa.Column("match_mode", watchlist_match_mode, nullable=False),
        sa.Column("match_score", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("match_reasons", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["watchlist_id"], ["watchlists.id"]),
        sa.ForeignKeyConstraint(["watchlist_item_id"], ["watchlist_items.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("watchlist_item_id", "matched_object_type", "matched_object_id", name="uq_watchlist_match_object"),
    )
    op.create_index("ix_watchlist_matches_watchlist_id", "watchlist_matches", ["watchlist_id"])
    op.create_index("ix_watchlist_matches_item_id", "watchlist_matches", ["watchlist_item_id"])
    op.create_index("ix_watchlist_matches_object", "watchlist_matches", ["matched_object_type", "matched_object_id"])

    op.create_table(
        "personalization_audit_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("watchlist_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["watchlist_id"], ["watchlists.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_personalization_audit_logs_watchlist_id", "personalization_audit_logs", ["watchlist_id"])


def downgrade() -> None:
    op.drop_index("ix_personalization_audit_logs_watchlist_id", table_name="personalization_audit_logs")
    op.drop_table("personalization_audit_logs")
    op.drop_index("ix_watchlist_matches_object", table_name="watchlist_matches")
    op.drop_index("ix_watchlist_matches_item_id", table_name="watchlist_matches")
    op.drop_index("ix_watchlist_matches_watchlist_id", table_name="watchlist_matches")
    op.drop_table("watchlist_matches")
    op.drop_index("ix_watchlist_preferences_watchlist_id", table_name="watchlist_preferences")
    op.drop_table("watchlist_preferences")
    with op.batch_alter_table("watchlist_items") as batch_op:
        batch_op.drop_index("ix_watchlist_items_source_id")
        batch_op.drop_index("ix_watchlist_items_entity_id")
        batch_op.drop_index("ix_watchlist_items_target_type")
        batch_op.drop_index("ix_watchlist_items_watchlist_id")
        batch_op.drop_constraint("fk_watchlist_items_target_source_id_sources", type_="foreignkey")
        batch_op.drop_constraint("fk_watchlist_items_target_entity_id_entities", type_="foreignkey")
        batch_op.drop_column("target_source_id")
        batch_op.drop_column("target_entity_id")
        batch_op.drop_column("match_mode")
    op.drop_constraint(op.f("ck_watchlist_items_watchlist_target_type"), "watchlist_items", type_="check")
    op.create_check_constraint(
        op.f("ck_watchlist_items_watchlist_target_type"),
        "watchlist_items",
        "target_type IN ('entity', 'company', 'policy', 'topic', 'source', 'technology', 'paper', 'region')",
    )
