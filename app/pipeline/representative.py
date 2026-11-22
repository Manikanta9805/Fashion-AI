"""Single source of truth for choosing a duplicate's representative product.

The discovery pipeline and the database repository both use these helpers. This
prevents the pipeline from scoring one duplicate while persistence silently
stores another version of the same product ID.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from app.models.product import Product


def completeness_count(product: Product) -> int:
    """Count optional product fields that are present and non-empty."""
    fields = (
        product.brand,
        product.category,
        product.rating,
        product.review_count,
        product.available_sizes,
        product.image_url,
        product.original_price,
    )
    return sum(1 for value in fields if value not in (None, [], ""))


def preference_key(product: Product) -> tuple[int, float, float, int, float]:
    """Deterministic ordering for duplicate representatives.

    Richer records win before price. This keeps a lower-discount but complete
    record from being replaced by a sparse record with a bigger discount.
    """
    return (
        completeness_count(product),
        product.discount_percentage,
        product.rating or 0.0,
        product.review_count or 0,
        -float(product.current_price),
    )


def prefer_product(left: Product, right: Product) -> Product:
    """Keep the richer / better-value representative of a duplicate pair."""
    return right if preference_key(right) > preference_key(left) else left


def select_by_identity(
    products: Iterable[Product],
    *,
    overrides: Mapping[str, Product] | None = None,
) -> list[Product]:
    """Select one product per internal ID using the shared preference rule.

    ``overrides`` lets the discovery service pin the exact representative that
    was scored for a deal. That product always wins for its ID, even if another
    copy of the same ID appears later in the source feed.
    """
    selected: dict[str, Product] = {}
    for product in products:
        current = selected.get(product.id)
        if current is None or preference_key(product) > preference_key(current):
            selected[product.id] = product

    if overrides:
        selected.update(overrides)

    return list(selected.values())
