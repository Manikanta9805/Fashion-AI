"""Discovery service integration tests using the mock source."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.tables import DealRecord, DiscoveryRunRecord, ProductRecord
from app.exceptions import SourceFetchError, SourceNotAvailableError
from app.models.discovery_run import (
    DiscoveryRequest,
    DiscoveryRunStatus,
    SortOption,
)
from app.models.product import SourceProduct
from app.pipeline.normalize import MAX_NORMALIZATION_DIAGNOSTICS
from app.services.discovery_service import DiscoveryService
from app.sources.base import ProductSource
from app.sources.mock import MockProductSource


def _request(**overrides) -> DiscoveryRequest:
    data = {
        "sources": ["mock"],
        "category": "shirts",
        "min_discount": 60,
        "max_price": Decimal("2000"),
        "min_rating": 4.0,
        "sort_by": "discount",
    }
    data.update(overrides)
    return DiscoveryRequest(**data)


class _BrokenSource(ProductSource):
    name = "broken"
    display_name = "Broken source"
    is_integrated = True

    def fetch_products(self, request: DiscoveryRequest):
        raise RuntimeError("simulated source failure")


def _source_product(
    source_product_id: str,
    *,
    source: str = "duplicate",
    **overrides,
) -> SourceProduct:
    data = {
        "source": source,
        "source_product_id": source_product_id,
        "title": "Men's Casual Shirt",
        "brand": "Roadster",
        "category": "Shirts",
        "currency": "INR",
        "current_price": "800",
        "original_price": "1000",
        "rating": 4.5,
        "review_count": 100,
        "available_sizes": "M",
        "product_url": f"https://example.com/products/{source_product_id}",
        "image_url": f"https://example.com/images/{source_product_id}.jpg",
        "observed_at": datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc),
    }
    data.update(overrides)
    return SourceProduct(**data)


class _DuplicateSource(ProductSource):
    name = "duplicate"
    display_name = "Duplicate source"
    is_integrated = True

    def fetch_products(self, request: DiscoveryRequest):
        return [
            # Richer record, lower discount (20%).
            _source_product("dup-1"),
            # Sparse record, higher discount (50%). The pipeline must keep the
            # richer record, and persistence must store that same record.
            _source_product(
                "dup-1",
                current_price="500",
                rating=None,
                review_count=None,
                available_sizes=None,
                image_url=None,
            ),
        ]


class _MixedInvalidSource(ProductSource):
    name = "mixed"
    display_name = "Mixed valid/invalid source"
    is_integrated = True

    def fetch_products(self, request: DiscoveryRequest):
        return [
            _source_product("valid-1", source="mixed"),
            _source_product("bad-price", source="mixed", current_price="not a price"),
            _source_product("bad-currency", source="mixed", currency="USD"),
            _source_product("missing-currency", source="mixed", currency=None),
        ]


class _ManyInvalidSource(ProductSource):
    name = "many-invalid"
    display_name = "Many invalid source"
    is_integrated = True

    def fetch_products(self, request: DiscoveryRequest):
        invalid = [
            _source_product(
                f"bad-{index}",
                source="many-invalid",
                current_price="not a price",
            )
            for index in range(25)
        ]
        return [*invalid, _source_product("good-1", source="many-invalid")]


def test_end_to_end_discovery_and_persistence(db_session: Session) -> None:
    service = DiscoveryService(
        db_session,
        source_registry={"mock": MockProductSource()},
    )
    response = service.run_discovery(_request())

    assert response.status == DiscoveryRunStatus.completed
    assert response.run_id
    assert response.total_products_collected > 0
    assert (
        response.total_products_after_filtering
        <= response.total_products_collected
    )
    assert response.total_unique_products <= response.total_products_after_filtering
    assert response.total_deals == response.total_unique_products
    assert response.deals

    discounts = [deal.discount_percentage for deal in response.deals]
    assert discounts == sorted(discounts, reverse=True)
    assert len({deal.product_id for deal in response.deals}) == len(response.deals)

    for deal in response.deals:
        assert deal.category == "shirts"
        assert deal.discount_percentage >= 60
        assert deal.current_price <= 2000
        assert deal.rating is not None and deal.rating >= 4.0
        assert deal.deal_id is not None

    run = db_session.get(DiscoveryRunRecord, response.run_id)
    assert run is not None
    assert run.status == "completed"
    assert run.total_deals == response.total_deals

    product_count = db_session.scalar(select(func.count(ProductRecord.id)))
    deal_count = db_session.scalar(select(func.count(DealRecord.id)))
    assert product_count is not None
    assert 0 < product_count <= response.total_products_collected
    assert product_count >= response.total_unique_products
    assert deal_count == response.total_deals

    detail = service.get_run(response.run_id)
    assert detail.total_deals == response.total_deals
    assert detail.request.category == "shirts"
    assert len(detail.deals) == response.total_deals

    products = service.list_products(page=1, page_size=5, category="shirts")
    assert products.total == product_count
    assert len(products.items) == 5

    deals = service.list_deals(page=1, page_size=5, run_id=response.run_id)
    assert deals.run_id == response.run_id
    assert deals.total == response.total_deals
    assert len(deals.items) <= 5

    latest = service.list_deals(page=1, page_size=5)
    assert latest.run_id == response.run_id


def test_affiliate_link_is_explicitly_not_monetized(db_session: Session) -> None:
    service = DiscoveryService(
        db_session,
        source_registry={"mock": MockProductSource()},
    )
    response = service.run_discovery(_request())
    first_deal = response.deals[0]

    link = service.get_affiliate_link(first_deal.deal_id)  # type: ignore[arg-type]
    assert link.is_affiliate is False
    assert link.provider is None
    assert link.url == first_deal.product_url
    assert "not an affiliate" in link.disclaimer


def test_limit_truncates_response_but_persists_all_deals(db_session: Session) -> None:
    service = DiscoveryService(
        db_session,
        source_registry={"mock": MockProductSource()},
    )
    response = service.run_discovery(_request(limit=3))

    assert len(response.deals) == 3
    assert response.total_deals > 3
    persisted = db_session.scalar(select(func.count(DealRecord.id)))
    assert persisted == response.total_deals


def test_unintegrated_source_is_rejected_before_run_creation(db_session: Session) -> None:
    service = DiscoveryService(
        db_session,
        source_registry={"mock": MockProductSource()},
    )
    with pytest.raises(SourceNotAvailableError):
        service.run_discovery(_request(sources=["myntra"]))

    runs = db_session.scalar(select(func.count(DiscoveryRunRecord.id)))
    assert runs == 0


def test_unknown_source_is_rejected(db_session: Session) -> None:
    service = DiscoveryService(db_session)
    with pytest.raises(SourceNotAvailableError):
        service.run_discovery(_request(sources=["does-not-exist"]))


def test_source_failure_marks_run_failed(db_session: Session) -> None:
    service = DiscoveryService(
        db_session,
        source_registry={"broken": _BrokenSource()},
    )
    with pytest.raises(SourceFetchError):
        service.run_discovery(_request(sources=["broken"]))

    db_session.expire_all()
    runs = list(db_session.scalars(select(DiscoveryRunRecord)))
    assert len(runs) == 1
    assert runs[0].status == "failed"
    assert "simulated source failure" in (runs[0].error_message or "")


def test_empty_result_completes_successfully(db_session: Session) -> None:
    service = DiscoveryService(
        db_session,
        source_registry={"mock": MockProductSource()},
    )
    response = service.run_discovery(_request(category="unknown-category"))

    assert response.status == DiscoveryRunStatus.completed
    assert response.total_products_collected == 0
    assert response.total_products_after_filtering == 0
    assert response.total_unique_products == 0
    assert response.total_deals == 0
    assert response.deals == []


def test_historical_deal_uses_snapshot_after_product_update(
    db_session: Session,
) -> None:
    service = DiscoveryService(
        db_session,
        source_registry={"mock": MockProductSource()},
    )
    response = service.run_discovery(_request())
    original = response.deals[0]

    product_record = db_session.get(ProductRecord, original.product_id)
    assert product_record is not None
    product_record.title = "Mutated current title"
    product_record.current_price = Decimal("1.00")
    product_record.original_price = Decimal("10000.00")
    product_record.discount_percentage = 99.99
    product_record.category = "jeans"
    product_record.product_url = "https://mutated.example/item"
    db_session.commit()
    db_session.expire_all()

    detail = service.get_run(response.run_id)
    historical = next(deal for deal in detail.deals if deal.deal_id == original.deal_id)
    assert historical.title == original.title
    assert historical.current_price == original.current_price
    assert historical.discount_percentage == original.discount_percentage
    assert historical.product_url == original.product_url
    assert historical.category == "shirts"

    listed = service.list_deals(
        page=1,
        page_size=100,
        run_id=response.run_id,
        sort_by=SortOption.discount,
    )
    listed_historical = next(
        deal for deal in listed.items if deal.deal_id == original.deal_id
    )
    assert listed_historical.current_price == original.current_price
    assert listed_historical.discount_percentage == original.discount_percentage

    # Historical filtering/sorting must use snapshot columns, not the mutated
    # current product row.
    assert (
        service.list_deals(
            page=1,
            page_size=100,
            run_id=response.run_id,
            category="jeans",
        ).total
        == 0
    )

    current_products = service.list_products(page=1, page_size=100, category="jeans")
    assert current_products.total == 1
    assert current_products.items[0].title == "Mutated current title"
    assert current_products.items[0].current_price == 1.0

    link = service.get_affiliate_link(original.deal_id)  # type: ignore[arg-type]
    assert link.url == original.product_url

    deal_record = db_session.get(DealRecord, original.deal_id)
    assert deal_record is not None
    assert deal_record.product_snapshot is not None
    assert {
        "id",
        "source",
        "source_product_id",
        "title",
        "brand",
        "category",
        "currency",
        "current_price",
        "original_price",
        "discount_percentage",
        "rating",
        "review_count",
        "available_sizes",
        "product_url",
        "image_url",
        "observed_at",
    } <= set(deal_record.product_snapshot)
    assert deal_record.product_snapshot["title"] == original.title
    assert Decimal(str(deal_record.product_snapshot["current_price"])) == Decimal(
        str(original.current_price)
    )


def test_pipeline_and_persistence_use_same_duplicate_representative(
    db_session: Session,
) -> None:
    service = DiscoveryService(
        db_session,
        source_registry={"duplicate": _DuplicateSource()},
    )
    response = service.run_discovery(
        _request(
            sources=["duplicate"],
            min_discount=0,
            min_rating=None,
            max_price=None,
        )
    )

    assert response.total_products_collected == 2
    assert response.total_products_normalized == 2
    assert response.total_products_filtered == 2
    assert response.total_products_deduplicated == 1
    assert response.total_products_scored == 1
    assert len(response.deals) == 1

    deal = response.deals[0]
    assert deal.current_price == 800.0
    assert deal.discount_percentage == 20.0
    assert deal.rating == 4.5
    assert deal.review_count == 100
    assert deal.available_sizes == ["M"]

    product_record = db_session.get(ProductRecord, deal.product_id)
    assert product_record is not None
    assert product_record.current_price == Decimal("800.00")
    assert product_record.discount_percentage == 20.0
    assert product_record.rating == 4.5

    deal_record = db_session.get(DealRecord, deal.deal_id)
    assert deal_record is not None
    assert deal_record.product_id == deal.product_id
    assert deal_record.product_snapshot is not None
    assert Decimal(str(deal_record.product_snapshot["current_price"])) == Decimal(
        "800.00"
    )
    assert deal_record.product_snapshot["title"] == deal.title

    detail = service.get_run(response.run_id)
    assert detail.deals[0].product_id == deal.product_id
    assert detail.deals[0].current_price == deal.current_price


def test_normalization_diagnostics_keep_valid_products(
    db_session: Session,
) -> None:
    service = DiscoveryService(
        db_session,
        source_registry={"mixed": _MixedInvalidSource()},
    )
    response = service.run_discovery(
        _request(
            sources=["mixed"],
            min_discount=0,
            min_rating=None,
            max_price=None,
        )
    )

    assert response.total_products_collected == 4
    assert response.total_products_normalized == 1
    assert response.total_products_filtered == 1
    assert response.total_products_deduplicated == 1
    assert response.total_products_scored == 1
    assert response.total_deals == 1
    assert response.normalization_issues == 3
    assert response.normalization_issue_count == 3
    assert len(response.normalization_diagnostics) == 3
    assert response.deals[0].source_product_id == "valid-1"

    diagnostics = {
        diagnostic.source_product_id: diagnostic
        for diagnostic in response.normalization_diagnostics
    }
    assert diagnostics["bad-price"].source == "mixed"
    assert "current_price" in diagnostics["bad-price"].reason
    assert "unsupported currency" in diagnostics["bad-currency"].reason
    assert "currency is required" in diagnostics["missing-currency"].reason
    assert all(len(diagnostic.reason) <= 300 for diagnostic in diagnostics.values())

    detail = service.get_run(response.run_id)
    assert detail.normalization_issue_count == 3
    assert len(detail.normalization_diagnostics) == 3
    assert db_session.scalar(select(func.count(ProductRecord.id))) == 1


def test_normalization_diagnostics_are_bounded(db_session: Session) -> None:
    service = DiscoveryService(
        db_session,
        source_registry={"many-invalid": _ManyInvalidSource()},
    )
    response = service.run_discovery(
        _request(
            sources=["many-invalid"],
            min_discount=0,
            min_rating=None,
            max_price=None,
        )
    )

    assert response.total_products_collected == 26
    assert response.total_products_normalized == 1
    assert response.normalization_issue_count == 25
    assert len(response.normalization_diagnostics) == MAX_NORMALIZATION_DIAGNOSTICS
    assert all(
        len(diagnostic.reason) <= 300
        for diagnostic in response.normalization_diagnostics
    )

    detail = service.get_run(response.run_id)
    assert detail.normalization_issue_count == 25
    assert len(detail.normalization_diagnostics) == MAX_NORMALIZATION_DIAGNOSTICS
