from uuid import UUID

from sqlalchemy import JSON, Boolean, Enum, ForeignKey, Index, Numeric, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import WatchlistMatchedObjectType, WatchlistMatchMode, WatchlistTargetType


class Watchlist(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "watchlists"

    user_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)

    items: Mapped[list["WatchlistItem"]] = relationship(back_populates="watchlist", cascade="all, delete-orphan")
    preferences: Mapped["WatchlistPreference | None"] = relationship(
        back_populates="watchlist", cascade="all, delete-orphan", uselist=False
    )
    matches: Mapped[list["WatchlistMatch"]] = relationship(back_populates="watchlist", cascade="all, delete-orphan")


class WatchlistItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "watchlist_items"
    __table_args__ = (
        Index("ix_watchlist_items_watchlist_id", "watchlist_id"),
        Index("ix_watchlist_items_target_type", "target_type"),
        Index("ix_watchlist_items_entity_id", "entity_id"),
        Index("ix_watchlist_items_source_id", "source_id"),
    )

    watchlist_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("watchlists.id"), nullable=False)
    target_type: Mapped[WatchlistTargetType] = mapped_column(
        Enum(WatchlistTargetType, name="watchlist_target_type", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
    )
    target_value: Mapped[str] = mapped_column(Text, nullable=False)
    match_mode: Mapped[WatchlistMatchMode] = mapped_column(
        Enum(WatchlistMatchMode, name="watchlist_match_mode", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=WatchlistMatchMode.exact,
        server_default=WatchlistMatchMode.exact.value,
    )
    target_entity_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("entities.id"))
    target_source_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("sources.id"))
    entity_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("entities.id"))
    event_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("events.id"))
    source_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("sources.id"))

    watchlist: Mapped["Watchlist"] = relationship(back_populates="items")
    matches: Mapped[list["WatchlistMatch"]] = relationship(back_populates="watchlist_item", cascade="all, delete-orphan")


class WatchlistPreference(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "watchlist_preferences"
    __table_args__ = (Index("ix_watchlist_preferences_watchlist_id", "watchlist_id", unique=True),)

    watchlist_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("watchlists.id"), nullable=False)
    min_confidence: Mapped[float | None] = mapped_column(Numeric)
    min_signal: Mapped[float | None] = mapped_column(Numeric)
    include_community_signals: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    include_disputed_claims: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    include_evidence_gaps: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    preferred_source_types: Mapped[list[str] | None] = mapped_column(JSON)
    muted_source_types: Mapped[list[str] | None] = mapped_column(JSON)

    watchlist: Mapped["Watchlist"] = relationship(back_populates="preferences")


class WatchlistMatch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "watchlist_matches"
    __table_args__ = (
        UniqueConstraint("watchlist_item_id", "matched_object_type", "matched_object_id", name="uq_watchlist_match_object"),
        Index("ix_watchlist_matches_watchlist_id", "watchlist_id"),
        Index("ix_watchlist_matches_item_id", "watchlist_item_id"),
        Index("ix_watchlist_matches_object", "matched_object_type", "matched_object_id"),
    )

    watchlist_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("watchlists.id"), nullable=False)
    watchlist_item_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("watchlist_items.id"), nullable=False)
    target_type: Mapped[WatchlistTargetType] = mapped_column(
        Enum(WatchlistTargetType, name="watchlist_target_type", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
    )
    target_value: Mapped[str] = mapped_column(Text, nullable=False)
    matched_object_type: Mapped[WatchlistMatchedObjectType] = mapped_column(
        Enum(
            WatchlistMatchedObjectType,
            name="watchlist_matched_object_type",
            native_enum=False,
            create_constraint=True,
            validate_strings=True,
        ),
        nullable=False,
    )
    matched_object_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    match_mode: Mapped[WatchlistMatchMode] = mapped_column(
        Enum(WatchlistMatchMode, name="watchlist_match_mode", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
    )
    match_score: Mapped[float] = mapped_column(Numeric, nullable=False, default=0, server_default=text("0"))
    match_reasons: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)

    watchlist_item: Mapped["WatchlistItem"] = relationship(back_populates="matches")
    watchlist: Mapped["Watchlist"] = relationship(back_populates="matches")


class PersonalizationAuditLog(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "personalization_audit_logs"
    __table_args__ = (Index("ix_personalization_audit_logs_watchlist_id", "watchlist_id"),)

    watchlist_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("watchlists.id"))
    action: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    audit_metadata: Mapped[dict | None] = mapped_column("metadata", JSON)
