"""Application configuration loaded from environment variables.

The project intentionally avoids a mandatory settings dependency. A local
``.env`` file is loaded when present, but real environment variables always win.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DEFAULT_DATABASE_URL = "sqlite:///./fashion_deals.db"


def _load_dotenv_file(path: Path) -> None:
    """Load a minimal KEY=VALUE .env file without overriding real env vars."""
    if not path.is_file():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().casefold() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    app_name: str
    app_version: str
    environment: str
    database_url: str
    database_echo: bool
    affiliate_provider: str
    cors_origins: tuple[str, ...]

    @classmethod
    def from_env(cls) -> "Settings":
        origins = tuple(
            origin.strip()
            for origin in os.getenv("CORS_ORIGINS", "*").split(",")
            if origin.strip()
        )
        return cls(
            app_name=os.getenv("APP_NAME", "Fashion Deal Automation API"),
            app_version=os.getenv("APP_VERSION", "0.1.0"),
            environment=os.getenv("APP_ENV", "development"),
            database_url=os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL),
            database_echo=_as_bool(os.getenv("DATABASE_ECHO")),
            affiliate_provider=os.getenv("AFFILIATE_PROVIDER", "none"),
            cors_origins=origins or ("*",),
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    _load_dotenv_file(Path(".env"))
    return Settings.from_env()
