"""Normalized product domain model and API-facing product schemas."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

PRICE_QUANT = Decimal("0.01")
SUPPORTED_CURRENCIES = frozenset({"INR"})


class Product(BaseModel):
    """A normalized product independent of any marketplace representation."""

    model_config = ConfigDict(str_strip_whitespace=True, from_attributes=True)

    id: str = Field(min_length=1, max_length=64)
    source: str = Field(min_length=1, max_length=50)
    source_product_id: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=500)
    brand: str | None = Field(default=None, max_length=200)
    category: str | None = Field(default=None, max_length=100)
    currency: str = Field(min_length=3, max_length=3)
    current_price: Decimal = Field(ge=0, decimal_places=2)
    original_price: Decimal | None = Field(default=None, ge=0, decimal_places=2)
    discount_percentage: float = Field(default=0.0, ge=0, le=100)
    rating: float | None = Field(default=None, ge=0, le=5)
    review_count: int | None = Field(default=None, ge=0)
    available_sizes: list[str] = Field(default_factory=list)
    product_url: str = Field(min_length=1)
    image_url: str | None = None
    observed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator("currency", mode="before")
    @classmethod
    def _validate_currency(cls, value: Any) -> str:
        if value is None:
            raise ValueError("currency is required")
        currency = str(value).strip().upper()
        if not currency:
            raise ValueError("currency is required")
        if currency not in SUPPORTED_CURRENCIES:
            supported = ", ".join(sorted(SUPPORTED_CURRENCIES))
            raise ValueError(
                f"unsupported currency '{currency}'; supported currencies: {supported}"
            )
        return currency

    @field_validator("current_price", "original_price", mode="before")
    @classmethod
    def _quantize_price(cls, value: Any) -> Decimal | None:
        if value is None:
            return None
        try:
            return Decimal(str(value)).quantize(PRICE_QUANT)
        except (InvalidOperation, ValueError) as exc:
            raise ValueError("price must be a valid number") from exc

    @field_validator("discount_percentage")
    @classmethod
    def _round_discount(cls, value: float) -> float:
        return round(float(value), 2)

    @field_validator("rating")
    @classmethod
    def _round_rating(cls, value: float | None) -> float | None:
        return None if value is None else round(float(value), 2)

    @field_validator("available_sizes", mode="before")
    @classmethod
    def _normalize_sizes(cls, value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            parts: list[Any] = value.split(",")
        elif isinstance(value, (list, tuple, set)):
            parts = list(value)
        else:
            parts = [value]

        result: list[str] = []
        seen: set[str] = set()
        for part in parts:
            size = " ".join(str(part).split()).upper()
            if size and size not in seen:
                seen.add(size)
                result.append(size)
        return result

    @field_validator("product_url", "image_url")
    @classmethod
    def _validate_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        parsed = urlparse(cleaned)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("URL must be an absolute http(s) URL")
        return cleaned

    @field_validator("observed_at")
    @classmethod
    def _ensure_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value

    @model_validator(mode="after")
    def _calculate_discount(self) -> "Product":
        """Always derive the discount from prices; never trust a source value."""
        if (
            self.original_price is not None
            and self.original_price > 0
            and self.current_price < self.original_price
        ):
            discount = (
                (self.original_price - self.current_price)
                / self.original_price
                * Decimal("100")
            )
            self.discount_percentage = round(float(discount), 2)
        else:
            self.discount_percentage = 0.0
        return self


class SourceProduct(BaseModel):
    """Loose product payload emitted by a source adapter before normalization."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore")

    source: str = Field(min_length=1)
    source_product_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    brand: str | None = None
    category: str | None = None
    currency: str | None = None
    current_price: Any = None
    original_price: Any = None
    rating: Any = None
    review_count: Any = None
    available_sizes: Any = None
    product_url: str = Field(min_length=1)
    image_url: str | None = None
    observed_at: datetime | None = None


class ProductSnapshot(BaseModel):
    """Immutable copy of the product fields used to score and display a deal.

    Snapshots are stored with each deal so later catalog refreshes cannot change
    the meaning of a historical score or its displayed prices.
    """

    model_config = ConfigDict(str_strip_whitespace=True, from_attributes=True)

    id: str
    source: str
    source_product_id: str
    title: str
    brand: str | None = None
    category: str | None = None
    currency: str
    current_price: Decimal
    original_price: Decimal | None = None
    discount_percentage: float
    rating: float | None = None
    review_count: int | None = None
    available_sizes: list[str] = Field(default_factory=list)
    product_url: str
    image_url: str | None = None
    observed_at: datetime

    @classmethod
    def from_product(cls, product: Product) -> "ProductSnapshot":
        return cls(**product.model_dump())

    def to_product(self) -> Product:
        return Product.model_validate(self.model_dump())


class ProductRead(BaseModel):
    """Product representation returned by the HTTP API (numeric prices)."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    source: str
    source_product_id: str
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
    observed_at: datetime

    @classmethod
    def from_product(cls, product: Product) -> "ProductRead":
        return cls(
            id=product.id,
            source=product.source,
            source_product_id=product.source_product_id,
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
        )


class ProductListResponse(BaseModel):
    items: list[ProductRead]
    total: int
    page: int
    page_size: int
    pages: int
