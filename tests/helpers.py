"""Shared test helpers."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from app.models.discovery_run import DiscoveryRequest
from app.models.product import Product


def make_product(product_id: str = "p1", **overrides: Any) -> Product:
    data: dict[str, Any] = {
        "id": product_id,
        "source": "mock",
        "source_product_id": product_id,
        "title": "Men's Casual Shirt",
        "brand": "Roadster",
        "category": "shirts",
        "currency": "INR",
        "current_price": Decimal("499.00"),
        "original_price": Decimal("1499.00"),
        "rating": 4.3,
        "review_count": 1240,
        "available_sizes": ["S", "M", "L"],
        "product_url": f"https://example.com/products/{product_id}",
        "image_url": f"https://example.com/images/{product_id}.jpg",
        "observed_at": datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc),
    }
    data.update(overrides)
    return Product(**data)


def make_request(**overrides: Any) -> DiscoveryRequest:
    data: dict[str, Any] = {
        "sources": ["mock"],
        "category": "shirts",
        "min_discount": 0,
        "sort_by": "score",
        "limit": 50,
    }
    data.update(overrides)
    return DiscoveryRequest(**data)
