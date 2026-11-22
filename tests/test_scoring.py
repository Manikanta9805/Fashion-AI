"""Deal scoring tests."""

from __future__ import annotations

from decimal import Decimal

from app.pipeline.scoring import ScoringWeights, score_product
from tests.helpers import make_product, make_request


def _request(**overrides):
    return make_request(min_discount=0, max_price=Decimal("2000"), **overrides)


def test_score_is_deterministic_and_bounded() -> None:
    product = make_product("p1", current_price=Decimal("1000"), original_price=Decimal("2500"))
    first = score_product(product, _request())
    second = score_product(product, _request())
    assert first.deal_score == second.deal_score
    assert 0 <= first.deal_score <= 100


def test_component_scores_are_explainable() -> None:
    product = make_product(
        "p1",
        current_price=Decimal("1000"),
        original_price=Decimal("2500"),
        rating=4.5,
        review_count=5000,
        available_sizes=["M"],
        image_url="https://example.com/i.jpg",
    )
    deal = score_product(product, _request())
    assert deal.score_breakdown.discount == 75.0  # 60% / 80% * 100
    assert deal.score_breakdown.rating == 90.0
    assert deal.score_breakdown.price_fit == 50.0  # 1000 of 2000 budget
    assert deal.score_breakdown.completeness == 100.0


def test_missing_rating_and_reviews_do_not_get_perfect_scores() -> None:
    complete = make_product(
        "complete",
        current_price=Decimal("1000"),
        original_price=Decimal("2500"),
        rating=4.5,
        review_count=5000,
    )
    missing = make_product(
        "missing",
        current_price=Decimal("1000"),
        original_price=Decimal("2500"),
        rating=None,
        review_count=None,
    )
    complete_deal = score_product(complete, _request())
    missing_deal = score_product(missing, _request())
    assert missing_deal.score_breakdown.rating == 0.0
    assert missing_deal.score_breakdown.reviews == 0.0
    assert missing_deal.deal_score < complete_deal.deal_score


def test_higher_discount_scores_higher() -> None:
    lower = make_product("lower", current_price=Decimal("1000"), original_price=Decimal("2500"))
    higher = make_product("higher", current_price=Decimal("500"), original_price=Decimal("2500"))
    assert score_product(higher, _request()).deal_score > score_product(lower, _request()).deal_score


def test_weights_are_configurable() -> None:
    product = make_product("p1", current_price=Decimal("1000"), original_price=Decimal("2500"))
    discount_only = ScoringWeights(
        discount=1.0,
        rating=0.0,
        reviews=0.0,
        price_fit=0.0,
        completeness=0.0,
    )
    deal = score_product(product, _request(), discount_only)
    assert deal.deal_score == deal.score_breakdown.discount


def test_price_fit_is_neutral_without_budget() -> None:
    product = make_product("p1", current_price=Decimal("1000"), original_price=Decimal("2500"))
    deal = score_product(product, make_request(min_discount=0, max_price=None))
    assert deal.score_breakdown.price_fit == 50.0


def test_completeness_rewards_present_optional_fields() -> None:
    complete = make_product("complete")
    sparse = make_product(
        "sparse",
        brand=None,
        rating=None,
        review_count=None,
        available_sizes=None,
        image_url=None,
        original_price=None,
    )
    complete_deal = score_product(complete, _request())
    sparse_deal = score_product(sparse, _request())
    assert complete_deal.score_breakdown.completeness > sparse_deal.score_breakdown.completeness
