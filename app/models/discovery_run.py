"""Discovery request, run summary and discovery response models."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.deal import DealRead


class SortOption(str, Enum):
    score = "score"
    discount = "discount"
    rating = "rating"
    popularity = "popularity"


class DiscoveryRunStatus(str, Enum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"


class NormalizationDiagnostic(BaseModel):
    """Bounded, non-secret explanation of a rejected source product."""

    model_config = ConfigDict(str_strip_whitespace=True)

    source: str = Field(min_length=1, max_length=100)
    source_product_id: str | None = Field(default=None, max_length=200)
    reason: str = Field(min_length=1, max_length=300)


class DiscoveryRequest(BaseModel):
    """User-supplied discovery criteria.

    Only ``sources``, ``category`` and ``min_discount`` are mandatory. Every
    other filter is applied only when explicitly supplied.
    """

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    sources: list[str] = Field(min_length=1)
    category: str = Field(min_length=1)
    min_discount: float = Field(ge=0, le=100)
    min_price: Decimal | None = Field(default=None, ge=0)
    max_price: Decimal | None = Field(default=None, ge=0)
    brands: list[str] | None = None
    min_rating: float | None = Field(default=None, ge=0, le=5)
    min_review_count: int | None = Field(default=None, ge=0)
    size: str | None = None
    sort_by: SortOption = SortOption.score
    limit: int = Field(default=50, ge=1, le=200)

    @field_validator("sources")
    @classmethod
    def _normalize_sources(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for value in values:
            source = value.strip().casefold()
            if source and source not in seen:
                seen.add(source)
                cleaned.append(source)
        if not cleaned:
            raise ValueError("at least one source is required")
        return cleaned

    @field_validator("brands")
    @classmethod
    def _normalize_brands(cls, values: list[str] | None) -> list[str] | None:
        if values is None:
            return None
        cleaned: list[str] = []
        seen: set[str] = set()
        for value in values:
            brand = value.strip()
            key = brand.casefold()
            if brand and key not in seen:
                seen.add(key)
                cleaned.append(brand)
        return cleaned or None

    @field_validator("size")
    @classmethod
    def _normalize_size(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.split()).upper()
        return cleaned or None

    @model_validator(mode="after")
    def _validate_price_range(self) -> "DiscoveryRequest":
        if (
            self.min_price is not None
            and self.max_price is not None
            and self.min_price > self.max_price
        ):
            raise ValueError("min_price must be less than or equal to max_price")
        return self


class DiscoveryRunSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    status: DiscoveryRunStatus
    sources: list[str]
    category: str
    sort_by: SortOption
    total_products_collected: int
    total_products_after_filtering: int
    total_unique_products: int
    total_deals: int
    total_products_fetched: int = 0
    total_products_normalized: int = 0
    total_products_filtered: int = 0
    total_products_deduplicated: int = 0
    total_products_scored: int = 0
    normalization_issue_count: int = 0
    created_at: datetime
    completed_at: datetime | None = None
    error_message: str | None = None

    @classmethod
    def from_record(cls, record: Any) -> "DiscoveryRunSummary":
        collected = int(record.total_products_collected or 0)
        after_filtering = int(record.total_products_after_filtering or 0)
        unique = int(record.total_unique_products or 0)
        return cls(
            id=record.id,
            status=record.status,
            sources=list(record.sources or []),
            category=record.category,
            sort_by=record.sort_by,
            total_products_collected=collected,
            total_products_after_filtering=after_filtering,
            total_unique_products=unique,
            total_deals=int(record.total_deals or 0),
            total_products_fetched=collected,
            total_products_normalized=int(
                getattr(record, "total_products_normalized", 0) or 0
            ),
            total_products_filtered=after_filtering,
            total_products_deduplicated=unique,
            total_products_scored=int(
                getattr(record, "total_products_scored", 0) or 0
            ),
            normalization_issue_count=int(
                getattr(record, "normalization_issue_count", 0) or 0
            ),
            created_at=record.created_at,
            completed_at=record.completed_at,
            error_message=record.error_message,
        )


class DiscoveryRunDetail(DiscoveryRunSummary):
    request: DiscoveryRequest
    deals: list[DealRead] = Field(default_factory=list)
    normalization_diagnostics: list[NormalizationDiagnostic] = Field(
        default_factory=list
    )


class DiscoveryRunListResponse(BaseModel):
    items: list[DiscoveryRunSummary]
    total: int
    page: int
    page_size: int
    pages: int


class DiscoveryResponse(BaseModel):
    run_id: str
    status: DiscoveryRunStatus
    sources: list[str]
    category: str
    sort_by: SortOption
    total_products_collected: int
    total_products_after_filtering: int
    total_unique_products: int
    total_deals: int
    total_products_fetched: int = 0
    total_products_normalized: int = 0
    total_products_filtered: int = 0
    total_products_deduplicated: int = 0
    total_products_scored: int = 0
    normalization_issues: int = 0
    normalization_issue_count: int = 0
    normalization_diagnostics: list[NormalizationDiagnostic] = Field(
        default_factory=list
    )
    deals: list[DealRead]
