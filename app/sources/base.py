"""Common product source interface.

A future official marketplace API, affiliate product feed, or permitted data
provider only needs to implement ``fetch_products`` and return SourceProduct
payloads. The rest of the pipeline remains unchanged.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar

from app.exceptions import SourceNotAvailableError
from app.models.discovery_run import DiscoveryRequest
from app.models.product import SourceProduct


class ProductSource(ABC):
    """Abstract adapter for a permitted product data source."""

    name: ClassVar[str]
    display_name: ClassVar[str] = "Product source"
    is_integrated: ClassVar[bool] = False

    @abstractmethod
    def fetch_products(self, request: DiscoveryRequest) -> list[SourceProduct]:
        """Retrieve candidate products for the supplied discovery request."""

    def describe(self) -> dict[str, object]:
        return {
            "name": self.name,
            "display_name": self.display_name,
            "is_integrated": self.is_integrated,
        }


class UnintegratedMarketplaceSource(ProductSource):
    """Base adapter for marketplaces that are intentionally not wired yet."""

    is_integrated: ClassVar[bool] = False
    integration_note: ClassVar[str] = (
        "No official API, affiliate feed, or permitted data provider is configured."
    )

    def fetch_products(self, request: DiscoveryRequest) -> list[SourceProduct]:
        raise SourceNotAvailableError(
            f"The {self.display_name} source is not integrated yet. "
            f"{self.integration_note} Use the 'mock' source for local development."
        )
