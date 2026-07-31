"""Initial evidence intelligence schema.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-06-03
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

source_type = sa.Enum(
    "official",
    "government",
    "company",
    "academic",
    "news",
    "forum",
    "social",
    "github",
    "database",
    name="source_type",
    native_enum=False,
    create_constraint=True,
)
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
claim_type = sa.Enum(
    "verified_fact",
    "reported_claim",
    "community_signal",
    "opinion",
    "inference",
    "prediction",
    "disputed_claim",
    name="claim_type",
    native_enum=False,
    create_constraint=True,
)
claim_status = sa.Enum(
    "confirmed",
    "supported",
    "unverified",
    "disputed",
    "contradicted",
    "false",
    "unclear",
    name="claim_status",
    native_enum=False,
    create_constraint=True,
)
support_type = sa.Enum(
    "supports",
    "contradicts",
    "mentions",
    "context",
    "primary_evidence",
    "secondary_report",
    name="support_type",
    native_enum=False,
    create_constraint=True,
)
community_platform = sa.Enum(
    "hackernews", "reddit", "github", "x", "forum", name="community_platform", native_enum=False, create_constraint=True
)
sentiment = sa.Enum("positive", "negative", "mixed", "neutral", name="sentiment", native_enum=False, create_constraint=True)
watchlist_target_type = sa.Enum(
    "entity",
    "company",
    "policy",
    "topic",
    "source",
    "technology",
    "paper",
    "region",
    name="watchlist_target_type",
    native_enum=False,
    create_constraint=True,
)


def upgrade() -> None:
    op.create_table(
        "sources",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=True),
        sa.Column("source_type", source_type, nullable=False),
        sa.Column("reliability_score", sa.Numeric(), server_default=sa.text("50"), nullable=False),
        sa.Column("domain_expertise", sa.JSON(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("political_bias", sa.String(length=120), nullable=True),
        sa.Column("country", sa.String(length=120), nullable=True),
        sa.Column("language", sa.String(length=32), nullable=True),
        sa.Column("terms_url", sa.Text(), nullable=True),
        sa.Column("extra_metadata", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("category", sa.String(length=120), nullable=True),
        sa.Column("status", event_status, server_default="developing", nullable=False),
        sa.Column("importance_score", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("confidence_score", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("signal_score", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_events_status", "events", ["status"])
    op.create_index("ix_events_category", "events", ["category"])
    op.create_index("ix_events_confidence_score", "events", ["confidence_score"])
    op.create_index("ix_events_signal_score", "events", ["signal_score"])
    op.create_index("ix_events_last_updated_at", "events", ["last_updated_at"])

    op.create_table(
        "entities",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("entity_type", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("aliases", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_entities_name", "entities", ["name"])
    op.create_index("ix_entities_entity_type", "entities", ["entity_type"])

    op.create_table(
        "raw_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("snippet", sa.Text(), nullable=True),
        sa.Column("raw_text", sa.Text(), nullable=True),
        sa.Column("author", sa.Text(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fetched_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("language", sa.String(length=16), server_default="en", nullable=False),
        sa.Column("raw_hash", sa.Text(), nullable=True),
        sa.Column("source_type", source_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_raw_items_source_id", "raw_items", ["source_id"])
    op.create_index("ix_raw_items_url", "raw_items", ["url"])
    op.create_index("ix_raw_items_raw_hash", "raw_items", ["raw_hash"])
    op.create_index("ix_raw_items_published_at", "raw_items", ["published_at"])
    op.create_index("ix_raw_items_source_type", "raw_items", ["source_type"])

    op.create_table(
        "claims",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("claim_type", claim_type, nullable=False),
        sa.Column("status", claim_status, server_default="unverified", nullable=False),
        sa.Column("confidence_score", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("evidence_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("contradiction_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_claims_event_id", "claims", ["event_id"])
    op.create_index("ix_claims_claim_type", "claims", ["claim_type"])
    op.create_index("ix_claims_status", "claims", ["status"])
    op.create_index("ix_claims_confidence_score", "claims", ["confidence_score"])

    op.create_table(
        "event_items",
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("raw_item_id", sa.Uuid(), nullable=False),
        sa.Column("relevance_score", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["raw_item_id"], ["raw_items.id"]),
        sa.PrimaryKeyConstraint("event_id", "raw_item_id"),
    )

    op.create_table(
        "event_entities",
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["entity_id"], ["entities.id"]),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.PrimaryKeyConstraint("event_id", "entity_id"),
    )

    op.create_table(
        "claim_entities",
        sa.Column("claim_id", sa.Uuid(), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["claim_id"], ["claims.id"]),
        sa.ForeignKeyConstraint(["entity_id"], ["entities.id"]),
        sa.PrimaryKeyConstraint("claim_id", "entity_id"),
    )

    op.create_table(
        "evidence",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("claim_id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("raw_item_id", sa.Uuid(), nullable=True),
        sa.Column("url", sa.Text(), nullable=True),
        sa.Column("evidence_text", sa.Text(), nullable=True),
        sa.Column("support_type", support_type, nullable=False),
        sa.Column("source_reliability_score", sa.Numeric(), server_default=sa.text("50"), nullable=False),
        sa.Column("extracted_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["claim_id"], ["claims.id"]),
        sa.ForeignKeyConstraint(["raw_item_id"], ["raw_items.id"]),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_evidence_claim_id", "evidence", ["claim_id"])
    op.create_index("ix_evidence_source_id", "evidence", ["source_id"])
    op.create_index("ix_evidence_raw_item_id", "evidence", ["raw_item_id"])
    op.create_index("ix_evidence_support_type", "evidence", ["support_type"])

    op.create_table(
        "timeline_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("happened_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=True),
        sa.Column("raw_item_id", sa.Uuid(), nullable=True),
        sa.Column("claim_id", sa.Uuid(), nullable=True),
        sa.Column("evidence_id", sa.Uuid(), nullable=True),
        sa.Column("confidence_score", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["claim_id"], ["claims.id"]),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["evidence_id"], ["evidence.id"]),
        sa.ForeignKeyConstraint(["raw_item_id"], ["raw_items.id"]),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_timeline_items_event_id", "timeline_items", ["event_id"])
    op.create_index("ix_timeline_items_happened_at", "timeline_items", ["happened_at"])
    op.create_index("ix_timeline_items_confidence_score", "timeline_items", ["confidence_score"])

    op.create_table(
        "community_signals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=True),
        sa.Column("source_id", sa.Uuid(), nullable=True),
        sa.Column("platform", community_platform, nullable=False),
        sa.Column("topic", sa.Text(), nullable=False),
        sa.Column("volume_score", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("sentiment", sentiment, server_default="neutral", nullable=False),
        sa.Column("credibility_score", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_community_signals_event_id", "community_signals", ["event_id"])
    op.create_index("ix_community_signals_platform", "community_signals", ["platform"])
    op.create_index("ix_community_signals_topic", "community_signals", ["topic"])
    op.create_index("ix_community_signals_volume_score", "community_signals", ["volume_score"])
    op.create_index("ix_community_signals_last_seen_at", "community_signals", ["last_seen_at"])

    op.create_table(
        "watchlists",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "watchlist_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("watchlist_id", sa.Uuid(), nullable=False),
        sa.Column("target_type", watchlist_target_type, nullable=False),
        sa.Column("target_value", sa.Text(), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=True),
        sa.Column("event_id", sa.Uuid(), nullable=True),
        sa.Column("source_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["entity_id"], ["entities.id"]),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"]),
        sa.ForeignKeyConstraint(["watchlist_id"], ["watchlists.id"]),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("watchlist_items")
    op.drop_table("watchlists")
    op.drop_index("ix_community_signals_last_seen_at", table_name="community_signals")
    op.drop_index("ix_community_signals_volume_score", table_name="community_signals")
    op.drop_index("ix_community_signals_topic", table_name="community_signals")
    op.drop_index("ix_community_signals_platform", table_name="community_signals")
    op.drop_index("ix_community_signals_event_id", table_name="community_signals")
    op.drop_table("community_signals")
    op.drop_index("ix_timeline_items_confidence_score", table_name="timeline_items")
    op.drop_index("ix_timeline_items_happened_at", table_name="timeline_items")
    op.drop_index("ix_timeline_items_event_id", table_name="timeline_items")
    op.drop_table("timeline_items")
    op.drop_index("ix_evidence_support_type", table_name="evidence")
    op.drop_index("ix_evidence_raw_item_id", table_name="evidence")
    op.drop_index("ix_evidence_source_id", table_name="evidence")
    op.drop_index("ix_evidence_claim_id", table_name="evidence")
    op.drop_table("evidence")
    op.drop_table("claim_entities")
    op.drop_table("event_entities")
    op.drop_table("event_items")
    op.drop_index("ix_claims_confidence_score", table_name="claims")
    op.drop_index("ix_claims_status", table_name="claims")
    op.drop_index("ix_claims_claim_type", table_name="claims")
    op.drop_index("ix_claims_event_id", table_name="claims")
    op.drop_table("claims")
    op.drop_index("ix_raw_items_source_type", table_name="raw_items")
    op.drop_index("ix_raw_items_published_at", table_name="raw_items")
    op.drop_index("ix_raw_items_raw_hash", table_name="raw_items")
    op.drop_index("ix_raw_items_url", table_name="raw_items")
    op.drop_index("ix_raw_items_source_id", table_name="raw_items")
    op.drop_table("raw_items")
    op.drop_index("ix_entities_entity_type", table_name="entities")
    op.drop_index("ix_entities_name", table_name="entities")
    op.drop_table("entities")
    op.drop_index("ix_events_last_updated_at", table_name="events")
    op.drop_index("ix_events_signal_score", table_name="events")
    op.drop_index("ix_events_confidence_score", table_name="events")
    op.drop_index("ix_events_category", table_name="events")
    op.drop_index("ix_events_status", table_name="events")
    op.drop_table("events")
    op.drop_table("sources")
