"""Product normalization: source payload -> consistent normalized Product."""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from pydantic import ValidationError

from app.models.product import SUPPORTED_CURRENCIES, Product, SourceProduct

logger = logging.getLogger(__name__)

MAX_NORMALIZATION_REASON_LENGTH = 300
MAX_NORMALIZATION_DIAGNOSTICS = 20


class NormalizationError(ValueError):
    """Raised when a source product cannot be normalized safely."""


@dataclass(frozen=True)
class NormalizationIssue:
    source: str
    source_product_id: str | None
    reason: str


def _truncate_reason(reason: str) -> str:
    """Keep diagnostic reasons short and free of unbounded source payloads."""
    cleaned = " ".join(str(reason).split())
    return cleaned[:MAX_NORMALIZATION_REASON_LENGTH]


def _validation_error_reason(exc: ValidationError) -> str:
    """Summarize validation failures without echoing raw input values."""
    parts: list[str] = []
    for error in exc.errors():
        location = ".".join(str(part) for part in error.get("loc", ()))
        message = str(error.get("msg", "invalid value"))
        parts.append(f"{location}: {message}" if location else message)
    return _truncate_reason("; ".join(parts))


# Canonical category names keep filters predictable across sources.
_CATEGORY_ALIASES: dict[str, str] = {
    "shirt": "shirts",
    "shirts": "shirts",
    "t-shirt": "t-shirts",
    "t-shirts": "t-shirts",
    "tshirt": "t-shirts",
    "tshirts": "t-shirts",
    "t shirt": "t-shirts",
    "t shirts": "t-shirts",
    "tee": "t-shirts",
    "tees": "t-shirts",
    "jean": "jeans",
    "jeans": "jeans",
    "trouser": "trousers",
    "trousers": "trousers",
    "pant": "trousers",
    "pants": "trousers",
    "dress": "dresses",
    "dresses": "dresses",
    "kurta": "kurtas",
    "kurtas": "kurtas",
    "kurti": "kurtis",
    "kurtis": "kurtis",
    "saree": "sarees",
    "sarees": "sarees",
    "shoe": "shoes",
    "shoes": "shoes",
    "sneaker": "sneakers",
    "sneakers": "sneakers",
    "jacket": "jackets",
    "jackets": "jackets",
    "top": "tops",
    "tops": "tops",
    "skirt": "skirts",
    "skirts": "skirts",
    "short": "shorts",
    "shorts": "shorts",
    "sweatshirt": "sweatshirts",
    "sweatshirts": "sweatshirts",
    "hoodie": "hoodies",
    "hoodies": "hoodies",
}

_CURRENCY_PATTERN = re.compile(r"(?i)(rs\.?|inr|₹|\$|£|€)")
_NUMBER_PATTERN = re.compile(r"-?\d+(?:\.\d+)?")


def clean_text(value: Any) -> str | None:
    """Collapse whitespace and return ``None`` for empty values."""
    if value is None:
        return None
    text = " ".join(str(value).split())
    return text or None


def normalize_brand(value: Any) -> str | None:
    """Normalize brand casing while preserving intentionally mixed casing."""
    text = clean_text(value)
    if text is None:
        return None
    if text.isupper() or text.islower():
        text = text.title()
        # Fix common apostrophe casing such as "Levi'S" -> "Levi's".
        text = re.sub(r"'([A-Z])", lambda match: "'" + match.group(1).lower(), text)
    return text


def brand_key(value: Any) -> str | None:
    """Comparison key for brand matching."""
    brand = normalize_brand(value)
    return brand.casefold() if brand else None


def normalize_category(value: Any) -> str | None:
    """Map category aliases to a canonical lower-case category name."""
    text = clean_text(value)
    if text is None:
        return None
    key = " ".join(text.replace("_", " ").casefold().split())
    return _CATEGORY_ALIASES.get(key, key)


def normalize_size(value: Any) -> str | None:
    text = clean_text(value)
    return text.upper() if text else None


def normalize_sizes(value: Any) -> list[str]:
    """Normalize a list or comma/pipe/semicolon separated size string."""
    if value is None:
        return []
    if isinstance(value, str):
        parts: list[Any] = re.split(r"[,|;]", value)
    elif isinstance(value, (list, tuple, set)):
        parts = list(value)
    else:
        parts = [value]

    result: list[str] = []
    seen: set[str] = set()
    for part in parts:
        size = normalize_size(part)
        if size and size not in seen:
            seen.add(size)
            result.append(size)
    return result


def parse_decimal(value: Any) -> Decimal | None:
    """Parse prices such as ``₹1,499.00``, ``Rs. 999`` or ``1299.5``."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, (int, float)):
        try:
            return Decimal(str(value))
        except InvalidOperation:
            return None

    text = str(value).strip()
    if not text:
        return None
    text = text.replace(",", "")
    text = _CURRENCY_PATTERN.sub("", text).strip()
    match = _NUMBER_PATTERN.search(text)
    if not match:
        return None
    try:
        return Decimal(match.group(0))
    except InvalidOperation:
        return None


def parse_rating(value: Any) -> float | None:
    rating = parse_decimal(value)
    if rating is None:
        return None
    as_float = float(rating)
    if as_float < 0 or as_float > 5:
        return None
    return round(as_float, 2)


def parse_review_count(value: Any) -> int | None:
    """Parse counts including simple ``1.2k`` / ``3m`` shorthand."""
    if value is None or isinstance(value, bool):
        return None

    multiplier = 1
    if isinstance(value, str):
        text = value.strip().casefold()
        if text.endswith("k"):
            multiplier = 1_000
            value = text[:-1]
        elif text.endswith("m"):
            multiplier = 1_000_000
            value = text[:-1]

    count = parse_decimal(value)
    if count is None or count < 0:
        return None
    return int(count * multiplier)


def calculate_discount(current_price: Decimal, original_price: Decimal | None) -> float:
    """Calculate discount percentage from validated prices."""
    if original_price is None or original_price <= 0 or current_price >= original_price:
        return 0.0
    discount = (original_price - current_price) / original_price * Decimal("100")
    return round(float(discount), 2)


def build_product_id(source: str, source_product_id: str) -> str:
    """Deterministic internal ID derived from the source identity."""
    namespace = f"fashion-deal:{source.strip().casefold()}:{source_product_id.strip()}"
    return str(uuid5(NAMESPACE_URL, namespace))


def normalize_product(raw: SourceProduct) -> Product:
    """Normalize a single source product.

    Missing optional fields are preserved as ``None``/empty values. Products
    lacking required identity, currency, or price data raise.
    """
    source = clean_text(raw.source)
    source_product_id = clean_text(raw.source_product_id)
    title = clean_text(raw.title)
    product_url = clean_text(raw.product_url)

    if not source or not source_product_id or not title or not product_url:
        raise NormalizationError(
            "source, source_product_id, title and product_url are required"
        )

    currency = clean_text(raw.currency)
    if currency is None:
        raise NormalizationError("currency is required (for example INR)")
    currency = currency.upper()
    if currency not in SUPPORTED_CURRENCIES:
        supported = ", ".join(sorted(SUPPORTED_CURRENCIES))
        raise NormalizationError(
            f"unsupported currency '{currency}'; supported currencies: {supported}"
        )

    current_price = parse_decimal(raw.current_price)
    if current_price is None:
        raise NormalizationError("current_price is required and must be numeric")
    if current_price < 0:
        raise NormalizationError("current_price must be non-negative")

    original_price = parse_decimal(raw.original_price)
    if original_price is not None and original_price < 0:
        original_price = None

    observed_at = raw.observed_at or datetime.now(timezone.utc)
    if observed_at.tzinfo is None:
        observed_at = observed_at.replace(tzinfo=timezone.utc)

    try:
        return Product(
            id=build_product_id(source, source_product_id),
            source=source.casefold(),
            source_product_id=source_product_id,
            title=title,
            brand=normalize_brand(raw.brand),
            category=normalize_category(raw.category),
            currency=currency,
            current_price=current_price,
            original_price=original_price,
            discount_percentage=0.0,
            rating=parse_rating(raw.rating),
            review_count=parse_review_count(raw.review_count),
            available_sizes=normalize_sizes(raw.available_sizes),
            product_url=product_url,
            image_url=clean_text(raw.image_url),
            observed_at=observed_at,
        )
    except ValidationError as exc:
        raise NormalizationError(
            f"invalid product data: {_validation_error_reason(exc)}"
        ) from exc


def normalize_products(
    raw_products: Iterable[SourceProduct],
) -> tuple[list[Product], list[NormalizationIssue]]:
    """Normalize many products, reporting instead of silently hiding failures."""
    products: list[Product] = []
    issues: list[NormalizationIssue] = []

    for raw in raw_products:
        try:
            products.append(normalize_product(raw))
        except NormalizationError as exc:
            issue = NormalizationIssue(
                source=raw.source,
                source_product_id=raw.source_product_id,
                reason=_truncate_reason(str(exc)),
            )
            issues.append(issue)
            logger.warning(
                "Skipping product %s/%s during normalization: %s",
                raw.source,
                raw.source_product_id,
                exc,
            )

    return products, issues
