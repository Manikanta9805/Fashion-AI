"""Deterministic mock product source for local development and tests.

The catalog intentionally includes:
- realistic prices, ratings, review counts and sizes,
- missing optional fields,
- a few feed-style duplicates (same ID, tracked URL, fuzzy title match),
- one size variant that must NOT be merged.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any, ClassVar

from app.models.discovery_run import DiscoveryRequest
from app.models.product import SourceProduct
from app.pipeline.normalize import normalize_category
from app.sources.base import ProductSource

_OBSERVED_AT = datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc)


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")
    return re.sub(r"-+", "-", slug)


def _item(
    source_product_id: str,
    title: str,
    brand: str,
    category: str,
    current_price: Any,
    original_price: Any = None,
    rating: Any = None,
    review_count: Any = None,
    sizes: Any = None,
    *,
    image: bool = True,
    url: str | None = None,
    observed_offset: int = 0,
) -> dict[str, Any]:
    slug = _slugify(f"{brand} {title} {source_product_id}")
    return {
        "source": "mock",
        "source_product_id": source_product_id,
        "title": title,
        "brand": brand,
        "category": category,
        "currency": "INR",
        "current_price": current_price,
        "original_price": original_price,
        "rating": rating,
        "review_count": review_count,
        "available_sizes": sizes,
        "product_url": url
        or f"https://mock-fashion.example/products/{slug}",
        "image_url": (
            f"https://images.mock-fashion.example/{slug}.jpg" if image else None
        ),
        "observed_at": _OBSERVED_AT + timedelta(minutes=observed_offset),
    }


def _catalog() -> list[SourceProduct]:
    items: list[dict[str, Any]] = [
        # ---------------------------- Shirts ----------------------------
        _item("MOCK-SHIRT-001", "Men's Casual Check Shirt", "Roadster", "Shirts",
              "₹499", "₹1,499", 4.3, "1,240", "S,M,L,XL"),
        _item("MOCK-SHIRT-002", "Men's Slim Fit Shirt", "H&M", "Shirts",
              899.0, 2299, "4.1", 860, ["S", "M", "L"], observed_offset=1),
        _item("MOCK-SHIRT-003", "Men's Solid Casual Shirt", "Levi's", "Shirts",
              "₹1,299", "₹2,999", 4.5, 3210, "M,L,XL", observed_offset=2),
        _item("MOCK-SHIRT-004", "Men's Striped Shirt", "US Polo Assn.", "Shirts",
              1599, 3999, 4.2, 540, ["S", "M", "L", "XL"], observed_offset=3),
        _item("MOCK-SHIRT-005", "Men's Formal Shirt", "Peter England", "Shirts",
              699, 1799, 4.0, 2100, "38,40,42", observed_offset=4),
        _item("MOCK-SHIRT-006", "Women's Printed Shirt", "Allen Solly", "Shirts",
              749, 1899, 4.4, 980, ["XS", "S", "M", "L"], observed_offset=5),
        _item("MOCK-SHIRT-007", "Men's Checked Shirt", "Van Heusen", "Shirts",
              999, 2499, 4.1, 430, "M,L,XL", observed_offset=6),
        _item("MOCK-SHIRT-008", "Women's Denim Shirt", "Roadster", "Shirts",
              649, 1599, 4.0, 760, None, observed_offset=7),
        _item("MOCK-SHIRT-009", "Men's Linen Blend Shirt", "H&M", "Shirts",
              1199, 2999, 4.3, 390, ["S", "M", "L", "XL"], observed_offset=8),
        _item("MOCK-SHIRT-010", "Women's Oversized Shirt", "Levi's", "Shirts",
              "₹1,499", "₹3,799", 4.6, 1450, "XS,S,M,L", observed_offset=9),
        _item("MOCK-SHIRT-011", "Women's Printed Cotton Shirt", "Biba", "Shirts",
              899, 2299, 4.2, 620, ["S", "M", "L", "XL"], observed_offset=10),
        _item("MOCK-SHIRT-012", "Women's Floral Shirt", "W", "Shirts",
              799, 1999, 4.1, 510, "S,M,L", observed_offset=11),
        _item("MOCK-SHIRT-013", "Men's Handloom Shirt", "FabIndia", "Shirts",
              1399, 3499, 4.5, 280, ["M", "L", "XL"], observed_offset=12),
        _item("MOCK-SHIRT-014", "Men's Casual Shirt", "Max", "Shirts",
              449, 999, None, None, "M,L,XL", observed_offset=13),
        _item("MOCK-SHIRT-015", "Men's Training Shirt", "HRX", "Shirts",
              599, 1499, 4.2, 880, ["S", "M", "L", "XL"], observed_offset=14),
        _item("MOCK-SHIRT-016", "Men's Printed Shirt", "Peter England", "Shirts",
              549, 1399, 3.8, 190, "M,L", observed_offset=15),
        _item("MOCK-SHIRT-017", "Men's Slim Fit Shirt", "Allen Solly", "Shirts",
              1099, 2799, 4.4, 760, "38,40,42,44", observed_offset=16),
        _item("MOCK-SHIRT-018", "Women's Formal Shirt", "Van Heusen", "Shirts",
              849, 2199, 4.0, 410, ["XS", "S", "M", "L"], observed_offset=17),
        _item("MOCK-SHIRT-019", "Men's Denim Shirt", "Roadster", "Shirts",
              899, 2299, 4.1, 670, "M,L,XL", observed_offset=18),
        _item("MOCK-SHIRT-020", "Women's Oversized Shirt", "H&M", "Shirts",
              999, 2499, 4.3, 530, "XS,S,M,L", observed_offset=19),
        _item("MOCK-SHIRT-021", "Men's Checked Shirt", "Levi's", "Shirts",
              1699, 3499, 4.4, 1120, "M,L,XL", observed_offset=20),
        _item("MOCK-SHIRT-022", "Women's Solid Shirt", "US Polo Assn.", "Shirts",
              1299, 3299, 4.2, 340, "S,M,L", observed_offset=21),
        _item("MOCK-SHIRT-023", "Women's Casual Shirt", "Max", "Shirts",
              399, 899, 3.7, 220, "S,M,L", image=False, observed_offset=22),
        _item("MOCK-SHIRT-024", "Women's Silk Shirt", "FabIndia", "Shirts",
              1899, 4799, 4.6, 160, "S,M,L", observed_offset=23),

        # Feed duplicate: same source + source_product_id, better price.
        _item("MOCK-SHIRT-001", "Men's Casual Check Shirt", "Roadster", "Shirts",
              "₹479", "₹1,499", 4.3, "1,240", "S,M,L,XL", observed_offset=24),

        # Feed duplicate: same product URL with tracking parameters.
        _item(
            "MOCK-SHIRT-026",
            "Men's Slim Fit Shirt",
            "H&M",
            "Shirts",
            "₹879",
            "₹2,299",
            4.1,
            860,
            "S,M,L",
            url="https://mock-fashion.example/products/h-m-men-s-slim-fit-shirt-mock-shirt-002"
            "?utm_source=affiliate&utm_medium=feed",
            observed_offset=25,
        ),

        # Fuzzy duplicate: different ID/URL, same brand + title + sizes.
        _item(
            "MOCK-SHIRT-027",
            "Women's Printed Shirt",
            "Allen Solly",
            "Shirts",
            "₹739",
            "₹1,899",
            4.4,
            990,
            "XS,S,M,L",
            url="https://mock-fashion.example/products/allen-solly-womens-printed-shirt-alt",
            observed_offset=26,
        ),

        # Size variant: same title/brand but different size set; must NOT merge.
        _item(
            "MOCK-SHIRT-028",
            "Women's Printed Shirt",
            "Allen Solly",
            "Shirts",
            "₹729",
            "₹1,899",
            4.4,
            980,
            "S,M",
            url="https://mock-fashion.example/products/allen-solly-womens-printed-shirt-variant",
            observed_offset=27,
        ),

        # Another fuzzy duplicate (filtered out by 60% discount in the example).
        _item(
            "MOCK-SHIRT-029",
            "Men's Solid Casual Shirt",
            "Levi's",
            "Shirts",
            "₹1,279",
            "₹2,999",
            4.5,
            3210,
            "M,L,XL",
            url="https://mock-fashion.example/products/levis-mens-solid-casual-shirt-alt",
            observed_offset=28,
        ),

        # --------------------------- T-Shirts ---------------------------
        _item("MOCK-TSHIRT-001", "Men's Cotton T-Shirt", "H&M", "T-Shirts",
              399, 999, 4.2, 2300, "S,M,L,XL", observed_offset=29),
        _item("MOCK-TSHIRT-002", "Men's Graphic T-Shirt", "Roadster", "T-Shirts",
              349, 799, 4.0, 1500, "M,L,XL", observed_offset=30),
        _item("MOCK-TSHIRT-003", "Men's Dri-FIT T-Shirt", "Nike", "T-Shirts",
              999, 2499, 4.5, 4200, ["S", "M", "L", "XL"], observed_offset=31),
        _item("MOCK-TSHIRT-004", "Women's Training T-Shirt", "Puma", "T-Shirts",
              699, 1499, 4.3, 1800, "XS,S,M,L", observed_offset=32),
        _item("MOCK-TSHIRT-005", "Men's Originals T-Shirt", "Adidas", "T-Shirts",
              1199, 2499, 4.4, 2100, "S,M,L,XL", observed_offset=33),
        _item("MOCK-TSHIRT-006", "Women's Rapid-Dry T-Shirt", "HRX", "T-Shirts",
              499, 999, 4.1, 900, "S,M,L", observed_offset=34),
        _item("MOCK-TSHIRT-007", "Men's Printed T-Shirt", "Max", "T-Shirts",
              249, 599, 3.8, 600, "M,L,XL", observed_offset=35),
        _item("MOCK-TSHIRT-008", "Men's Logo T-Shirt", "Levi's", "T-Shirts",
              799, 1599, 4.2, 750, "S,M,L", observed_offset=36),
        _item("MOCK-TSHIRT-009", "Women's Relaxed T-Shirt", "W", "T-Shirts",
              449, 999, 4.0, 480, "S,M,L", observed_offset=37),
        _item("MOCK-TSHIRT-010", "Men's Polo T-Shirt", "US Polo Assn.", "T-Shirts",
              899, 1999, 4.3, 1100, "M,L,XL", observed_offset=38),

        # ----------------------------- Jeans -----------------------------
        _item("MOCK-JEANS-001", "Men's 511 Slim Jeans", "Levi's", "Jeans",
              1999, 3999, 4.5, 5200, "30,32,34,36", observed_offset=39),
        _item("MOCK-JEANS-002", "Men's Skinny Jeans", "Roadster", "Jeans",
              899, 1999, 4.0, 2100, "30,32,34", observed_offset=40),
        _item("MOCK-JEANS-003", "Women's High-Waist Jeans", "H&M", "Jeans",
              1299, 2499, 4.2, 1300, "26,28,30", observed_offset=41),
        _item("MOCK-JEANS-004", "Men's Straight Jeans", "US Polo Assn.", "Jeans",
              1599, 2999, 4.1, 640, ["32", "34", "36"], observed_offset=42),
        _item("MOCK-JEANS-005", "Women's Slim Jeans", "Max", "Jeans",
              699, 1499, 3.9, 520, "26,28,30", observed_offset=43),
        _item("MOCK-JEANS-006", "Women's 721 High-Rise Jeans", "Levi's", "Jeans",
              2199, 4499, 4.6, 1800, "26,28,30", observed_offset=44),
        _item("MOCK-JEANS-007", "Women's Mom Jeans", "Roadster", "Jeans",
              999, 2199, 4.1, 980, "26,28,30", observed_offset=45),
        _item("MOCK-JEANS-008", "Men's Regular Jeans", "Peter England", "Jeans",
              1199, 2499, 4.0, 430, "32,34,36", observed_offset=46),
        _item("MOCK-JEANS-009", "Men's Stretch Jeans", "HRX", "Jeans",
              1099, 2299, 4.2, 760, "30,32,34", observed_offset=47),
        _item("MOCK-JEANS-010", "Women's Wide-Leg Jeans", "W", "Jeans",
              1399, 2799, 4.3, 610, "26,28,30", observed_offset=48),

        # ---------------------------- Dresses ---------------------------
        _item("MOCK-DRESS-001", "Women's Printed Kurta Dress", "Biba", "Dresses",
              899, 1999, 4.2, 700, "XS,S,M,L", observed_offset=49),
        _item("MOCK-DRESS-002", "Women's A-Line Dress", "W", "Dresses",
              1099, 2499, 4.1, 450, "S,M,L", observed_offset=50),
        _item("MOCK-DRESS-003", "Women's Ribbed Dress", "H&M", "Dresses",
              799, 1799, 4.0, 380, "XS,S,M", observed_offset=51),
        _item("MOCK-DRESS-004", "Women's Cotton Dress", "FabIndia", "Dresses",
              1499, 2999, 4.4, 220, "S,M,L", observed_offset=52),
        _item("MOCK-DRESS-005", "Women's Floral Dress", "Max", "Dresses",
              599, 1299, 3.8, 310, "S,M,L", observed_offset=53),
        _item("MOCK-DRESS-006", "Women's Bodycon Dress", "Roadster", "Dresses",
              699, 1599, 4.0, 540, "XS,S,M", observed_offset=54),
        _item("MOCK-DRESS-007", "Women's Shirt Dress", "Allen Solly", "Dresses",
              1299, 2799, 4.3, 260, "S,M,L", observed_offset=55),
        _item("MOCK-DRESS-008", "Women's Anarkali Dress", "Biba", "Dresses",
              1899, 3999, 4.5, 340, "S,M,L", observed_offset=56),

        # ----------------------------- Shoes ----------------------------
        _item("MOCK-SHOE-001", "Men's Revolution Running Shoes", "Nike", "Shoes",
              2499, 4999, 4.4, 3200, "UK 6,UK 7,UK 8,UK 9", observed_offset=57),
        _item("MOCK-SHOE-002", "Men's Daily Sneakers", "Adidas", "Shoes",
              1999, 3999, 4.3, 2100, ["UK 7", "UK 8", "UK 9"], observed_offset=58),
        _item("MOCK-SHOE-003", "Women's Softride Shoes", "Puma", "Shoes",
              1799, 3499, 4.2, 1500, "UK 4,UK 5,UK 6", observed_offset=59),
        _item("MOCK-SHOE-004", "Men's Casual Sneakers", "Roadster", "Shoes",
              899, 1999, 3.9, 700, "UK 7,UK 8,UK 9", observed_offset=60),
        _item("MOCK-SHOE-005", "Men's Training Shoes", "HRX", "Shoes",
              1499, 2999, 4.1, 950, "UK 7,UK 8,UK 9", observed_offset=61),
        _item("MOCK-SHOE-006", "Women's Everyday Flats", "Max", "Shoes",
              499, 999, 3.7, 300, "UK 4,UK 5,UK 6", observed_offset=62),

        # ----------------------------- Kurtas ---------------------------
        _item("MOCK-KURTA-001", "Women's Straight Kurta", "Biba", "Kurtas",
              799, 1799, 4.2, 1200, "S,M,L,XL", observed_offset=63),
        _item("MOCK-KURTA-002", "Women's Cotton Kurta", "FabIndia", "Kurtas",
              1299, 2599, 4.5, 680, "S,M,L", observed_offset=64),
        _item("MOCK-KURTA-003", "Women's Printed Kurta", "W", "Kurtas",
              699, 1599, 4.1, 540, "S,M,L", observed_offset=65),
        _item("MOCK-KURTA-004", "Women's Embroidered Kurta", "Libas", "Kurtas",
              999, 2199, 4.3, 860, "S,M,L,XL", observed_offset=66),
        _item("MOCK-KURTA-005", "Women's Solid Kurta", "Max", "Kurtas",
              449, 999, 3.8, 300, "S,M,L", observed_offset=67),
        _item("MOCK-KURTA-006", "Women's Anarkali Kurta", "Biba", "Kurtas",
              1499, 2999, 4.4, 410, "S,M,L", observed_offset=68),
    ]
    return [SourceProduct(**item) for item in items]


class MockProductSource(ProductSource):
    """Local, deterministic source used to exercise the full pipeline."""

    name: ClassVar[str] = "mock"
    display_name: ClassVar[str] = "Mock fashion catalog"
    is_integrated: ClassVar[bool] = True

    def fetch_products(self, request: DiscoveryRequest) -> list[SourceProduct]:
        requested_category = normalize_category(request.category)
        if requested_category is None:
            return []
        return [
            product
            for product in _catalog()
            if normalize_category(product.category) == requested_category
        ]
