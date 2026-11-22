"""Product validation and request validation tests."""

from __future__ import annotations

from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.models.discovery_run import DiscoveryRequest, SortOption
from tests.helpers import make_product


def test_discount_is_calculated_from_prices() -> None:
    product = make_product(
        current_price=Decimal("499.00"),
        original_price=Decimal("1499.00"),
        discount_percentage=99.0,
    )
    assert product.discount_percentage == 66.71


def test_source_discount_is_not_trusted() -> None:
    product = make_product(
        current_price=Decimal("100.00"),
        original_price=Decimal("100.00"),
        discount_percentage=90.0,
    )
    assert product.discount_percentage == 0.0


def test_missing_original_price_means_zero_discount() -> None:
    product = make_product(original_price=None, discount_percentage=80.0)
    assert product.discount_percentage == 0.0


def test_negative_price_is_rejected() -> None:
    with pytest.raises(ValidationError):
        make_product(current_price=Decimal("-1.00"))


def test_currency_is_explicit_and_validated() -> None:
    assert make_product(currency="inr").currency == "INR"

    with pytest.raises(ValidationError):
        make_product(currency="USD")

    with pytest.raises(ValidationError):
        make_product(currency=None)


def test_invalid_rating_is_rejected() -> None:
    with pytest.raises(ValidationError):
        make_product(rating=5.5)


def test_negative_review_count_is_rejected() -> None:
    with pytest.raises(ValidationError):
        make_product(review_count=-1)


def test_invalid_product_url_is_rejected() -> None:
    with pytest.raises(ValidationError):
        make_product(product_url="not-a-url")


def test_sizes_are_normalized_and_deduplicated() -> None:
    product = make_product(available_sizes="s, m, S, xl")
    assert product.available_sizes == ["S", "M", "XL"]


def test_missing_optional_fields_are_allowed() -> None:
    product = make_product(
        brand=None,
        rating=None,
        review_count=None,
        available_sizes=None,
        image_url=None,
        original_price=None,
    )
    assert product.brand is None
    assert product.rating is None
    assert product.review_count is None
    assert product.available_sizes == []
    assert product.image_url is None
    assert product.discount_percentage == 0.0


def test_optional_request_filters_are_none_by_default() -> None:
    request = DiscoveryRequest(
        sources=["MOCK"],
        category="shirts",
        min_discount=60,
    )
    assert request.sources == ["mock"]
    assert request.min_price is None
    assert request.max_price is None
    assert request.brands is None
    assert request.min_rating is None
    assert request.min_review_count is None
    assert request.size is None
    assert request.sort_by is SortOption.score


def test_request_normalizes_brands_and_size() -> None:
    request = DiscoveryRequest(
        sources=["mock"],
        category="shirts",
        min_discount=60,
        brands=["Roadster", "roadster", " H&M "],
        size=" m ",
    )
    assert request.brands == ["Roadster", "H&M"]
    assert request.size == "M"


def test_request_rejects_inverted_price_range() -> None:
    with pytest.raises(ValidationError):
        DiscoveryRequest(
            sources=["mock"],
            category="shirts",
            min_discount=60,
            min_price=Decimal("2000"),
            max_price=Decimal("1000"),
        )


def test_request_rejects_invalid_sort_and_limit() -> None:
    with pytest.raises(ValidationError):
        DiscoveryRequest(
            sources=["mock"],
            category="shirts",
            min_discount=60,
            sort_by="newest",
        )
    with pytest.raises(ValidationError):
        DiscoveryRequest(
            sources=["mock"],
            category="shirts",
            min_discount=60,
            limit=0,
        )
