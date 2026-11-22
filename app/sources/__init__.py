"""Product source registry."""

from __future__ import annotations

from app.exceptions import SourceNotAvailableError
from app.sources.ajio import AjioProductSource
from app.sources.base import ProductSource
from app.sources.flipkart import FlipkartProductSource
from app.sources.mock import MockProductSource
from app.sources.myntra import MyntraProductSource

SOURCE_REGISTRY: dict[str, type[ProductSource]] = {
    MockProductSource.name: MockProductSource,
    MyntraProductSource.name: MyntraProductSource,
    AjioProductSource.name: AjioProductSource,
    FlipkartProductSource.name: FlipkartProductSource,
}


def available_source_names() -> list[str]:
    return sorted(SOURCE_REGISTRY)


def get_source(name: str) -> ProductSource:
    """Instantiate a registered source by name."""
    key = (name or "").strip().casefold()
    source_class = SOURCE_REGISTRY.get(key)
    if source_class is None:
        raise SourceNotAvailableError(
            f"Unknown product source '{name}'. "
            f"Available sources: {', '.join(available_source_names())}."
        )
    return source_class()
