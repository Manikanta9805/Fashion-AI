"""Product listing endpoints."""

from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.models.product import ProductListResponse
from app.services.discovery_service import DiscoveryService

router = APIRouter(prefix="/api/products", tags=["products"])


@router.get("", response_model=ProductListResponse)
def list_products(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    source: str | None = Query(default=None),
    category: str | None = Query(default=None),
    brand: str | None = Query(default=None),
    min_price: Decimal | None = Query(default=None, ge=0),
    max_price: Decimal | None = Query(default=None, ge=0),
    min_discount: float | None = Query(default=None, ge=0, le=100),
    db: Session = Depends(get_db),
) -> ProductListResponse:
    if (
        min_price is not None
        and max_price is not None
        and min_price > max_price
    ):
        raise HTTPException(
            status_code=422,
            detail="min_price must be less than or equal to max_price",
        )

    return DiscoveryService(db).list_products(
        page=page,
        page_size=page_size,
        source=source,
        category=category,
        brand=brand,
        min_price=min_price,
        max_price=max_price,
        min_discount=min_discount,
    )
