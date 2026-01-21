# AWS CUR Analyzer - Project Overview

## What this service does
This service analyzes AWS Cost & Usage Report (CUR) data to show how contractual rules
change effective spend. It loads one CUR parquet file into DuckDB, applies discounts,
rate overrides, and commitments from Postgres, and exposes summary metrics through a
FastAPI backend that the frontend dashboard consumes.

## Data flow
1. **Startup**: FastAPI initializes an in-memory DuckDB connection and loads the CUR
   parquet file into a `cur_data` table. Postgres is initialized with tables for
   discounts, rates, and commitments.
2. **Querying**: API handlers call functions in `backend/queries.py` which build SQL
   expressions that apply all discounts and rates to each line item. The expression
   is executed entirely in DuckDB.
3. **Commitments**: After discount/rate calculations, commitment shortfall fees are
   computed per commitment rule and added to the discounted total.
4. **Responses**: The API returns cost totals, blended discount rate, and CRUD
   operations for rules.

## Key components
- `backend/database.py`: Loads CUR data into DuckDB and maintains an in-memory
  connection for fast analytical queries. Example: reading the CUR parquet into `cur_data`.
- `backend/pg_database.py`: Stores contract rules (discounts, rates, commitments)
  and provides CRUD operations. Example: saving a “50% off EC2 Linux” discount.
- `backend/queries.py`: Builds SQL expressions, computes discounted cost, blended
  discount rate, and commitment fees. Example: `LEAST(...)` picks the cheapest rule.
- `backend/commitments.py`: Polymorphic commitment types and fee calculations.
  Example: usage commitments calculate `shortfall * average_rate`.
- `backend/main.py`: FastAPI routes for costs, filters, and rule management.
  Example: `GET /api/costs/discounted` returns the total after rules.
- `backend/fixtures.py`: Loads example rules from `discounts.json`.
  Example: bootstrapping sample discounts for local testing.
- `backend/fixtures.py`: Uses logging instead of print so fixture loading is script/CI friendly.
  Example: `logger.info("loading %s rates", len(rates))`.

## Contract rules
- **Discounts**: Percentage reductions applied to matching usage.
  Example: “50% off AmazonEC2” turns a $10 line item into $5.
- **Rates**: Flat per-unit rates that can override the default cost when cheaper.
  Example: “$0.02/GB-hr for S3” can beat the default blended cost.
- **Commitments**:
  - **Spend**: If actual spend is below the committed amount, the shortfall is
    added as a fee.
    Example: commit $100, spend $80 → fee $20.
  - **Usage**: If usage is below the committed amount, the shortfall is charged
    at the average discounted rate for the matching usage during the period.
    Example: commit 100 GB-hrs, use 60 GB-hrs → pay for 40 GB-hrs at avg rate.

## Commitment Fee Math (Explicit)
### Spend commitment
Formula:
- `fee = max(0, commitment_amount - actual_spend)`

Example:
- Commitment = $100
- Actual spend = $72
- Shortfall = $100 - $72 = $28
- Fee = $28

### Usage commitment (weighted average rate)
Formula:
- `weighted average_rate = total_discounted_cost / total_usage`
- `fee = max(0, commitment_amount - actual_usage) * weighted average_rate`

Example:
- Commitment = 100 gb-hrs
- Actual usage = 60 gb-hrs
- Shortfall = 100 - 60 = 40 gb-hrs
- Total discounted cost for those rows = $7.20
- Average rate paid = $7.20 / 60 = $0.12 per gb-hr
- Fee = 40 * $0.12 = $4.80

Why weighted average (not simple average):
- Weighted average uses total cost / total usage, so bigger usage periods count more.
- This avoids skew from small, expensive spikes.
  Example: 10 GB-hrs at $0.20 and 90 GB-hrs at $0.10.
  Weighted average = ($2 + $9) / 100 = $0.11, while simple average = $0.15.
  We choose the weighted average because it matches what you actually paid.

## Implementation Notes (Why These Changes Help)
- **Polymorphic commitments** keep spend vs. usage logic separate and make future
  commitment types easier to add without branching everywhere.
  ```python
  class SpendCommitment(BaseCommitment):
      def calculate_fee(self, events): ...

  class UsageCommitment(BaseCommitment):
      def calculate_fee(self, events): ...
  ```
- **Fee breakdown endpoint** provides auditability for users and support teams.
  ```python
  @app.get("/api/commitments/fees")
  async def list_commitment_fees(...): ...
  ```
- **Parameterized SQL** avoids injection risks while keeping the same matching logic.
  Example: `product_servicecode IN (?, ?)` with values passed separately.
- **Structured logs for commitment fees** make it easier to debug fee calculations
  in production without adding new endpoints.
  Example: log commitment amount, actual usage, average rate, and fee.
- **Decimal-based fee math** avoids float rounding drift in commitment calculations.
  Example: $0.10 + $0.20 stays exactly $0.30 with Decimal.

## Notable Updates (Callouts)
- **SQL injection fix**: rule conditions now use parameter placeholders; verified by an
  injection test case that fails before the fix and passes after.
  Example: `"AmazonS3' OR 1=1 --"` is treated as a literal value, not SQL.
- **Commitment polymorphism**: spend and usage commitments are separate classes to keep
  fee math clear and extensible.
  Example: adding a future “request count” commitment is a new class, not a new if/else.
- **Fee breakdown endpoint**: `/api/commitments/fees` exposes per-commitment fees for
  transparency and support/debugging.
  Example: returns `{ commitment_id, shortfall, fee }` per rule.
- **Structured logs**: commitment fee calculations emit key values (commitment, actuals,
  average rate, fee) for observability.
  Example: `commitment_fee_calculated ... average_rate=0.12 fee=4.80`.
- **Decimal fee math**: commitment fee calculations use `Decimal` to avoid floating-point
  rounding drift in money math.
  Example: consistent totals across runs with no float rounding surprise.
- **Normalized rule inputs**: rule values are trimmed and empty entries are dropped.
  Example: `" AmazonS3 "` matches correctly instead of failing due to whitespace.
- **Validation**: basic bounds checking for discounts, rates, and commitments.
  Example: reject `discount_percentage=1.5`.
- **Fixtures use logging**: fixture loading uses logging instead of print for reuse in
  scripts and CI.
  Example: logs can be routed to files or filtered by level.
- **Architecture doc**: see `docs/ARCHITECTURE.md` for a one-page onboarding view.
  Example: Mermaid diagram shows data flow from CUR to API.

## Useful endpoints
- `GET /api/costs/undiscounted`
- `GET /api/costs/discounted`
- `GET /api/costs/blended-rate`
- `GET /api/discounts` (also returns rates and commitments)
- `GET /api/commitments`
- `GET /api/commitments/fees` (per-commitment fee breakdown)
- `POST/PUT/DELETE` for `/api/discounts`, `/api/rates`, and `/api/commitments`

## Extending the project
Common extensions would include:
- Adding more CUR files and date-range filtering.
- Exposing commitment fee details separately (per commitment or per service).
- Supporting additional rule dimensions or unit types.
