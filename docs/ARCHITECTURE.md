# Architecture Overview (Onboarding)

Welcome! This is a short, practical overview of how the AWS CUR Analyzer works so you
can get productive quickly.

## Context
The service analyzes AWS Cost & Usage Report (CUR) data and applies contract rules
(discounts, rates, and commitments) to compute discounted costs and any commitment fees.

## Data Flow at a Glance
```mermaid
flowchart LR
  CUR[CUR Parquet File] --> DuckDB[DuckDB cur_data table]
  Rules["Rules in Postgres<br/>(discounts, rates, commitments)"] --> Queries
  DuckDB --> Queries["SQL cost expression<br/>+ commitment fee calc"]
  Queries --> API[FastAPI endpoints]
  API --> UI[Dashboard / Clients]
```

## Key Concepts
- **Events**: Each row in `cur_data` is a usage event (service, region, cost, usage).
- **Rules**:
  - **Discounts** and **Rates** apply *per event* (line-item level).
  - **Commitments** apply to *aggregates* over time (total spend or total usage).
- **Fees**:
  - Spend commitment fee = shortfall dollars.
  - Usage commitment fee = shortfall usage * weighted average rate paid.

## Why Commitments Are Different from Rules
Discounts and rates are evaluated per line item, so they fit naturally into a SQL
expression applied row-by-row. Commitments, on the other hand, are evaluated on totals
(e.g., "spend at least $X over the period"). That means they must be computed after
aggregating the usage data. We keep that logic separate to avoid mixing line-item
rules with period-level logic.

## Where to Look in the Code
- `backend/database.py`: Loads CUR data into DuckDB.
- `backend/pg_database.py`: Stores rule definitions (discounts, rates, commitments).
- `backend/queries.py`: Builds cost expressions and calculates commitment fees.
- `backend/commitments.py`: Polymorphic commitment types (spend vs. usage).
- `backend/main.py`: API routes and validation.

## How We Compute Costs
1. Build a SQL expression that applies all discounts and rates.
2. Compute total discounted cost from DuckDB.
3. Compute commitment shortfall fees based on aggregated totals.
4. Add fees to discounted totals and return results via the API.

## Helpful Endpoints
- `GET /api/costs/undiscounted`
- `GET /api/costs/discounted`
- `GET /api/costs/blended-rate`
- `GET /api/commitments/fees` (per-commitment fee breakdown)

If you want a deeper dive, see `docs/PROJECT_WRITEUP.md` and `docs/RFC_COMMITMENTS.md`.
