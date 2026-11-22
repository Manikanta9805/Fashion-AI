"""Deal listing and affiliate-link endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.models.deal import AffiliateLinkResponse, DealListResponse
from app.models.discovery_run import SortOption
from app.services.discovery_service import DiscoveryService

router = APIRouter(prefix="/api/deals", tags=["deals"])


@router.get("", response_model=DealListResponse)
def list_deals(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    run_id: str | None = Query(default=None),
    min_score: float | None = Query(default=None, ge=0, le=100),
    category: str | None = Query(default=None),
    sort_by: SortOption = Query(default=SortOption.score),
    db: Session = Depends(get_db),
) -> DealListResponse:
    """List deals from a run, defaulting to the latest completed run."""
    return DiscoveryService(db).list_deals(
        page=page,
        page_size=page_size,
        run_id=run_id,
        min_score=min_score,
        category=category,
        sort_by=sort_by,
    )


@router.post("/{deal_id}/affiliate-link", response_model=AffiliateLinkResponse)
def create_affiliate_link(
    deal_id: int,
    db: Session = Depends(get_db),
) -> AffiliateLinkResponse:
    """Return the best link available for a persisted deal.

    With no affiliate provider configured this is the original URL, explicitly
    marked ``is_affiliate=false``.
    """
    return DiscoveryService(db).get_affiliate_link(deal_id)
