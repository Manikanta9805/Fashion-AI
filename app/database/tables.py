"""SQLAlchemy 2.x ORM tables."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class ProductRecord(Base):
    __tablename__ = "products"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    source: Mapped[str] = mapped_column(String(50), index=True)
    source_product_id: Mapped[str] = mapped_column(String(200))
    title: Mapped[str] = mapped_column(String(500))
    brand: Mapped[str | None] = mapped_column(String(200), nullable=True, index=True)
    category: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    current_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    original_price: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2), nullable=True
    )
    discount_percentage: Mapped[float] = mapped_column(Float, default=0.0)
    rating: Mapped[float | None] = mapped_column(Float, nullable=True)
    review_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    available_sizes: Mapped[list[str]] = mapped_column(JSON, default=list)
    product_url: Mapped[str] = mapped_column(Text)
    image_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    __table_args__ = (
        UniqueConstraint(
            "source", "source_product_id", name="uq_products_source_product"
        ),
        Index(
            "ix_products_category_discount",
            "category",
            "discount_percentage",
        ),
    )


class DiscoveryRunRecord(Base):
    __tablename__ = "discovery_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    status: Mapped[str] = mapped_column(String(20), index=True)
    request_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    sources: Mapped[list[str]] = mapped_column(JSON)
    category: Mapped[str] = mapped_column(String(100), index=True)
    sort_by: Mapped[str] = mapped_column(String(20))
    min_discount: Mapped[float] = mapped_column(Float, default=0.0)
    total_products_collected: Mapped[int] = mapped_column(Integer, default=0)
    total_products_normalized: Mapped[int] = mapped_column(Integer, default=0)
    total_products_after_filtering: Mapped[int] = mapped_column(Integer, default=0)
    total_unique_products: Mapped[int] = mapped_column(Integer, default=0)
    total_products_scored: Mapped[int] = mapped_column(Integer, default=0)
    total_deals: Mapped[int] = mapped_column(Integer, default=0)
    normalization_issue_count: Mapped[int] = mapped_column(Integer, default=0)
    normalization_diagnostics: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSON, nullable=True, default=list
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    deals: Mapped[list["DealRecord"]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class DealRecord(Base):
    __tablename__ = "deals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        ForeignKey("discovery_runs.id", ondelete="CASCADE"), index=True
    )
    product_id: Mapped[str] = mapped_column(
        ForeignKey("products.id"), index=True
    )
    deal_score: Mapped[float] = mapped_column(Float)
    score_breakdown: Mapped[dict[str, float]] = mapped_column(JSON)
    rank: Mapped[int] = mapped_column(Integer)
    # Historical display values. ``product_snapshot`` is the source of truth for
    # deal reads; the scalar columns support historical filtering/sorting.
    product_snapshot: Mapped[dict[str, Any] | None] = mapped_column(
        JSON, nullable=True
    )
    snapshot_category: Mapped[str | None] = mapped_column(
        String(100), nullable=True, index=True
    )
    snapshot_currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    snapshot_discount_percentage: Mapped[float | None] = mapped_column(
        Float, nullable=True
    )
    snapshot_rating: Mapped[float | None] = mapped_column(Float, nullable=True)
    snapshot_review_count: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )

    run: Mapped[DiscoveryRunRecord] = relationship(back_populates="deals")
    product: Mapped[ProductRecord] = relationship(lazy="joined")

    __table_args__ = (
        UniqueConstraint("run_id", "product_id", name="uq_deals_run_product"),
        Index("ix_deals_run_rank", "run_id", "rank"),
    )
