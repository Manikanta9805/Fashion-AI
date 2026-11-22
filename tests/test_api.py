"""API endpoint tests using httpx/TestClient and the mock source."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database.tables import DealRecord, ProductRecord
from app.models.discovery_run import DiscoveryRequest
from app.models.product import SourceProduct
from app.sources.base import ProductSource

DISCOVERY_PAYLOAD = {
    "sources": ["mock"],
    "category": "shirts",
    "min_discount": 60,
    "max_price": 2000,
    "min_rating": 4.0,
    "sort_by": "discount",
}


class _DuplicateSource(ProductSource):
    name = "mock"
    display_name = "Duplicate API source"
    is_integrated = True

    def fetch_products(self, request: DiscoveryRequest):
        base = {
            "source": "mock",
            "source_product_id": "api-dup-1",
            "title": "Men's Casual Shirt",
            "brand": "Roadster",
            "category": "Shirts",
            "currency": "INR",
            "original_price": "1000",
            "product_url": "https://example.com/products/api-dup-1",
            "observed_at": datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc),
        }
        return [
            SourceProduct(
                **base,
                current_price="800",
                rating=4.5,
                review_count=100,
                available_sizes="M",
                image_url="https://example.com/images/api-dup-1.jpg",
            ),
            SourceProduct(
                **base,
                current_price="500",
                rating=None,
                review_count=None,
                available_sizes=None,
                image_url=None,
            ),
        ]


def _create_run(client: TestClient) -> dict:
    response = client.post("/api/discovery/runs", json=DISCOVERY_PAYLOAD)
    assert response.status_code == 201, response.text
    return response.json()


def test_health(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_create_discovery_run(client: TestClient) -> None:
    body = _create_run(client)

    assert body["status"] == "completed"
    assert body["run_id"]
    assert body["total_products_collected"] > 0
    assert body["total_products_fetched"] == body["total_products_collected"]
    assert body["total_products_normalized"] > 0
    assert body["total_products_after_filtering"] <= body["total_products_collected"]
    assert body["total_unique_products"] <= body["total_products_after_filtering"]
    assert body["total_products_filtered"] == body["total_products_after_filtering"]
    assert body["total_products_deduplicated"] == body["total_unique_products"]
    assert body["total_products_scored"] >= body["total_deals"]
    assert body["total_deals"] == body["total_unique_products"]
    assert body["normalization_issue_count"] == body["normalization_issues"]
    assert body["normalization_diagnostics"] == []
    assert body["deals"]

    first = body["deals"][0]
    for key in (
        "deal_id",
        "product_id",
        "rank",
        "title",
        "brand",
        "currency",
        "current_price",
        "original_price",
        "discount_percentage",
        "deal_score",
        "product_url",
        "observed_at",
        "score_breakdown",
    ):
        assert key in first
    assert first["currency"] == "INR"
    assert isinstance(first["current_price"], (int, float))
    assert first["discount_percentage"] >= 60


def test_run_listing_and_detail(client: TestClient) -> None:
    created = _create_run(client)

    listing = client.get("/api/discovery/runs", params={"page": 1, "page_size": 10})
    assert listing.status_code == 200
    listing_body = listing.json()
    assert listing_body["total"] == 1
    assert len(listing_body["items"]) == 1
    assert listing_body["items"][0]["id"] == created["run_id"]

    detail = client.get(f"/api/discovery/runs/{created['run_id']}")
    assert detail.status_code == 200
    detail_body = detail.json()
    assert detail_body["id"] == created["run_id"]
    assert detail_body["request"]["category"] == "shirts"
    assert len(detail_body["deals"]) == created["total_deals"]


def test_products_pagination_and_filters(client: TestClient) -> None:
    _create_run(client)

    first_page = client.get(
        "/api/products",
        params={"page": 1, "page_size": 5, "category": "shirts", "min_discount": 60},
    )
    assert first_page.status_code == 200
    first_body = first_page.json()
    assert first_body["total"] > 5
    assert len(first_body["items"]) == 5
    assert all(item["discount_percentage"] >= 60 for item in first_body["items"])

    second_page = client.get(
        "/api/products",
        params={"page": 2, "page_size": 5, "category": "shirts", "min_discount": 60},
    )
    assert second_page.status_code == 200
    first_ids = {item["id"] for item in first_body["items"]}
    second_ids = {item["id"] for item in second_page.json()["items"]}
    assert first_ids.isdisjoint(second_ids)


def test_deals_listing_and_sorting(client: TestClient) -> None:
    created = _create_run(client)

    response = client.get(
        "/api/deals",
        params={
            "run_id": created["run_id"],
            "page": 1,
            "page_size": 5,
            "sort_by": "discount",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["run_id"] == created["run_id"]
    assert body["total"] == created["total_deals"]
    assert len(body["items"]) <= 5
    discounts = [item["discount_percentage"] for item in body["items"]]
    assert discounts == sorted(discounts, reverse=True)

    default_listing = client.get("/api/deals", params={"page_size": 5})
    assert default_listing.status_code == 200
    assert default_listing.json()["run_id"] == created["run_id"]

    rating_listing = client.get("/api/deals", params={"sort_by": "rating"})
    assert rating_listing.status_code == 200


def test_affiliate_link_endpoint(client: TestClient) -> None:
    created = _create_run(client)
    first_deal = created["deals"][0]

    response = client.post(f"/api/deals/{first_deal['deal_id']}/affiliate-link")
    assert response.status_code == 200
    body = response.json()
    assert body["deal_id"] == first_deal["deal_id"]
    assert body["product_id"] == first_deal["product_id"]
    assert body["url"] == first_deal["product_url"]
    assert body["is_affiliate"] is False
    assert body["provider"] is None
    assert body["disclaimer"]


def test_not_found_errors(client: TestClient) -> None:
    run = client.get("/api/discovery/runs/missing-run")
    assert run.status_code == 404
    assert run.json()["code"] == "discovery_run_not_found"

    deal = client.post("/api/deals/999999/affiliate-link")
    assert deal.status_code == 404
    assert deal.json()["code"] == "deal_not_found"

    deals = client.get("/api/deals", params={"run_id": "missing-run"})
    assert deals.status_code == 404


def test_unintegrated_source_returns_422(client: TestClient) -> None:
    payload = dict(DISCOVERY_PAYLOAD)
    payload["sources"] = ["myntra"]
    response = client.post("/api/discovery/runs", json=payload)
    assert response.status_code == 422
    assert response.json()["code"] == "source_not_available"


def test_request_validation_errors(client: TestClient) -> None:
    inverted_range = dict(DISCOVERY_PAYLOAD)
    inverted_range["min_price"] = 3000
    inverted_range["max_price"] = 1000
    assert client.post("/api/discovery/runs", json=inverted_range).status_code == 422

    missing_discount = dict(DISCOVERY_PAYLOAD)
    missing_discount.pop("min_discount")
    assert client.post("/api/discovery/runs", json=missing_discount).status_code == 422

    bad_sort = dict(DISCOVERY_PAYLOAD)
    bad_sort["sort_by"] = "newest"
    assert client.post("/api/discovery/runs", json=bad_sort).status_code == 422

    bad_products_range = client.get(
        "/api/products", params={"min_price": 2000, "max_price": 1000}
    )
    assert bad_products_range.status_code == 422

    bad_page_size = client.get("/api/products", params={"page_size": 0})
    assert bad_page_size.status_code == 422


def test_historical_deal_api_uses_snapshot(
    client: TestClient,
    db_session: Session,
) -> None:
    created = _create_run(client)
    original = created["deals"][0]

    db_session.expire_all()
    product_record = db_session.get(ProductRecord, original["product_id"])
    assert product_record is not None
    product_record.title = "Mutated current title"
    product_record.current_price = Decimal("1.00")
    product_record.original_price = Decimal("10000.00")
    product_record.discount_percentage = 99.99
    product_record.category = "jeans"
    product_record.product_url = "https://mutated.example/item"
    db_session.commit()
    db_session.expire_all()

    historical_listing = client.get(
        "/api/deals",
        params={"run_id": created["run_id"], "page_size": 100},
    )
    assert historical_listing.status_code == 200
    historical = next(
        item
        for item in historical_listing.json()["items"]
        if item["deal_id"] == original["deal_id"]
    )
    assert historical["title"] == original["title"]
    assert historical["current_price"] == original["current_price"]
    assert historical["discount_percentage"] == original["discount_percentage"]
    assert historical["product_url"] == original["product_url"]

    current_products = client.get(
        "/api/products",
        params={"category": "jeans", "page_size": 100},
    )
    assert current_products.status_code == 200
    current = next(
        item
        for item in current_products.json()["items"]
        if item["id"] == original["product_id"]
    )
    assert current["title"] == "Mutated current title"
    assert current["current_price"] == 1.0

    historical_by_category = client.get(
        "/api/deals",
        params={
            "run_id": created["run_id"],
            "category": "jeans",
            "page_size": 100,
        },
    )
    assert historical_by_category.status_code == 200
    assert historical_by_category.json()["total"] == 0

    detail = client.get(f"/api/discovery/runs/{created['run_id']}")
    assert detail.status_code == 200
    detail_deal = next(
        item
        for item in detail.json()["deals"]
        if item["deal_id"] == original["deal_id"]
    )
    assert detail_deal["title"] == original["title"]
    assert detail_deal["current_price"] == original["current_price"]

    link = client.post(f"/api/deals/{original['deal_id']}/affiliate-link")
    assert link.status_code == 200
    assert link.json()["url"] == original["product_url"]


def test_api_and_persisted_deal_use_same_duplicate_representative(
    client: TestClient,
    db_session: Session,
    monkeypatch,
) -> None:
    duplicate_source = _DuplicateSource()
    monkeypatch.setattr(
        "app.services.discovery_service.get_source",
        lambda name: duplicate_source,
    )
    payload = dict(DISCOVERY_PAYLOAD)
    payload["min_discount"] = 0
    payload.pop("min_rating", None)

    response = client.post("/api/discovery/runs", json=payload)
    assert response.status_code == 201, response.text
    body = response.json()
    assert len(body["deals"]) == 1

    deal = body["deals"][0]
    assert deal["current_price"] == 800.0
    assert deal["discount_percentage"] == 20.0
    assert deal["rating"] == 4.5
    assert deal["available_sizes"] == ["M"]

    db_session.expire_all()
    product_record = db_session.get(ProductRecord, deal["product_id"])
    assert product_record is not None
    assert product_record.current_price == Decimal("800.00")
    assert product_record.discount_percentage == 20.0

    deal_record = db_session.get(DealRecord, deal["deal_id"])
    assert deal_record is not None
    assert deal_record.product_id == deal["product_id"]
    assert deal_record.product_snapshot is not None
    assert Decimal(str(deal_record.product_snapshot["current_price"])) == Decimal(
        "800.00"
    )

    persisted_listing = client.get(
        "/api/deals",
        params={"run_id": body["run_id"], "page_size": 100},
    )
    assert persisted_listing.status_code == 200
    persisted = persisted_listing.json()["items"][0]
    assert persisted["product_id"] == deal["product_id"]
    assert persisted["current_price"] == deal["current_price"]
