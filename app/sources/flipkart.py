"""Flipkart adapter placeholder.

No live scraping or unofficial API is implemented. This adapter will work once
an official API, affiliate product feed, or permitted data provider is
configured and mapped into ``SourceProduct`` payloads.
"""

from __future__ import annotations

from typing import ClassVar

from app.sources.base import UnintegratedMarketplaceSource


class FlipkartProductSource(UnintegratedMarketplaceSource):
    name: ClassVar[str] = "flipkart"
    display_name: ClassVar[str] = "Flipkart"
    integration_note: ClassVar[str] = (
        "Configure an official Flipkart Affiliate API or permitted product feed "
        "before enabling this source."
    )
