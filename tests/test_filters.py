"""Filter behavior tests, including optional-filter handling."""

from __future__ import annotations

from decimal import Decimal

from app.pipeline.filters import filter_products
from tests.helpers import make_product, make_request


def _products():
    return [
        make_product(
            "p1",
            brand="Roadster",
            current_price=Decimal("499.00"),
            original_price=Decimal("1499.00"),
            rating=4.3,
            review_count=1240,
            available_sizes=["S", "M"],
        ),
        make_product(
            "p2",
            brand="H&M",
            current_price=Decimal("1000.00"),
            original_price=Decimal("2000.00"),
            rating=4.5,
            review_count=500,
            available_sizes=["M"],
        ),
        make_product(
            "p3",
            brand="Roadster",
            current_price=Decimal("1500.00"),
            original_price=Decimal("5000.00"),
            rating=None,
            review_count=None,
            available_sizes=None,
        ),
        make_product(
            "p4",
            brand="Roadster",
            current_price=Decimal("2500.00"),
            original_price=Decimal("7143.00"),
            rating=4.4,
            review_count=3000,
            available_sizes=["M"],
        ),
        make_product(
            "p5",
            brand="Roadster",
            category="jeans",
            current_price=Decimal("800.00"),
            original_price=Decimal("2286.00"),
            rating=4.2,
            review_count=800,
            available_sizes=["M"],
        ),
    ]


def test_mandatory_filters_apply() -> None:
    request = make_request(min_discount=60)
    result = filter_products(_products(), request)
    assert {product.id for product in result} == {"p1", "p3", "p4"}


def test_optional_filters_are_truly_optional() -> None:
    request = make_request(min_discount=60)
    result = filter_products(_products(), request)
    # p3 has no rating, reviews, or sizes and must still pass when those
    # optional filters are omitted.
    assert "p3" in {product.id for product in result}


def test_min_rating_excludes_missing_rating_when_active() -> None:
    request = make_request(min_discount=60, min_rating=4.0)
    result = filter_products(_products(), request)
    assert {product.id for product in result} == {"p1", "p4"}


def test_min_review_count_excludes_missing_count_when_active() -> None:
    request = make_request(min_discount=60, min_review_count=1000)
    result = filter_products(_products(), request)
    assert {product.id for product in result} == {"p1", "p4"}


def test_brand_filter_is_case_insensitive() -> None:
    request = make_request(min_discount=60, brands=["roadster"])
    result = filter_products(_products(), request)
    assert {product.id for product in result} == {"p1", "p3", "p4"}


def test_size_filter_excludes_missing_sizes_when_active() -> None:
    request = make_request(min_discount=60, size="M")
    result = filter_products(_products(), request)
    assert {product.id for product in result} == {"p1", "p4"}


def test_price_range_filters() -> None:
    request = make_request(min_discount=60, max_price=Decimal("1000"))
    result = filter_products(_products(), request)
    assert {product.id for product in result} == {"p1"}

    request = make_request(min_discount=60, min_price=Decimal("1000"))
    result = filter_products(_products(), request)
    assert {product.id for product in result} == {"p3", "p4"}


def test_category_matching_is_canonicalized() -> None:
    request = make_request(category="Shirts", min_discount=60)
    result = filter_products(_products(), request)
    assert "p5" not in {product.id for product in result}
    assert {product.id for product in result} == {"p1", "p3", "p4"}


def test_min_discount_is_inclusive() -> None:
    request = make_request(min_discount=60)
    result = filter_products(_products(), request)
    assert all(product.discount_percentage >= 60 for product in result)
    assert "p2" not in {product.id for product in result}
