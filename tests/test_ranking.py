"""Ranking tests."""

from __future__ import annotations

from decimal import Decimal

from app.models.discovery_run import SortOption
from app.pipeline.ranking import rank_deals
from app.pipeline.scoring import score_product
from tests.helpers import make_product, make_request


def _deals():
    request = make_request(min_discount=0, max_price=Decimal("2000"))
    products = [
        make_product(
            "p1",
            current_price=Decimal("500"),
            original_price=Decimal("1667"),
            rating=4.5,
            review_count=1000,
        ),
        make_product(
            "p2",
            current_price=Decimal("800"),
            original_price=Decimal("2000"),
            rating=4.8,
            review_count=5000,
        ),
        make_product(
            "p3",
            current_price=Decimal("300"),
            original_price=Decimal("1500"),
            rating=None,
            review_count=None,
        ),
    ]
    return [score_product(product, request) for product in products]


def test_sort_by_discount() -> None:
    ranked = rank_deals(_deals(), SortOption.discount)
    assert [deal.product.id for deal in ranked] == ["p3", "p1", "p2"]


def test_sort_by_rating_places_missing_last() -> None:
    ranked = rank_deals(_deals(), SortOption.rating)
    assert [deal.product.id for deal in ranked] == ["p2", "p1", "p3"]


def test_sort_by_popularity() -> None:
    ranked = rank_deals(_deals(), SortOption.popularity)
    assert [deal.product.id for deal in ranked] == ["p2", "p1", "p3"]


def test_sort_by_score_is_descending() -> None:
    ranked = rank_deals(_deals(), SortOption.score)
    scores = [deal.deal_score for deal in ranked]
    assert scores == sorted(scores, reverse=True)


def test_duplicate_product_ids_are_removed() -> None:
    deals = _deals()
    ranked = rank_deals([deals[0], deals[0]], SortOption.score)
    assert len(ranked) == 1


def test_duplicate_urls_are_removed() -> None:
    request = make_request(min_discount=0)
    left = score_product(
        make_product("a", product_url="https://example.com/same?utm_source=x"),
        request,
    )
    right = score_product(
        make_product("b", product_url="https://example.com/same?utm_campaign=y"),
        request,
    )
    ranked = rank_deals([left, right], SortOption.score)
    assert len(ranked) == 1
