"""Normalization tests."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.models.product import SourceProduct
from app.pipeline.normalize import (
    NormalizationError,
    build_product_id,
    calculate_discount,
    normalize_brand,
    normalize_category,
    normalize_product,
    normalize_products,
    normalize_sizes,
    parse_decimal,
    parse_review_count,
)


def _raw(**overrides) -> SourceProduct:
    data = {
        "source": "mock",
        "source_product_id": "1",
        "title": "  Men's   Shirt ",
        "brand": "  roadster ",
        "category": "T-Shirts",
        "currency": "INR",
        "current_price": "₹1,499.00",
        "original_price": "₹2,999.00",
        "rating": "4.5",
        "review_count": "12,340",
        "available_sizes": "s, m, S",
        "product_url": "https://example.com/p/1",
        "image_url": "https://example.com/i/1.jpg",
    }
    data.update(overrides)
    return SourceProduct(**data)


def test_normalizes_realistic_source_payload() -> None:
    product = normalize_product(_raw())
    assert product.title == "Men's Shirt"
    assert product.brand == "Roadster"
    assert product.category == "t-shirts"
    assert product.currency == "INR"
    assert product.current_price == Decimal("1499.00")
    assert product.original_price == Decimal("2999.00")
    assert product.discount_percentage == 50.02
    assert product.rating == 4.5
    assert product.review_count == 12340
    assert product.available_sizes == ["S", "M"]


def test_missing_optional_fields_do_not_discard_product() -> None:
    product = normalize_product(
        _raw(
            brand=None,
            original_price=None,
            rating=None,
            review_count=None,
            available_sizes=None,
            image_url=None,
        )
    )
    assert product.brand is None
    assert product.original_price is None
    assert product.rating is None
    assert product.review_count is None
    assert product.available_sizes == []
    assert product.image_url is None
    assert product.discount_percentage == 0.0


def test_invalid_current_price_raises() -> None:
    with pytest.raises(NormalizationError):
        normalize_product(_raw(current_price="not a price"))


def test_missing_currency_is_rejected() -> None:
    with pytest.raises(NormalizationError, match="currency is required"):
        normalize_product(_raw(currency=None))


def test_unsupported_currency_is_rejected() -> None:
    with pytest.raises(NormalizationError, match="unsupported currency 'USD'"):
        normalize_product(_raw(currency="USD"))


def test_currency_is_case_insensitive_and_normalized() -> None:
    product = normalize_product(_raw(currency="inr"))
    assert product.currency == "INR"


def test_missing_required_identity_raises() -> None:
    with pytest.raises(NormalizationError):
        normalize_product(_raw(product_url="not-a-url"))


def test_normalize_products_reports_bad_rows_and_keeps_good_rows() -> None:
    products, issues = normalize_products(
        [_raw(), _raw(source_product_id="2", current_price=None)]
    )
    assert len(products) == 1
    assert len(issues) == 1
    assert issues[0].source_product_id == "2"


def test_normalize_products_continues_after_multiple_invalid_rows() -> None:
    products, issues = normalize_products(
        [
            _raw(source_product_id="good-1"),
            _raw(source_product_id="bad-price", current_price="not a price"),
            _raw(source_product_id="bad-currency", currency="USD"),
            _raw(source_product_id="missing-currency", currency=None),
            _raw(source_product_id="good-2"),
        ]
    )

    assert {product.source_product_id for product in products} == {
        "good-1",
        "good-2",
    }
    assert {issue.source_product_id for issue in issues} == {
        "bad-price",
        "bad-currency",
        "missing-currency",
    }
    assert all(issue.source == "mock" for issue in issues)
    assert all(issue.reason for issue in issues)


def test_discount_calculation() -> None:
    assert calculate_discount(Decimal("499"), Decimal("1499")) == 66.71
    assert calculate_discount(Decimal("100"), None) == 0.0
    assert calculate_discount(Decimal("200"), Decimal("100")) == 0.0
    assert calculate_discount(Decimal("0"), Decimal("100")) == 100.0


def test_price_parsing_variants() -> None:
    assert parse_decimal("Rs. 999") == Decimal("999")
    assert parse_decimal("1,299") == Decimal("1299")
    assert parse_decimal("₹1,499.00") == Decimal("1499.00")
    assert parse_decimal(1299.5) == Decimal("1299.5")
    assert parse_decimal(None) is None
    assert parse_decimal("free") is None


def test_review_count_parsing() -> None:
    assert parse_review_count("1,240") == 1240
    assert parse_review_count("1.2k") == 1200
    assert parse_review_count("3m") == 3_000_000
    assert parse_review_count(-5) is None


def test_text_normalization() -> None:
    assert normalize_brand("LEVI'S") == "Levi's"
    assert normalize_brand("  H&M ") == "H&M"
    assert normalize_category("Shirt") == "shirts"
    assert normalize_category("T-Shirts") == "t-shirts"
    assert normalize_category("Dresses") == "dresses"
    assert normalize_sizes("S, m, S") == ["S", "M"]


def test_product_id_is_deterministic() -> None:
    first = build_product_id("mock", "ABC-1")
    second = build_product_id("mock", "ABC-1")
    other_source = build_product_id("other", "ABC-1")
    assert first == second
    assert first != other_source
