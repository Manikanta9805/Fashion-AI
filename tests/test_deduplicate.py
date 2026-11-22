"""Duplicate detection tests."""

from __future__ import annotations

from decimal import Decimal

from app.pipeline.deduplicate import canonicalize_url, deduplicate_products
from tests.helpers import make_product


def test_same_source_and_source_product_id_is_duplicate() -> None:
    left = make_product(
        "a",
        source_product_id="same-id",
        current_price=Decimal("499.00"),
        original_price=Decimal("1499.00"),
    )
    right = make_product(
        "b",
        source_product_id="same-id",
        current_price=Decimal("399.00"),
        original_price=Decimal("1499.00"),
    )
    result = deduplicate_products([left, right])
    assert len(result) == 1
    # The better-value representative is retained.
    assert result[0].current_price == Decimal("399.00")


def test_tracking_parameters_are_removed_from_canonical_url() -> None:
    canonical = canonicalize_url(
        "HTTPS://Example.COM/products/1/?utm_source=feed&b=2&a=1#reviews"
    )
    assert canonical == "https://example.com/products/1?a=1&b=2"


def test_same_canonical_url_is_duplicate() -> None:
    left = make_product(
        "a",
        source_product_id="a",
        product_url="https://example.com/products/1?utm_source=feed",
    )
    right = make_product(
        "b",
        source_product_id="b",
        product_url="https://example.com/products/1?utm_campaign=sale",
    )
    assert len(deduplicate_products([left, right])) == 1


def test_fuzzy_brand_title_and_size_match_is_duplicate() -> None:
    left = make_product(
        "a",
        source_product_id="a",
        brand="Roadster",
        title="Men's Casual Shirt",
        available_sizes=["S", "M"],
        product_url="https://example.com/a",
    )
    right = make_product(
        "b",
        source_product_id="b",
        brand="roadster",
        title="Men's Casual Shirt",
        available_sizes=["M", "S"],
        product_url="https://other.example/b",
    )
    assert len(deduplicate_products([left, right])) == 1


def test_different_size_sets_are_not_merged() -> None:
    left = make_product(
        "a",
        source_product_id="a",
        title="Men's Casual Shirt",
        available_sizes=["S", "M"],
        product_url="https://example.com/a",
    )
    right = make_product(
        "b",
        source_product_id="b",
        title="Men's Casual Shirt",
        available_sizes=["L", "XL"],
        product_url="https://other.example/b",
    )
    assert len(deduplicate_products([left, right])) == 2


def test_one_missing_size_set_is_not_merged_by_fuzzy_match() -> None:
    left = make_product(
        "a",
        source_product_id="a",
        title="Men's Casual Shirt",
        available_sizes=["S", "M"],
        product_url="https://example.com/a",
    )
    right = make_product(
        "b",
        source_product_id="b",
        title="Men's Casual Shirt",
        available_sizes=None,
        product_url="https://other.example/b",
    )
    assert len(deduplicate_products([left, right])) == 2


def test_different_brand_or_title_is_not_merged() -> None:
    left = make_product("a", source_product_id="a", product_url="https://example.com/a")
    right = make_product(
        "b",
        source_product_id="b",
        brand="H&M",
        product_url="https://other.example/b",
    )
    assert len(deduplicate_products([left, right])) == 2

    right = make_product(
        "c",
        source_product_id="c",
        title="Men's Formal Shirt",
        product_url="https://third.example/c",
    )
    assert len(deduplicate_products([left, right])) == 2


def test_unrelated_products_are_kept() -> None:
    products = [
        make_product("a", source_product_id="a", product_url="https://example.com/a"),
        make_product(
            "b",
            source_product_id="b",
            brand="H&M",
            title="Women's Printed Shirt",
            product_url="https://example.com/b",
        ),
    ]
    assert len(deduplicate_products(products)) == 2
