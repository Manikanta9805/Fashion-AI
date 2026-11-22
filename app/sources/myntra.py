"""Myntra adapter placeholder.

No live scraping or unofficial API is implemented. This adapter will work once
an official API, affiliate product feed, or permitted data provider is
configured and mapped into ``SourceProduct`` payloads.
"""

from __future__ import annotations

from typing import ClassVar

from app.sources.base import UnintegratedMarketplaceSource


class MyntraProductSource(UnintegratedMarketplaceSource):
    name: ClassVar[str] = "myntra"
    display_name: ClassVar[str] = "Myntra"
    integration_note: ClassVar[str] = (
        "Configure an official Myntra API or permitted affiliate product feed "
        "before enabling this source."
    )
