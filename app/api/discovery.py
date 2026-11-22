"""Discovery run endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.models.discovery_run import (
    DiscoveryRequest,
    DiscoveryResponse,
    DiscoveryRunDetail,
    DiscoveryRunListResponse,
)
from app.services.discovery_service import DiscoveryService

router = APIRouter(prefix="/api/discovery", tags=["discovery"])


@router.post("/runs", response_model=DiscoveryResponse, status_code=201)
def create_discovery_run(
    request: DiscoveryRequest,
    db: Session = Depends(get_db),
) -> DiscoveryResponse:
    """Run the full discovery pipeline synchronously and persist the results."""
    return DiscoveryService(db).run_discovery(request)


@router.get("/runs", response_model=DiscoveryRunListResponse)
def list_discovery_runs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> DiscoveryRunListResponse:
    return DiscoveryService(db).list_runs(page=page, page_size=page_size)


@router.get("/runs/{run_id}", response_model=DiscoveryRunDetail)
def get_discovery_run(
    run_id: str,
    db: Session = Depends(get_db),
) -> DiscoveryRunDetail:
    return DiscoveryService(db).get_run(run_id)
