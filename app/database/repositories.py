"""Repository layer: SQLAlchemy persistence and query helpers."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import case, delete, func, select
from sqlalchemy.orm import Session, joinedload

from app.database.tables import (
    DealRecord,
    DiscoveryRunRecord,
    ProductRecord,
    utcnow,
)
from app.models.deal import Deal
from app.models.discovery_run import DiscoveryRequest
from app.models.product import Product, ProductSnapshot
from app.pipeline.representative import select_by_identity


def _pages(total: int, page_size: int) -> int:
    return (total + page_size - 1) // page_size if total else 0


class ProductRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def upsert_many(self, products: Iterable[Product]) -> int:
        """Insert new products and refresh existing rows by deterministic ID.

        A source feed can contain the same product ID more than once. The same
        representative-selection helper used by the pipeline is applied here,
        so persistence never independently chooses a different duplicate.
        """
        count = 0
        for product in select_by_identity(products):
            record = self.session.get(ProductRecord, product.id)
            if record is None:
                record = ProductRecord(
                    id=product.id,
                    source=product.source,
                    source_product_id=product.source_product_id,
                    title=product.title,
                    brand=product.brand,
                    category=product.category,
                    currency=product.currency,
                    current_price=product.current_price,
                    original_price=product.original_price,
                    discount_percentage=product.discount_percentage,
                    rating=product.rating,
                    review_count=product.review_count,
                    available_sizes=list(product.available_sizes),
                    product_url=product.product_url,
                    image_url=product.image_url,
                    observed_at=product.observed_at,
                )
                self.session.add(record)
            else:
                record.title = product.title
                record.brand = product.brand
                record.category = product.category
                record.currency = product.currency
                record.current_price = product.current_price
                record.original_price = product.original_price
                record.discount_percentage = product.discount_percentage
                record.rating = product.rating
                record.review_count = product.review_count
                record.available_sizes = list(product.available_sizes)
                record.product_url = product.product_url
                record.image_url = product.image_url
                record.observed_at = product.observed_at
            count += 1
        self.session.flush()
        return count

    def get_by_id(self, product_id: str) -> Product | None:
        record = self.session.get(ProductRecord, product_id)
        return Product.model_validate(record) if record is not None else None

    def list(
        self,
        *,
        page: int,
        page_size: int,
        source: str | None = None,
        category: str | None = None,
        brand: str | None = None,
        min_price: Decimal | None = None,
        max_price: Decimal | None = None,
        min_discount: float | None = None,
    ) -> tuple[list[Product], int, int]:
        filters = []
        if source:
            filters.append(ProductRecord.source == source.casefold())
        if category:
            filters.append(ProductRecord.category == category)
        if brand:
            filters.append(func.lower(ProductRecord.brand) == brand.casefold())
        if min_price is not None:
            filters.append(ProductRecord.current_price >= min_price)
        if max_price is not None:
            filters.append(ProductRecord.current_price <= max_price)
        if min_discount is not None:
            filters.append(ProductRecord.discount_percentage >= min_discount)

        count_stmt = select(func.count(ProductRecord.id))
        if filters:
            count_stmt = count_stmt.where(*filters)
        total = int(self.session.scalar(count_stmt) or 0)

        stmt = select(ProductRecord)
        if filters:
            stmt = stmt.where(*filters)
        stmt = (
            stmt.order_by(ProductRecord.observed_at.desc(), ProductRecord.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        records = list(self.session.scalars(stmt))
        return (
            [Product.model_validate(record) for record in records],
            total,
            _pages(total, page_size),
        )


class DiscoveryRunRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, request: DiscoveryRequest) -> DiscoveryRunRecord:
        from uuid import uuid4

        record = DiscoveryRunRecord(
            id=str(uuid4()),
            status="running",
            request_json=request.model_dump(mode="json"),
            sources=list(request.sources),
            category=request.category,
            sort_by=request.sort_by.value,
            min_discount=request.min_discount,
            created_at=utcnow(),
        )
        self.session.add(record)
        self.session.flush()
        return record

    def complete(
        self,
        record: DiscoveryRunRecord,
        *,
        collected: int,
        normalized: int,
        after_filtering: int,
        unique: int,
        scored: int,
        deals: int,
        normalization_issue_count: int = 0,
        normalization_diagnostics: list[dict[str, Any]] | None = None,
    ) -> None:
        record.status = "completed"
        record.total_products_collected = collected
        record.total_products_normalized = normalized
        record.total_products_after_filtering = after_filtering
        record.total_unique_products = unique
        record.total_products_scored = scored
        record.total_deals = deals
        record.normalization_issue_count = normalization_issue_count
        record.normalization_diagnostics = list(normalization_diagnostics or [])
        record.completed_at = utcnow()
        record.error_message = None
        self.session.flush()

    def fail(self, record: DiscoveryRunRecord, message: str) -> None:
        record.status = "failed"
        record.error_message = message[:2000]
        record.completed_at = utcnow()
        self.session.flush()

    def get(self, run_id: str) -> DiscoveryRunRecord | None:
        return self.session.get(DiscoveryRunRecord, run_id)

    def list(
        self, *, page: int, page_size: int
    ) -> tuple[list[DiscoveryRunRecord], int, int]:
        total = int(
            self.session.scalar(select(func.count(DiscoveryRunRecord.id))) or 0
        )
        stmt = (
            select(DiscoveryRunRecord)
            .order_by(DiscoveryRunRecord.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        records = list(self.session.scalars(stmt))
        return records, total, _pages(total, page_size)


class DealRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def replace_for_run(
        self, run_id: str, deals: list[Deal]
    ) -> list[DealRecord]:
        self.session.execute(delete(DealRecord).where(DealRecord.run_id == run_id))
        records: list[DealRecord] = []
        for rank, deal in enumerate(deals, start=1):
            snapshot = ProductSnapshot.from_product(deal.product)
            record = DealRecord(
                run_id=run_id,
                product_id=deal.product.id,
                deal_score=deal.deal_score,
                score_breakdown=deal.score_breakdown.model_dump(),
                rank=rank,
                product_snapshot=snapshot.model_dump(mode="json"),
                snapshot_category=snapshot.category,
                snapshot_currency=snapshot.currency,
                snapshot_discount_percentage=snapshot.discount_percentage,
                snapshot_rating=snapshot.rating,
                snapshot_review_count=snapshot.review_count,
                created_at=utcnow(),
            )
            self.session.add(record)
            records.append(record)
        self.session.flush()
        return records

    def get(self, deal_id: int) -> DealRecord | None:
        stmt = (
            select(DealRecord)
            .options(joinedload(DealRecord.product))
            .where(DealRecord.id == deal_id)
        )
        return self.session.scalar(stmt)

    def list_for_run(self, run_id: str) -> list[DealRecord]:
        stmt = (
            select(DealRecord)
            .options(joinedload(DealRecord.product))
            .where(DealRecord.run_id == run_id)
            .order_by(DealRecord.rank)
        )
        return list(self.session.scalars(stmt))

    def latest_completed_run_id(self) -> str | None:
        stmt = (
            select(DiscoveryRunRecord.id)
            .where(DiscoveryRunRecord.status == "completed")
            .order_by(DiscoveryRunRecord.created_at.desc())
            .limit(1)
        )
        return self.session.scalar(stmt)

    def list(
        self,
        *,
        page: int,
        page_size: int,
        run_id: str | None = None,
        min_score: float | None = None,
        category: str | None = None,
        sort_by: str = "score",
    ) -> tuple[list[DealRecord], int, int]:
        # New deals always have snapshots. The fallback to ProductRecord is only
        # for pre-snapshot rows created before this schema change.
        has_snapshot = DealRecord.product_snapshot.is_not(None)
        snapshot_category = case(
            (has_snapshot, DealRecord.snapshot_category),
            else_=ProductRecord.category,
        )
        snapshot_discount = case(
            (has_snapshot, DealRecord.snapshot_discount_percentage),
            else_=ProductRecord.discount_percentage,
        )
        snapshot_rating = case(
            (has_snapshot, DealRecord.snapshot_rating),
            else_=ProductRecord.rating,
        )
        snapshot_review_count = case(
            (has_snapshot, DealRecord.snapshot_review_count),
            else_=ProductRecord.review_count,
        )

        filters = []
        if run_id is not None:
            filters.append(DealRecord.run_id == run_id)
        if min_score is not None:
            filters.append(DealRecord.deal_score >= min_score)
        if category is not None:
            filters.append(snapshot_category == category)

        join_clause = DealRecord.product_id == ProductRecord.id
        count_stmt = select(func.count(DealRecord.id)).outerjoin(
            ProductRecord, join_clause
        )
        if filters:
            count_stmt = count_stmt.where(*filters)
        total = int(self.session.scalar(count_stmt) or 0)

        stmt = (
            select(DealRecord)
            .outerjoin(ProductRecord, join_clause)
            .options(joinedload(DealRecord.product))
        )
        if filters:
            stmt = stmt.where(*filters)

        if sort_by == "discount":
            stmt = stmt.order_by(
                snapshot_discount.desc(),
                DealRecord.deal_score.desc(),
                DealRecord.id,
            )
        elif sort_by == "rating":
            stmt = stmt.order_by(
                snapshot_rating.is_(None),
                snapshot_rating.desc(),
                snapshot_review_count.is_(None),
                snapshot_review_count.desc(),
                DealRecord.deal_score.desc(),
                DealRecord.id,
            )
        elif sort_by == "popularity":
            stmt = stmt.order_by(
                snapshot_review_count.is_(None),
                snapshot_review_count.desc(),
                snapshot_rating.is_(None),
                snapshot_rating.desc(),
                DealRecord.deal_score.desc(),
                DealRecord.id,
            )
        else:
            stmt = stmt.order_by(
                DealRecord.deal_score.desc(),
                DealRecord.rank,
                DealRecord.id,
            )

        stmt = stmt.offset((page - 1) * page_size).limit(page_size)
        records = list(self.session.scalars(stmt))
        return records, total, _pages(total, page_size)
