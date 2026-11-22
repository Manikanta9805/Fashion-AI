"""Central discovery orchestration and read-side query services."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from decimal import Decimal

from sqlalchemy.orm import Session

from app.affiliate.link_generator import (
    AffiliateLinkGenerator,
    build_affiliate_link_generator,
)
from app.config import get_settings
from app.database.repositories import (
    DealRepository,
    DiscoveryRunRepository,
    ProductRepository,
)
from app.database.tables import DealRecord
from app.exceptions import (
    DealNotFoundError,
    DiscoveryRunNotFoundError,
    SourceFetchError,
    SourceNotAvailableError,
)
from app.models.deal import (
    AffiliateLinkResponse,
    Deal,
    DealListResponse,
    DealRead,
    ScoreBreakdown,
)
from app.models.discovery_run import (
    DiscoveryRequest,
    DiscoveryResponse,
    DiscoveryRunDetail,
    DiscoveryRunListResponse,
    DiscoveryRunStatus,
    DiscoveryRunSummary,
    NormalizationDiagnostic,
    SortOption,
)
from app.models.product import (
    Product,
    ProductListResponse,
    ProductRead,
    ProductSnapshot,
)
from app.pipeline.deduplicate import deduplicate_products
from app.pipeline.filters import filter_products
from app.pipeline.normalize import (
    MAX_NORMALIZATION_DIAGNOSTICS,
    MAX_NORMALIZATION_REASON_LENGTH,
    NormalizationIssue,
    normalize_category,
    normalize_products,
)
from app.pipeline.ranking import rank_deals
from app.pipeline.representative import select_by_identity
from app.pipeline.scoring import DEFAULT_WEIGHTS, ScoringWeights, score_products
from app.sources import get_source
from app.sources.base import ProductSource

logger = logging.getLogger(__name__)


class DiscoveryService:
    """Runs the end-to-end pipeline and exposes read-side queries.

    Route handlers stay thin: validation lives in Pydantic, persistence in
    repositories, and orchestration here.
    """

    def __init__(
        self,
        session: Session,
        *,
        source_registry: Mapping[str, ProductSource] | None = None,
        weights: ScoringWeights = DEFAULT_WEIGHTS,
        affiliate_generator: AffiliateLinkGenerator | None = None,
    ) -> None:
        self.session = session
        self.source_registry = (
            {name.casefold(): source for name, source in source_registry.items()}
            if source_registry is not None
            else None
        )
        self.weights = weights
        self.product_repo = ProductRepository(session)
        self.run_repo = DiscoveryRunRepository(session)
        self.deal_repo = DealRepository(session)
        self.affiliate_generator = affiliate_generator or build_affiliate_link_generator(
            get_settings().affiliate_provider
        )

    # ------------------------------------------------------------------
    # Discovery pipeline
    # ------------------------------------------------------------------
    def run_discovery(self, request: DiscoveryRequest) -> DiscoveryResponse:
        sources = self._resolve_sources(request)

        run = self.run_repo.create(request)
        self.session.commit()
        run_id = run.id

        try:
            raw_products = self._collect(sources, request)
            products, issues = normalize_products(raw_products)
            filtered = filter_products(products, request)
            unique = deduplicate_products(filtered)
            scored = score_products(unique, request, self.weights)
            ranked = rank_deals(scored, request.sort_by)

            # Persist the normalized catalog (including filtered-out products)
            # and the scored deals for this run. Pin the exact product version
            # selected by the pipeline for each deal so repository-side duplicate
            # selection can never replace it with a different copy.
            deal_products = {deal.product.id: deal.product for deal in ranked}
            self.product_repo.upsert_many(
                select_by_identity(products, overrides=deal_products)
            )
            deal_records = self.deal_repo.replace_for_run(run_id, ranked)
            diagnostics = _bounded_diagnostics(issues)

            run = self.run_repo.get(run_id)
            if run is None:  # pragma: no cover - defensive
                raise RuntimeError(f"Discovery run {run_id} disappeared during execution")
            self.run_repo.complete(
                run,
                collected=len(raw_products),
                normalized=len(products),
                after_filtering=len(filtered),
                unique=len(unique),
                scored=len(scored),
                deals=len(ranked),
                normalization_issue_count=len(issues),
                normalization_diagnostics=[
                    diagnostic.model_dump(mode="json") for diagnostic in diagnostics
                ],
            )
            self.session.commit()
        except Exception as exc:
            self._mark_failed(run_id, str(exc))
            raise

        return DiscoveryResponse(
            run_id=run_id,
            status=DiscoveryRunStatus.completed,
            sources=list(request.sources),
            category=request.category,
            sort_by=request.sort_by,
            total_products_collected=len(raw_products),
            total_products_after_filtering=len(filtered),
            total_unique_products=len(unique),
            total_deals=len(ranked),
            total_products_fetched=len(raw_products),
            total_products_normalized=len(products),
            total_products_filtered=len(filtered),
            total_products_deduplicated=len(unique),
            total_products_scored=len(scored),
            normalization_issues=len(issues),
            normalization_issue_count=len(issues),
            normalization_diagnostics=diagnostics,
            deals=[
                _deal_read_from_record(record)
                for record in deal_records[: request.limit]
            ],
        )

    def _resolve_sources(self, request: DiscoveryRequest) -> list[ProductSource]:
        resolved: list[ProductSource] = []
        for name in request.sources:
            if self.source_registry is not None:
                source = self.source_registry.get(name)
                if source is None:
                    raise SourceNotAvailableError(
                        f"Unknown product source '{name}' for this service instance."
                    )
            else:
                source = get_source(name)

            if not source.is_integrated:
                raise SourceNotAvailableError(
                    f"The {source.display_name} source is not integrated yet. "
                    "Configure an official API/feed adapter, or use the 'mock' "
                    "source for local development."
                )
            resolved.append(source)
        return resolved

    def _collect(
        self,
        sources: list[ProductSource],
        request: DiscoveryRequest,
    ) -> list:
        raw_products: list = []
        for source in sources:
            try:
                raw_products.extend(source.fetch_products(request))
            except SourceNotAvailableError:
                raise
            except Exception as exc:
                raise SourceFetchError(
                    f"Failed to fetch products from {source.display_name}: {exc}"
                ) from exc
        return raw_products

    def _mark_failed(self, run_id: str, message: str) -> None:
        self.session.rollback()
        try:
            run = self.run_repo.get(run_id)
            if run is not None:
                self.run_repo.fail(run, message)
                self.session.commit()
        except Exception:  # pragma: no cover - best-effort failure recording
            self.session.rollback()
            logger.exception("Could not mark discovery run %s as failed", run_id)

    # ------------------------------------------------------------------
    # Read-side queries
    # ------------------------------------------------------------------
    def list_runs(
        self, *, page: int, page_size: int
    ) -> DiscoveryRunListResponse:
        records, total, pages = self.run_repo.list(page=page, page_size=page_size)
        return DiscoveryRunListResponse(
            items=[DiscoveryRunSummary.from_record(record) for record in records],
            total=total,
            page=page,
            page_size=page_size,
            pages=pages,
        )

    def get_run(self, run_id: str) -> DiscoveryRunDetail:
        record = self.run_repo.get(run_id)
        if record is None:
            raise DiscoveryRunNotFoundError(f"Discovery run '{run_id}' was not found.")

        request = DiscoveryRequest.model_validate(record.request_json)
        summary = DiscoveryRunSummary.from_record(record)
        deal_records = self.deal_repo.list_for_run(run_id)
        return DiscoveryRunDetail(
            **summary.model_dump(),
            request=request,
            deals=[_deal_read_from_record(record) for record in deal_records],
            normalization_diagnostics=_stored_diagnostics(record),
        )

    def list_products(
        self,
        *,
        page: int,
        page_size: int,
        source: str | None = None,
        category: str | None = None,
        brand: str | None = None,
        min_price: Decimal | None = None,
        max_price: Decimal | None = None,
        min_discount: float | None = None,
    ) -> ProductListResponse:
        canonical_category = normalize_category(category) if category else None
        products, total, pages = self.product_repo.list(
            page=page,
            page_size=page_size,
            source=source,
            category=canonical_category,
            brand=brand,
            min_price=min_price,
            max_price=max_price,
            min_discount=min_discount,
        )
        return ProductListResponse(
            items=[ProductRead.from_product(product) for product in products],
            total=total,
            page=page,
            page_size=page_size,
            pages=pages,
        )

    def list_deals(
        self,
        *,
        page: int,
        page_size: int,
        run_id: str | None = None,
        min_score: float | None = None,
        category: str | None = None,
        sort_by: SortOption = SortOption.score,
    ) -> DealListResponse:
        if run_id is not None:
            if self.run_repo.get(run_id) is None:
                raise DiscoveryRunNotFoundError(
                    f"Discovery run '{run_id}' was not found."
                )
            effective_run_id = run_id
        else:
            effective_run_id = self.deal_repo.latest_completed_run_id()
            if effective_run_id is None:
                return DealListResponse(
                    items=[],
                    total=0,
                    page=page,
                    page_size=page_size,
                    pages=0,
                    run_id=None,
                )

        canonical_category = normalize_category(category) if category else None
        records, total, pages = self.deal_repo.list(
            page=page,
            page_size=page_size,
            run_id=effective_run_id,
            min_score=min_score,
            category=canonical_category,
            sort_by=sort_by.value,
        )
        return DealListResponse(
            items=[_deal_read_from_record(record) for record in records],
            total=total,
            page=page,
            page_size=page_size,
            pages=pages,
            run_id=effective_run_id,
        )

    def get_affiliate_link(self, deal_id: int) -> AffiliateLinkResponse:
        record = self.deal_repo.get(deal_id)
        if record is None:
            raise DealNotFoundError(f"Deal '{deal_id}' was not found.")

        if record.product_snapshot:
            snapshot = ProductSnapshot.model_validate(record.product_snapshot)
            product_url = snapshot.product_url
            product_id = snapshot.id
            source = snapshot.source
        else:
            product = Product.model_validate(record.product)
            product_url = product.product_url
            product_id = product.id
            source = product.source

        link = self.affiliate_generator.generate(
            product_url,
            product_id=product_id,
            source=source,
        )
        return AffiliateLinkResponse(
            **link.model_dump(),
            deal_id=record.id,
            product_id=product_id,
        )


def _bounded_diagnostics(
    issues: list[NormalizationIssue],
) -> list[NormalizationDiagnostic]:
    """Return at most a small, safe window of normalization failures."""
    return [
        NormalizationDiagnostic(
            source=issue.source[:100],
            source_product_id=(
                issue.source_product_id[:200]
                if issue.source_product_id is not None
                else None
            ),
            reason=issue.reason[:MAX_NORMALIZATION_REASON_LENGTH],
        )
        for issue in issues[:MAX_NORMALIZATION_DIAGNOSTICS]
    ]


def _stored_diagnostics(record: object) -> list[NormalizationDiagnostic]:
    raw_diagnostics = getattr(record, "normalization_diagnostics", None) or []
    if not isinstance(raw_diagnostics, list):
        return []
    diagnostics: list[NormalizationDiagnostic] = []
    for raw in raw_diagnostics[:MAX_NORMALIZATION_DIAGNOSTICS]:
        try:
            diagnostics.append(NormalizationDiagnostic.model_validate(raw))
        except Exception:  # pragma: no cover - defensive against old/corrupt JSON
            continue
    return diagnostics


def _deal_read_from_record(record: DealRecord) -> DealRead:
    breakdown = ScoreBreakdown.model_validate(record.score_breakdown)
    if record.product_snapshot:
        snapshot = ProductSnapshot.model_validate(record.product_snapshot)
        return DealRead.from_snapshot(
            snapshot,
            deal_score=record.deal_score,
            score_breakdown=breakdown,
            deal_id=record.id,
            rank=record.rank,
        )

    # Backward compatibility for deals created before snapshots existed. New
    # runs always write a snapshot; existing rows should be migrated/re-run.
    product = Product.model_validate(record.product)
    deal = Deal(
        product=product,
        deal_score=record.deal_score,
        score_breakdown=breakdown,
    )
    return DealRead.from_deal(deal, deal_id=record.id, rank=record.rank)
