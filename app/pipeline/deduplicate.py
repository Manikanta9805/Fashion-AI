"""Duplicate detection for normalized products.

Strategy (in order):
1. Exact ``(source, source_product_id)`` identity.
2. Canonicalized product URL (tracking parameters removed).
3. Conservative fuzzy match on normalized brand + title + size signature.

The fuzzy fallback is deliberately strict. It refuses to merge products with
different size sets and requires a high title-token similarity. It does not
understand colours, materials, or marketplace-specific variant identifiers, so
some true duplicates may remain separate.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from app.models.product import Product
from app.pipeline.normalize import brand_key, normalize_category, normalize_size

_TRACKING_KEYS = {
    "fbclid",
    "gclid",
    "dclid",
    "msclkid",
    "aff_id",
    "affiliate_id",
    "affid",
    "ref",
    "referrer",
    "source",
    "campaign",
    "tag",
    "linkcode",
    "pid",
    "cid",
    "clickid",
    "icid",
    "ncid",
    "sr_share",
}
_TRACKING_PREFIXES = ("utm_",)
_TITLE_SIMILARITY_THRESHOLD = 0.9


def canonicalize_url(url: str) -> str:
    """Create a comparison URL by dropping tracking noise and fragments."""
    raw = (url or "").strip()
    if not raw:
        return ""

    try:
        parts = urlsplit(raw)
    except ValueError:
        return raw.casefold()

    scheme = parts.scheme.casefold()
    netloc = parts.netloc.casefold()
    if scheme == "http" and netloc.endswith(":80"):
        netloc = netloc[:-3]
    if scheme == "https" and netloc.endswith(":443"):
        netloc = netloc[:-4]

    path = re.sub(r"/+", "/", parts.path or "/")
    if path != "/" and path.endswith("/"):
        path = path[:-1]

    query_pairs: list[tuple[str, str]] = []
    for key, value in parse_qsl(parts.query, keep_blank_values=True):
        lowered = key.casefold()
        if lowered in _TRACKING_KEYS:
            continue
        if any(lowered.startswith(prefix) for prefix in _TRACKING_PREFIXES):
            continue
        query_pairs.append((key, value))
    query_pairs.sort(key=lambda item: (item[0].casefold(), item[1]))

    return urlunsplit(
        (scheme, netloc, path, urlencode(query_pairs, doseq=True), "")
    )


def _title_tokens(title: str) -> frozenset[str]:
    cleaned = re.sub(r"[^a-z0-9]+", " ", title.casefold())
    return frozenset(token for token in cleaned.split() if token)


def _jaccard(left: frozenset[str], right: frozenset[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


def _size_signature(product: Product) -> frozenset[str]:
    return frozenset(
        size
        for size in (normalize_size(value) for value in product.available_sizes)
        if size
    )


def _is_fuzzy_duplicate(left: Product, right: Product) -> bool:
    if left.id == right.id:
        return True
    if (
        left.source.casefold() == right.source.casefold()
        and left.source_product_id == right.source_product_id
    ):
        return True

    left_brand = brand_key(left.brand)
    right_brand = brand_key(right.brand)
    if not left_brand or not right_brand or left_brand != right_brand:
        return False

    left_category = normalize_category(left.category)
    right_category = normalize_category(right.category)
    if not left_category or left_category != right_category:
        return False

    similarity = _jaccard(_title_tokens(left.title), _title_tokens(right.title))
    if similarity < _TITLE_SIMILARITY_THRESHOLD:
        return False

    left_sizes = _size_signature(left)
    right_sizes = _size_signature(right)
    # Different size sets may represent variants; one missing set is ambiguous.
    if bool(left_sizes) != bool(right_sizes):
        return False
    if left_sizes and left_sizes != right_sizes:
        return False

    return True


def _completeness_count(product: Product) -> int:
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


def _preference_key(product: Product) -> tuple[int, float, float, int, float]:
    return (
        _completeness_count(product),
        product.discount_percentage,
        product.rating or 0.0,
        product.review_count or 0,
        -float(product.current_price),
    )


def _prefer(left: Product, right: Product) -> Product:
    """Keep the richer / better-value representative of a duplicate pair."""
    return right if _preference_key(right) > _preference_key(left) else left


def deduplicate_products(products: Iterable[Product]) -> list[Product]:
    """Return unique products using exact identity, URL, then fuzzy matching."""
    unique: list[Product] = []
    exact_index: dict[tuple[str, str], int] = {}
    url_index: dict[str, int] = {}

    for product in products:
        exact_key = (product.source.casefold(), product.source_product_id)
        url_key = canonicalize_url(product.product_url)

        existing = exact_index.get(exact_key)
        if existing is None and url_key:
            existing = url_index.get(url_key)

        if existing is not None:
            unique[existing] = _prefer(unique[existing], product)
            exact_index[exact_key] = existing
            if url_key:
                url_index[url_key] = existing
            continue

        fuzzy_index = next(
            (
                index
                for index, candidate in enumerate(unique)
                if _is_fuzzy_duplicate(candidate, product)
            ),
            None,
        )
        if fuzzy_index is not None:
            unique[fuzzy_index] = _prefer(unique[fuzzy_index], product)
            exact_index[exact_key] = fuzzy_index
            if url_key:
                url_index[url_key] = fuzzy_index
            continue

        index = len(unique)
        unique.append(product)
        exact_index[exact_key] = index
        if url_key:
            url_index[url_key] = index

    return unique
