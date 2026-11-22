"""AJIO adapter placeholder.

No live scraping or unofficial API is implemented. This adapter will work once
an official API, affiliate product feed, or permitted data provider is
configured and mapped into ``SourceProduct`` payloads.
"""

from __future__ import annotations

from typing import ClassVar

from app.sources.base import UnintegratedMarketplaceSource


class AjioProductSource(UnintegratedMarketplaceSource):
    name: ClassVar[str] = "ajio"
    display_name: ClassVar[str] = "AJIO"
    integration_note: ClassVar[str] = (
        "Configure an official AJIO API or permitted affiliate product feed "
        "before enabling this source."
    )
