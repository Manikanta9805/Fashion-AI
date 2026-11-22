"""Deal scoring, ranking and affiliate-link response models."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.models.product import Product, ProductSnapshot


class ScoreBreakdown(BaseModel):
    """Normalized 0-100 component scores that explain the final deal score."""

    discount: float = Field(ge=0, le=100)
    rating: float = Field(ge=0, le=100)
    reviews: float = Field(ge=0, le=100)
    price_fit: float = Field(ge=0, le=100)
    completeness: float = Field(ge=0, le=100)


class Deal(BaseModel):
    product: Product
    deal_score: float = Field(ge=0, le=100)
    score_breakdown: ScoreBreakdown


class DealRead(BaseModel):
    """Flat deal representation used by discovery and deal-list responses."""

    deal_id: int | None = None
    product_id: str
    source: str
    source_product_id: str
    rank: int = Field(ge=1)
    title: str
    brand: str | None = None
    category: str | None = None
    currency: str = "INR"
    current_price: float
    original_price: float | None = None
    discount_percentage: float
    rating: float | None = None
    review_count: int | None = None
    available_sizes: list[str] = Field(default_factory=list)
    product_url: str
    image_url: str | None = None
    observed_at: datetime | None = None
    deal_score: float
    score_breakdown: ScoreBreakdown

    @classmethod
    def from_deal(
        cls,
        deal: Deal,
        *,
        deal_id: int | None = None,
        rank: int = 1,
    ) -> "DealRead":
        product = deal.product
        return cls(
            deal_id=deal_id,
            product_id=product.id,
            source=product.source,
            source_product_id=product.source_product_id,
            rank=rank,
            title=product.title,
            brand=product.brand,
            category=product.category,
            currency=product.currency,
            current_price=float(product.current_price),
            original_price=(
                float(product.original_price)
                if product.original_price is not None
                else None
            ),
            discount_percentage=product.discount_percentage,
            rating=product.rating,
            review_count=product.review_count,
            available_sizes=list(product.available_sizes),
            product_url=product.product_url,
            image_url=product.image_url,
            observed_at=product.observed_at,
            deal_score=deal.deal_score,
            score_breakdown=deal.score_breakdown,
        )

    @classmethod
    def from_snapshot(
        cls,
        snapshot: ProductSnapshot,
        *,
        deal_score: float,
        score_breakdown: ScoreBreakdown,
        deal_id: int | None = None,
        rank: int = 1,
    ) -> "DealRead":
        """Build a historical deal from its immutable product snapshot."""
        return cls(
            deal_id=deal_id,
            product_id=snapshot.id,
            source=snapshot.source,
            source_product_id=snapshot.source_product_id,
            rank=rank,
            title=snapshot.title,
            brand=snapshot.brand,
            category=snapshot.category,
            currency=snapshot.currency,
            current_price=float(snapshot.current_price),
            original_price=(
                float(snapshot.original_price)
                if snapshot.original_price is not None
                else None
            ),
            discount_percentage=snapshot.discount_percentage,
            rating=snapshot.rating,
            review_count=snapshot.review_count,
            available_sizes=list(snapshot.available_sizes),
            product_url=snapshot.product_url,
            image_url=snapshot.image_url,
            observed_at=snapshot.observed_at,
            deal_score=deal_score,
            score_breakdown=score_breakdown,
        )


class DealListResponse(BaseModel):
    items: list[DealRead]
    total: int
    page: int
    page_size: int
    pages: int
    run_id: str | None = None


class AffiliateLink(BaseModel):
    """Result of an affiliate-link generation attempt."""

    url: str
    is_affiliate: bool
    provider: str | None = None
    disclaimer: str


class AffiliateLinkResponse(AffiliateLink):
    deal_id: int
    product_id: str
