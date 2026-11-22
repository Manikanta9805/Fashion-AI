"""Discovery service integration tests using the mock source."""

from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.tables import DealRecord, DiscoveryRunRecord, ProductRecord
from app.exceptions import SourceFetchError, SourceNotAvailableError
from app.models.discovery_run import (
    DiscoveryRequest,
    DiscoveryRunStatus,
)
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
