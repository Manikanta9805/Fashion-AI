"""Affiliate link abstraction.

Only a passthrough implementation exists in this MVP. It returns the original
product URL and explicitly marks it as non-affiliate. No tracking parameters are
invented and no link is described as monetized.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar

from app.exceptions import AffiliateConfigurationError
from app.models.deal import AffiliateLink

_PASSTHROUGH_DISCLAIMER = (
    "No affiliate provider is configured. This is the original product URL "
    "and is not an affiliate/monetized link."
)


class AffiliateLinkGenerator(ABC):
    """Interface for future affiliate-network integrations."""

    provider_name: ClassVar[str]

    @abstractmethod
    def generate(
        self,
        product_url: str,
        *,
        product_id: str | None = None,
        source: str | None = None,
    ) -> AffiliateLink:
        """Generate a link for a product URL."""


class PassthroughAffiliateLinkGenerator(AffiliateLinkGenerator):
    provider_name: ClassVar[str] = "none"

    def generate(
        self,
        product_url: str,
        *,
        product_id: str | None = None,
        source: str | None = None,
    ) -> AffiliateLink:
        return AffiliateLink(
            url=product_url,
            is_affiliate=False,
            provider=None,
            disclaimer=_PASSTHROUGH_DISCLAIMER,
        )


def build_affiliate_link_generator(
    provider: str | None = None,
) -> AffiliateLinkGenerator:
    """Build the configured affiliate generator.

    Add new providers here once their credentials and official integration are
    available. Until then, unsupported providers fail loudly rather than
    pretending a link is monetized.
    """
    normalized = (provider or "none").strip().casefold()
    if normalized in {"", "none", "passthrough"}:
        return PassthroughAffiliateLinkGenerator()

    raise AffiliateConfigurationError(
        f"Affiliate provider '{provider}' is not implemented. "
        "Set AFFILIATE_PROVIDER=none or add an official provider integration."
    )
