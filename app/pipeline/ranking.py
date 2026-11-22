"""Deterministic ranking of scored deals."""

from __future__ import annotations

from app.models.deal import Deal
from app.models.discovery_run import SortOption
from app.pipeline.deduplicate import canonicalize_url


def _sort_key(deal: Deal, sort_by: SortOption) -> tuple:
    product = deal.product

    if sort_by == SortOption.discount:
        return (-product.discount_percentage, -deal.deal_score, product.id)
    if sort_by == SortOption.rating:
        return (
            product.rating is None,
            -(product.rating or 0.0),
            -(product.review_count or 0),
            -deal.deal_score,
            product.id,
        )
    if sort_by == SortOption.popularity:
        return (
            product.review_count is None,
            -(product.review_count or 0),
            -(product.rating or 0.0),
            -deal.deal_score,
            product.id,
        )
    # Default: deal score.
    return (-deal.deal_score, float(product.current_price), product.id)


def rank_deals(
    deals: list[Deal],
    sort_by: SortOption = SortOption.score,
) -> list[Deal]:
    """Sort deals and guarantee one entry per product/URL in the result."""
    ordered = sorted(deals, key=lambda deal: _sort_key(deal, sort_by))

    ranked: list[Deal] = []
    seen_ids: set[str] = set()
    seen_urls: set[str] = set()

    for deal in ordered:
        product = deal.product
        url_key = canonicalize_url(product.product_url)
        if product.id in seen_ids:
            continue
        if url_key and url_key in seen_urls:
            continue

        seen_ids.add(product.id)
        if url_key:
            seen_urls.add(url_key)
        ranked.append(deal)

    return ranked
