"""API endpoint tests using httpx/TestClient and the mock source."""

from __future__ import annotations

from fastapi.testclient import TestClient

DISCOVERY_PAYLOAD = {
    "sources": ["mock"],
    "category": "shirts",
    "min_discount": 60,
    "max_price": 2000,
    "min_rating": 4.0,
    "sort_by": "discount",
}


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
    assert body["total_products_after_filtering"] <= body["total_products_collected"]
    assert body["total_unique_products"] <= body["total_products_after_filtering"]
    assert body["total_deals"] == body["total_unique_products"]
    assert body["deals"]

    first = body["deals"][0]
    for key in (
        "deal_id",
        "product_id",
        "rank",
        "title",
        "brand",
        "current_price",
        "original_price",
        "discount_percentage",
        "deal_score",
        "product_url",
        "score_breakdown",
    ):
        assert key in first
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
