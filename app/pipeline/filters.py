"""Configurable product filtering against a DiscoveryRequest."""

from __future__ import annotations

from collections.abc import Iterable

from app.models.discovery_run import DiscoveryRequest
from app.models.product import Product
from app.pipeline.normalize import (
    brand_key,
    normalize_category,
    normalize_size,
)


def filter_products(
    products: Iterable[Product],
    request: DiscoveryRequest,
) -> list[Product]:
    """Apply mandatory and optional filters.

    Optional filters are skipped entirely when not supplied. Products with a
    missing value for an *active* filter are excluded rather than guessed.
    """
    category = normalize_category(request.category)
    if category is None:
        return []

    requested_brands = {
        key
        for key in (brand_key(brand) for brand in (request.brands or []))
        if key is not None
    }
    requested_size = normalize_size(request.size) if request.size else None

    filtered: list[Product] = []
    for product in products:
        if normalize_category(product.category) != category:
            continue

        if product.discount_percentage < request.min_discount:
            continue

        if request.min_price is not None and product.current_price < request.min_price:
            continue
        if request.max_price is not None and product.current_price > request.max_price:
            continue

        if requested_brands:
            if brand_key(product.brand) not in requested_brands:
                continue

        if request.min_rating is not None:
            if product.rating is None or product.rating < request.min_rating:
                continue

        if request.min_review_count is not None:
            if product.review_count is None or product.review_count < request.min_review_count:
                continue

        if requested_size is not None:
            sizes = {
                size
                for size in (normalize_size(value) for value in product.available_sizes)
                if size is not None
            }
            if requested_size not in sizes:
                continue

        filtered.append(product)

    return filtered
