# Fashion Deal Automation — Backend MVP

Backend-first service for discovering fashion products from permitted data
sources, normalizing them, filtering deals, removing duplicates, scoring deal
quality, and returning a ranked list. It also persists products, discovery runs,
and scored deals, and exposes an affiliate-link abstraction.

The initial implementation is deliberately focused: the complete pipeline runs
against a deterministic **mock source**. Myntra, AJIO, and Flipkart adapters are
present as explicit placeholders and do not scrape or pretend to return live
data.

## What is implemented

- Product source abstraction (`app/sources/base.py`)
- Deterministic mock catalog (`app/sources/mock.py`)
- Placeholder marketplace adapters (`myntra.py`, `ajio.py`, `flipkart.py`)
- Product normalization, explicit INR currency validation, price parsing and discount calculation
- Configurable discovery filters
- Duplicate detection by source ID, canonical URL, and conservative similarity
- Consistent duplicate-representative selection across the pipeline and persistence
- Transparent rule-based deal scoring (0–100)
- Ranking by score, discount, rating, or popularity
- Historical product snapshots stored with each deal
- Bounded normalization diagnostics with source identity and rejection reasons
- SQLAlchemy 2.x persistence with SQLite by default
- PostgreSQL configuration through `DATABASE_URL`
- Discovery run management and query endpoints
- Passthrough affiliate-link abstraction with an explicit “not monetized” flag
- 80 unit/integration tests, including API tests

## Out of scope (not implemented)

- Frontend/dashboard
- Real marketplace scraping or unofficial APIs
- AI caption generation, LLM agents, LangChain/LangGraph
- Instagram, WhatsApp, or YouTube publishing
- Background workers, Redis, Celery
- Authentication, rate limiting, Alembic migrations

## Architecture

```text
POST /api/discovery/runs
        |
        v
DiscoveryService.run_discovery()
        |
        +--> resolve sources (mock / placeholders)
        +--> source.fetch_products(request) -> SourceProduct[]
        +--> normalize_products() -> Product[] + bounded diagnostics
        +--> filter_products() -> eligible Product[]
        +--> deduplicate_products() -> unique Product[]
        +--> score_products() -> Deal[]
        +--> rank_deals() -> ranked Deal[]
        +--> persist latest products, run counters, deal scores + product snapshots
        +--> DiscoveryResponse
```

Route handlers only validate HTTP input and call the service. Business logic
lives in `app/services/discovery_service.py` and `app/pipeline/`.

## Folder structure

```text
app/
  main.py                  FastAPI app factory, lifespan, /health, error handlers
  config.py                Environment-based settings and optional .env loader
  exceptions.py            Domain errors mapped to HTTP status codes

  api/
    discovery.py           POST/GET discovery runs
    products.py            GET products with pagination/filtering
    deals.py               GET deals, POST affiliate link

  sources/
    base.py                ProductSource interface + unintegrated base
    mock.py                Deterministic sample catalog
    myntra.py              Placeholder, not integrated
    ajio.py                Placeholder, not integrated
    flipkart.py            Placeholder, not integrated
    __init__.py            Source registry

  pipeline/
    normalize.py           Text/price/rating/size/currency normalization
    filters.py             DiscoveryRequest filtering
    representative.py      Shared duplicate representative selection
    deduplicate.py         Exact, URL and conservative fuzzy dedupe
    scoring.py             Configurable rule-based scoring
    ranking.py             Sorting and final duplicate guard

  affiliate/
    link_generator.py      AffiliateLinkGenerator + passthrough implementation

  models/
    product.py             Product, SourceProduct, API product schemas
    discovery_run.py       DiscoveryRequest, run summaries, responses
    deal.py                Deal, score breakdown, affiliate responses

  database/
    tables.py              SQLAlchemy ORM tables
    connection.py          Engine, sessions, init_db, get_db
    repositories.py        Product/run/deal repositories

  services/
    discovery_service.py   End-to-end orchestration and read queries

tests/
  conftest.py              In-memory SQLite fixtures and API client
  helpers.py               Product/request factories
  test_models.py           Product and DiscoveryRequest validation
  test_normalize.py        Price parsing, normalization, discount math
  test_filters.py          Mandatory/optional filter behavior
  test_deduplicate.py      Exact, URL and fuzzy duplicate rules
  test_scoring.py          Deterministic scoring and weights
  test_ranking.py          Sorting and duplicate removal
  test_discovery_service.py End-to-end service + persistence
  test_api.py              HTTP endpoints and error responses
```

## Requirements

- Python 3.11+
- FastAPI, Pydantic v2, SQLAlchemy 2.x, pytest, httpx, Uvicorn
- No database server is required for local development

## Installation

From the project root:

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## Environment configuration

Copy the example file and edit it if needed:

```powershell
Copy-Item .env.example .env
```

```bash
cp .env.example .env
```

Supported variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `APP_NAME` | `Fashion Deal Automation API` | API title |
| `APP_ENV` | `development` | Environment label |
| `DATABASE_URL` | `sqlite:///./fashion_deals.db` | SQLAlchemy database URL |
| `DATABASE_ECHO` | `false` | Log SQL statements |
| `AFFILIATE_PROVIDER` | `none` | Only passthrough is implemented |
| `CORS_ORIGINS` | `*` | Comma-separated allowed origins |

Real environment variables take precedence over `.env`. Do not commit `.env`
or real credentials.

### Switching to PostgreSQL

Create the database first, install the driver, then set `DATABASE_URL`:

```bash
pip install "psycopg[binary]"
export DATABASE_URL="postgresql+psycopg://fashion_user:change_me@localhost:5432/fashion_deals"
```

On Windows PowerShell:

```powershell
$env:DATABASE_URL = "postgresql+psycopg://fashion_user:change_me@localhost:5432/fashion_deals"
```

The app calls `Base.metadata.create_all()` at startup. This is sufficient for a
new local database, but **`create_all()` does not alter existing tables**. If you
already have a `fashion_deals.db` from an earlier version, either delete it for
local development or apply the migration SQL below.

### Schema migration for an existing database

The current schema adds:

- `products.currency`
- `discovery_runs.total_products_normalized`
- `discovery_runs.total_products_scored`
- `discovery_runs.normalization_issue_count`
- `discovery_runs.normalization_diagnostics`
- `deals.product_snapshot`
- `deals.snapshot_category`
- `deals.snapshot_currency`
- `deals.snapshot_discount_percentage`
- `deals.snapshot_rating`
- `deals.snapshot_review_count`

Example SQL (works for SQLite; PostgreSQL accepts the same `JSON` columns):

```sql
ALTER TABLE products ADD COLUMN currency VARCHAR(3) NOT NULL DEFAULT 'INR';

ALTER TABLE discovery_runs ADD COLUMN total_products_normalized INTEGER NOT NULL DEFAULT 0;
ALTER TABLE discovery_runs ADD COLUMN total_products_scored INTEGER NOT NULL DEFAULT 0;
ALTER TABLE discovery_runs ADD COLUMN normalization_issue_count INTEGER NOT NULL DEFAULT 0;
ALTER TABLE discovery_runs ADD COLUMN normalization_diagnostics JSON;

ALTER TABLE deals ADD COLUMN product_snapshot JSON;
ALTER TABLE deals ADD COLUMN snapshot_category VARCHAR(100);
ALTER TABLE deals ADD COLUMN snapshot_currency VARCHAR(3);
ALTER TABLE deals ADD COLUMN snapshot_discount_percentage FLOAT;
ALTER TABLE deals ADD COLUMN snapshot_rating FLOAT;
ALTER TABLE deals ADD COLUMN snapshot_review_count INTEGER;

CREATE INDEX ix_deals_snapshot_category ON deals (snapshot_category);
```

Existing deals have no snapshot and therefore fall back to their current product
row for backward compatibility. Run discovery again to create snapshot-backed
deals. Existing products receive the `INR` default because a missing historical
currency cannot be inferred safely. Alembic is still out of scope for this MVP.

## Run the backend

```bash
uvicorn app.main:app --reload
```

- API docs: <http://127.0.0.1:8000/docs>
- Health: <http://127.0.0.1:8000/health>

The SQLite database file is created automatically on first startup.

## Run tests

```bash
python -m pytest
```

The suite uses in-memory SQLite and the mock source only. It never accesses real
e-commerce websites.

Current result: **80 passed**.

## API endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Health and database connectivity check |
| `POST` | `/api/discovery/runs` | Run the full discovery pipeline |
| `GET` | `/api/discovery/runs` | List runs with pagination |
| `GET` | `/api/discovery/runs/{run_id}` | Run details and persisted deals |
| `GET` | `/api/products` | List persisted products with pagination/filters |
| `GET` | `/api/deals` | List deals from a run (latest completed run by default) |
| `POST` | `/api/deals/{deal_id}/affiliate-link` | Generate the best available link |

Pagination parameters are `page` (default 1) and `page_size` (default 20, max
100).

## Example discovery request

```bash
curl -X POST http://127.0.0.1:8000/api/discovery/runs \
  -H "Content-Type: application/json" \
  -d '{
    "sources": ["mock"],
    "category": "shirts",
    "min_discount": 60,
    "max_price": 2000,
    "min_rating": 4.0,
    "sort_by": "discount"
  }'
```

Example response (values from the mock catalog; abbreviated):

```json
{
  "run_id": "35ca7967-a05d-407f-8ba7-b03e8174a411",
  "status": "completed",
  "sources": ["mock"],
  "category": "shirts",
  "sort_by": "discount",
  "total_products_collected": 29,
  "total_products_after_filtering": 22,
  "total_unique_products": 19,
  "total_deals": 19,
  "total_products_fetched": 29,
  "total_products_normalized": 29,
  "total_products_filtered": 22,
  "total_products_deduplicated": 19,
  "total_products_scored": 19,
  "normalization_issues": 0,
  "normalization_issue_count": 0,
  "normalization_diagnostics": [],
  "deals": [
    {
      "deal_id": 1,
      "product_id": "13bf0f40-8a93-5419-9a81-ba01fb246889",
      "rank": 1,
      "title": "Men's Casual Check Shirt",
      "brand": "Roadster",
      "category": "shirts",
      "source": "mock",
      "currency": "INR",
      "current_price": 479.0,
      "original_price": 1499.0,
      "discount_percentage": 68.05,
      "rating": 4.3,
      "review_count": 1240,
      "available_sizes": ["S", "M", "L", "XL"],
      "product_url": "https://mock-fashion.example/products/roadster-men-s-casual-check-shirt-mock-shirt-001",
      "image_url": "https://images.mock-fashion.example/roadster-men-s-casual-check-shirt-mock-shirt-001.jpg",
      "observed_at": "2026-11-20T10:24:00Z",
      "deal_score": 84.73,
      "score_breakdown": {
        "discount": 85.06,
        "rating": 86.0,
        "reviews": 77.34,
        "price_fit": 76.05,
        "completeness": 100.0
      }
    }
  ]
}
```

Other examples:

```bash
# List runs
curl "http://127.0.0.1:8000/api/discovery/runs?page=1&page_size=20"

# Get a run with its deals
curl "http://127.0.0.1:8000/api/discovery/runs/<run_id>"

# Products, filtered and paginated
curl "http://127.0.0.1:8000/api/products?category=shirts&min_discount=60&page=1&page_size=10"

# Deals from the latest completed run
curl "http://127.0.0.1:8000/api/deals?sort_by=discount&page_size=10"

# Deals from a specific run
curl "http://127.0.0.1:8000/api/deals?run_id=<run_id>&sort_by=rating"

# Affiliate link (currently passthrough)
curl -X POST "http://127.0.0.1:8000/api/deals/1/affiliate-link"
```

Affiliate response:

```json
{
  "url": "https://mock-fashion.example/products/roadster-men-s-casual-check-shirt-mock-shirt-001",
  "is_affiliate": false,
  "provider": null,
  "disclaimer": "No affiliate provider is configured. This is the original product URL and is not an affiliate/monetized link.",
  "deal_id": 1,
  "product_id": "13bf0f40-8a93-5419-9a81-ba01fb246889"
}
```

## Scoring model

The score is deterministic and rule-based. Default weights:

| Signal | Weight | Component calculation |
| --- | --- | --- |
| Discount | 0.40 | `min(discount_percentage / 80 * 100, 100)` |
| Rating | 0.25 | `rating / 5 * 100`; missing rating = 0 |
| Reviews | 0.15 | `log10(review_count + 1) / log10(10001) * 100`; missing = 0 |
| Price fit | 0.10 | `(1 - current_price / max_price) * 100` when a budget is set; otherwise 50 |
| Data completeness | 0.10 | present optional fields / 7 * 100 |

Final score = weighted sum of the five components, rounded to 2 decimals.
Weights are normalized to sum to 1 and can be changed in
`app/pipeline/scoring.py` via `ScoringWeights`. Missing ratings and reviews are
never treated as perfect scores.

## Duplicate detection

The implementation is intentionally conservative:

1. **Exact identity** — same `(source, source_product_id)`.
2. **Canonical URL** — scheme/host normalized, fragments removed, known tracking
   parameters (`utm_*`, `fbclid`, `aff_id`, etc.) removed, remaining query
   parameters sorted.
3. **Fuzzy fallback** — same normalized brand and category, title-token Jaccard
   similarity of at least 0.9, and identical size signatures (or both absent).

Limitations:

- It does not understand colours, materials, or marketplace variant IDs.
- A product with sizes on one source and no sizes on another will not be merged.
- Different size sets are treated as variants and kept separate.
- Fuzzy matching is O(n²) and intended for the current catalog size.
- Near-duplicates with substantially different titles may remain.

When duplicates are collapsed, one deterministic representative is selected:
data completeness first, then discount, rating, review count, and finally lower
price. The same helper (`app/pipeline/representative.py`) is used by the pipeline
and by `ProductRepository.upsert_many()`. The discovery service additionally
pins the exact representative that was scored, so persistence cannot replace it
with a different copy of the same product ID.

## Currency handling

Products carry an explicit ISO-style currency code. The current MVP supports
**INR only**, and the mock source declares `currency: "INR"` explicitly.
Normalization rejects a missing or unsupported currency before filtering or
scoring. There is no currency conversion and no exchange-rate dependency.

## Historical deal snapshots

Every new deal stores an immutable `ProductSnapshot` containing the fields used
for scoring and display: source identity, title, brand, category, currency,
current/original price, discount, rating, review count, sizes, URLs, and observed
timestamp. Deal list/detail responses and affiliate-link generation read this
snapshot. The `products` table continues to hold the latest known product state.

Pre-snapshot deals fall back to the current product row for backward
compatibility; re-running discovery creates snapshot-backed deals.

## Affiliate links

`app/affiliate/link_generator.py` defines the extension point. The only
implemented generator is `PassthroughAffiliateLinkGenerator`:

- returns the original product URL,
- sets `is_affiliate = false`,
- sets `provider = null`,
- includes an explicit non-monetized disclaimer.

No tracking parameters are invented. To add a real network, implement
`AffiliateLinkGenerator`, add it to `build_affiliate_link_generator()`, and
configure credentials through environment variables — never source code.

## Adding a new product source

1. Create `app/sources/your_source.py`.
2. Subclass `ProductSource` (or `UnintegratedMarketplaceSource` while waiting for
   official access).
3. Set `name`, `display_name`, and `is_integrated`.
4. Implement `fetch_products(request) -> list[SourceProduct]`.
5. Set an explicit supported `currency` on every source product (currently `INR`).
6. Register the class in `SOURCE_REGISTRY` in `app/sources/__init__.py`.
7. Add normalization/filter/API tests using fixture data.

Use only an official API, an affiliate product feed, or a permitted data
provider. Do not add unauthorized scraping or anti-bot bypasses. The core
pipeline does not need to change when a real adapter is added.

## Current limitations

- Discovery runs synchronously inside the HTTP request. A real high-volume
  integration should move collection to a background worker.
- Myntra, AJIO, and Flipkart are placeholders and return HTTP 422
  (`source_not_available`) until official integrations are configured.
- The affiliate integration is passthrough only.
- No authentication or rate limiting.
- No Alembic migration framework; existing databases require the documented SQL
  migration or a fresh database.
- Only INR is supported. There is no currency conversion.
- Pre-snapshot deals fall back to the current product row; re-run discovery to
  create snapshot-backed deals.
- SQLite is the default; PostgreSQL is supported through `DATABASE_URL` but not
  exercised by the test suite.
- The mock catalog is synthetic and exists only to test the pipeline.
