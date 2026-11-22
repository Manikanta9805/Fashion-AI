"""Application-level exceptions mapped to HTTP responses in ``app.main``."""

from __future__ import annotations


class AppError(Exception):
    """Base class for expected application errors."""

    status_code: int = 500
    code: str = "internal_error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class SourceNotAvailableError(AppError):
    status_code = 422
    code = "source_not_available"


class SourceFetchError(AppError):
    status_code = 502
    code = "source_fetch_failed"


class DiscoveryRunNotFoundError(AppError):
    status_code = 404
    code = "discovery_run_not_found"


class DealNotFoundError(AppError):
    status_code = 404
    code = "deal_not_found"


class AffiliateConfigurationError(AppError):
    status_code = 503
    code = "affiliate_not_configured"
