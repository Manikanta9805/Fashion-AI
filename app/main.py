"""FastAPI application factory and entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api import deals, discovery, products
from app.config import get_settings
from app.database.connection import get_db, init_db
from app.exceptions import AppError


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Local SQLite needs no manual migration for this MVP. PostgreSQL users can
    # point DATABASE_URL at their server; create_all remains safe for new tables.
    init_db()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Backend MVP for discovering, filtering, deduplicating, scoring and "
            "ranking fashion deals from permitted product sources."
        ),
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.exception_handler(AppError)
    async def handle_app_error(_request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message, "code": exc.code},
        )

    @application.get("/health", tags=["health"])
    def health(db: Session = Depends(get_db)) -> dict[str, str]:
        try:
            db.execute(text("SELECT 1"))
        except Exception as exc:  # pragma: no cover - depends on external DB
            raise HTTPException(
                status_code=503,
                detail=f"Database unavailable: {exc}",
            ) from exc
        return {
            "status": "ok",
            "app": settings.app_name,
            "version": settings.app_version,
            "environment": settings.environment,
        }

    application.include_router(discovery.router)
    application.include_router(products.router)
    application.include_router(deals.router)
    return application


app = create_app()
