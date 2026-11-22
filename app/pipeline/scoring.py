"""Transparent, deterministic rule-based deal scoring."""

from __future__ import annotations

import math
from dataclasses import dataclass

from app.models.deal import Deal, ScoreBreakdown
from app.models.discovery_run import DiscoveryRequest
from app.models.product import Product


def _clamp(value: float) -> float:
    return max(0.0, min(100.0, value))


@dataclass(frozen=True)
class ScoringWeights:
    """Weights for the five scoring signals. They are normalized to sum to 1."""

    discount: float = 0.40
    rating: float = 0.25
    reviews: float = 0.15
    price_fit: float = 0.10
    completeness: float = 0.10

    def __post_init__(self) -> None:
        values = self.as_dict()
        if any(value < 0 for value in values.values()):
            raise ValueError("scoring weights must be non-negative")
        if sum(values.values()) <= 0:
            raise ValueError("at least one scoring weight must be positive")

    def as_dict(self) -> dict[str, float]:
        return {
            "discount": self.discount,
            "rating": self.rating,
            "reviews": self.reviews,
            "price_fit": self.price_fit,
            "completeness": self.completeness,
        }

    def normalized(self) -> "ScoringWeights":
        total = sum(self.as_dict().values())
        return ScoringWeights(
            **{name: value / total for name, value in self.as_dict().items()}
        )


DEFAULT_WEIGHTS = ScoringWeights()


def _discount_component(product: Product) -> float:
    # 80%+ discount is treated as the maximum useful signal.
    return _clamp(product.discount_percentage / 80.0 * 100.0)


def _rating_component(product: Product) -> float:
    # A missing rating contributes zero, never a perfect score.
    if product.rating is None:
        return 0.0
    return _clamp(product.rating / 5.0 * 100.0)


def _reviews_component(product: Product) -> float:
    # Log scale: 10,000+ reviews approaches the maximum.
    if product.review_count is None or product.review_count <= 0:
        return 0.0
    value = math.log10(product.review_count + 1) / math.log10(10_001)
    return _clamp(value * 100.0)


def _price_fit_component(product: Product, request: DiscoveryRequest) -> float:
    # When a budget is supplied, cheaper eligible products score higher.
    if request.max_price is None or request.max_price <= 0:
        return 50.0
    ratio = float(product.current_price / request.max_price)
    return _clamp((1.0 - ratio) * 100.0)


def _completeness_component(product: Product) -> float:
    fields = (
        product.brand,
        product.category,
        product.rating,
        product.review_count,
        product.available_sizes,
        product.image_url,
        product.original_price,
    )
    present = sum(1 for value in fields if value not in (None, [], ""))
    return present / len(fields) * 100.0


def score_product(
    product: Product,
    request: DiscoveryRequest,
    weights: ScoringWeights = DEFAULT_WEIGHTS,
) -> Deal:
    """Score one product on a 0-100 scale with an explainable breakdown."""
    normalized_weights = weights.normalized()
    breakdown = ScoreBreakdown(
        discount=round(_discount_component(product), 2),
        rating=round(_rating_component(product), 2),
        reviews=round(_reviews_component(product), 2),
        price_fit=round(_price_fit_component(product, request), 2),
        completeness=round(_completeness_component(product), 2),
    )
    total = (
        breakdown.discount * normalized_weights.discount
        + breakdown.rating * normalized_weights.rating
        + breakdown.reviews * normalized_weights.reviews
        + breakdown.price_fit * normalized_weights.price_fit
        + breakdown.completeness * normalized_weights.completeness
    )
    return Deal(
        product=product,
        deal_score=round(_clamp(total), 2),
        score_breakdown=breakdown,
    )


def score_products(
    products: list[Product],
    request: DiscoveryRequest,
    weights: ScoringWeights = DEFAULT_WEIGHTS,
) -> list[Deal]:
    return [score_product(product, request, weights) for product in products]
