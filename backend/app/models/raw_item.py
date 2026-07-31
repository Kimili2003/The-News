from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import JSON, DateTime, Enum, ForeignKey, Index, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.core.time import utc_now
from app.db.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin
from app.models.enums import DataOrigin, RawItemReviewStatus, SourceType

if TYPE_CHECKING:
    from app.models.associations import EventItem
    from app.models.evidence import Evidence
    from app.models.extraction import ExtractionReviewItem, ExtractionRun
    from app.models.pipeline import PipelineRun
    from app.models.source import Source
    from app.models.timeline_item import TimelineItem


class RawItem(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "raw_items"
    __table_args__ = (
        Index("ix_raw_items_source_id", "source_id"),
        Index("ix_raw_items_url", "url"),
        Index("ix_raw_items_raw_hash", "raw_hash"),
        Index("ix_raw_items_canonical_url", "canonical_url"),
        Index("ix_raw_items_content_hash", "content_hash"),
        Index("ix_raw_items_review_status", "review_status"),
        Index("ix_raw_items_pipeline_run_id", "pipeline_run_id"),
        Index("ix_raw_items_published_at", "published_at"),
        Index("ix_raw_items_source_type", "source_type"),
        Index("ix_raw_items_data_origin", "data_origin"),
    )

    source_id: Mapped[object] = mapped_column(Uuid(as_uuid=True), ForeignKey("sources.id"), nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    snippet: Mapped[str | None] = mapped_column(Text)
    raw_text: Mapped[str | None] = mapped_column(Text)
    author: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False)
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en", server_default=text("'en'"))
    raw_hash: Mapped[str | None] = mapped_column(Text)
    canonical_url: Mapped[str | None] = mapped_column(Text)
    content_hash: Mapped[str | None] = mapped_column(Text)
    ingestion_metadata: Mapped[dict | None] = mapped_column(JSON)
    review_status: Mapped[RawItemReviewStatus] = mapped_column(
        Enum(RawItemReviewStatus, name="raw_item_review_status", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=RawItemReviewStatus.pending,
        server_default=RawItemReviewStatus.pending.value,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_notes: Mapped[str | None] = mapped_column(Text)
    ignored_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duplicate_of_raw_item_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("raw_items.id"))
    pipeline_run_id: Mapped[object | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("pipeline_runs.id"))
    source_type: Mapped[SourceType] = mapped_column(
        Enum(SourceType, name="source_type", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
    )
    data_origin: Mapped[DataOrigin] = mapped_column(
        Enum(DataOrigin, name="data_origin", native_enum=False, create_constraint=True, validate_strings=True),
        nullable=False,
        default=DataOrigin.manual,
        server_default=DataOrigin.manual.value,
    )

    source: Mapped["Source"] = relationship(back_populates="raw_items")
    duplicate_of: Mapped["RawItem | None"] = relationship(remote_side="RawItem.id")
    pipeline_run: Mapped["PipelineRun | None"] = relationship(back_populates="raw_items")
    event_items: Mapped[list["EventItem"]] = relationship(back_populates="raw_item", cascade="all, delete-orphan")
    evidence_items: Mapped[list["Evidence"]] = relationship(back_populates="raw_item")
    timeline_items: Mapped[list["TimelineItem"]] = relationship(back_populates="raw_item")
    extraction_runs: Mapped[list["ExtractionRun"]] = relationship(back_populates="raw_item", cascade="all, delete-orphan")
    extraction_review_items: Mapped[list["ExtractionReviewItem"]] = relationship(back_populates="raw_item", cascade="all, delete-orphan")
