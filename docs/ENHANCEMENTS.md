# Enhancements & Notes

This doc captures additions, rationale, and concrete next steps for scaling
the codebase. It includes implemented changes and suggestions for further improvement.

## 1) Design Decisions & Tradeoffs
- **Commitment fees use discounted cost**: For usage commitments, the “average rate paid”
  is based on the discounted cost expression. This matches how customers experience the
  effective rate after all discounts and rate overrides. Alternative: compute average
  rate from undiscounted cost if you want commitment fees independent of discounts.
- **Parameterized SQL**: `_build_rule_condition` now uses placeholders to prevent SQL
  injection. This keeps SQL stable and pushes values into parameters.
- **Service-filtered costs**: When the API is called with a service filter, commitment
  fees are computed with the same filter to keep results consistent with the user’s view.
- **Polymorphic commitments**: Spend and usage commitments live in separate classes,
  which keeps the fee math focused and makes new commitment types easy to add.
- **Rule value normalization**: Rule values are trimmed and empty strings removed to
  avoid mismatches caused by whitespace or blank entries.

Code sample (parameterized rule conditions):
```python
def _normalize_rule_values(values):
    return [value.strip() for value in values if value and value.strip()]

def _build_rule_condition(rule: Discount | Rate | Commitment) -> tuple[str, list[str]]:
    conditions = []
    params: list[str] = []
    for field, column in _RULE_FIELDS.items():
        values = _normalize_rule_values(rule[field])
        if not values:
            continue
        placeholders = ", ".join("?" for _ in values)
        conditions.append(f"{column} IN ({placeholders})")
        params.extend(values)
    return (" AND ".join(conditions) if conditions else "1=1", params)
```

Code sample (polymorphic commitments):
```python
class SpendCommitment(BaseCommitment):
    def calculate_fee(self, events): ...

class UsageCommitment(BaseCommitment):
    def calculate_fee(self, events): ...
```

## 2) Expanded Tests (Edge Cases)
Implemented tests in `backend/tests/test_commitments.py` for:
- Zero-usage commitments (average rate defaults to 0).
- Multiple commitments on the same scope (fees add up).
- Service-filtered costs only apply matching commitments.
- Overlapping discount + rate rules for usage commitments (lowest cost wins).

Code sample (edge-case test):
```python
def test_usage_commitment_zero_usage_fee_zero(monkeypatch):
    conn = duckdb.connect()
    _setup_cur_data(conn, [("AmazonS3", "", "", "us-east-1", 0.0, 0.0)])
    monkeypatch.setattr(queries, "load_commitments", lambda: [{
        "id": 4, "name": "S3 usage", "commitment_type": "usage",
        "commitment_amount": 10.0, "service_codes": ["AmazonS3"],
        "instance_type_families": [], "operating_systems": [], "regions": [],
    }])
    assert queries.get_commitment_fees(conn) == pytest.approx(0.0)
```

## 3) Commitment Fee Breakdown Endpoint
Implemented `GET /api/commitments/fees` which returns per-commitment fee details and
total fees. The response includes commitment metadata, actuals, shortfall, and fee.
Documented in `docs/PROJECT_WRITEUP.md`.

Code sample (endpoint):
```python
@app.get("/api/commitments/fees")
async def list_commitment_fees(service: str | None = None) -> dict:
    conn = get_connection()
    breakdown = get_commitment_fee_breakdown(conn, service)
    total_fee = sum(item["fee"] for item in breakdown)
    return {"service": service, "total_fee": round(total_fee, 2), "breakdown": breakdown}
```

## 4) Input Validation & Error Handling
Implemented basic validation in `backend/main.py`:
- `discount_percentage` must be between 0 and 1.
- `rate_per_unit` must be >= 0.
- `commitment_amount` must be >= 0.

Suggested future change: move validation into Pydantic validators for centralized
schema enforcement and more descriptive error responses.

## 4b) Financial Precision (Decimal)
Commitment fee math uses `Decimal` in Python to avoid float rounding drift.

Code sample:
```python
commitment_amount = Decimal(str(record["commitment_amount"]))
shortfall = commitment_amount - actual_spend
fee = shortfall if shortfall > Decimal("0") else Decimal("0")
```

Reason: money math is sensitive; Decimal makes results deterministic and auditable.

Code sample (validation guard):
```python
def _validate_commitment_payload(commitment: CommitmentCreate) -> None:
    if commitment.commitment_amount < 0:
        raise HTTPException(
            status_code=422,
            detail="commitment_amount must be greater than or equal to 0",
        )
```

## 5) Data Quality Assumptions & Hardening
Assumptions:
- Usage units are consistent within a commitment scope (e.g., gb-hrs for S3).
- Costs and usage are non-negative.
- Nulls are handled by SQL `COALESCE` and filtered WHERE clauses.

Suggested hardening:
- Explicit unit checks or normalization for usage-based commitments.
- Data validation job to reject malformed CUR rows (e.g., negative usage).
- Add coverage for empty strings vs NULL values in dimensional columns.

Code sample (conceptual data validation):
```sql
SELECT COUNT(*) AS invalid_rows
FROM cur_data
WHERE line_item_usage_amount < 0 OR line_item_unblended_cost < 0;
```

## 6) Observability Hooks
Implemented minimal logging in `backend/queries.py`:
- Debug logs for cost expression build size.
- Info logs for total commitment fees and count.
- Structured logs per commitment with commitment amount, actuals, average rate, and fee.

Fixture logging (reusable in CI/scripts):
```python
def load_fixtures(logger=None):
    logger = logger or logging.getLogger(__name__)
    logger.info("loading fixtures...")
```

Suggested future change:
- Structured logging (JSON) and correlation IDs per request.
- Metrics counters (e.g., Prometheus) for fees and query timing.

Code sample (logging hook):
```python
logger.info(
    "commitment_fees_total=%s commitment_count=%s",
    total_fees,
    len(breakdown),
)
```

Code sample (per-commitment structured log):
```python
logger.info(
    "commitment_fee_calculated commitment_id=%s commitment_type=%s "
    "commitment_amount=%s actual_spend=%s actual_usage=%s average_rate=%s fee=%s",
    commitment["id"],
    commitment["commitment_type"],
    rule.commitment_amount,
    fee_details.get("actual_spend"),
    fee_details.get("actual_usage"),
    fee_details.get("average_rate"),
    fee_details.get("fee"),
)
```

## 7) Schema Migration Notes
New table: `commitments`. Current approach uses `CREATE TABLE IF NOT EXISTS` in
`backend/pg_database.py`.

Suggested future change:
- Adopt Alembic or SQL migrations with explicit versioning.
- Include a migration checklist for adding indexes or new columns.

Code sample (current schema setup):
```sql
CREATE TABLE IF NOT EXISTS commitments (
  id SERIAL PRIMARY KEY,
  name VARCHAR(255) NOT NULL,
  commitment_type VARCHAR(16) NOT NULL,
  commitment_amount DECIMAL(12,4) NOT NULL,
  service_codes TEXT[] DEFAULT '{}',
  instance_type_families TEXT[] DEFAULT '{}',
  operating_systems TEXT[] DEFAULT '{}',
  regions TEXT[] DEFAULT '{}'
);
```

## 8) Performance Notes
Current cost expression grows linearly with number of discounts + rates.

Suggested future change:
- Cache built cost expressions for a request lifecycle.
- Pre-compute and store rule partitions to reduce expression size.
- Consider indexing the most-used dimension columns for large datasets.

Code sample (simple cache sketch):
```python
from functools import lru_cache

@lru_cache(maxsize=1)
def _cached_cost_expression() -> tuple[str, list[str]]:
    return _build_cost_expression()
```

## 9) If I Had More Time (Prioritized)
1. Add a robust rule validation layer with clear error feedback.
2. Add per-commitment fee metrics and request tracing.
3. Add a CUR ingestion pipeline with data validation and schema enforcement.
4. Add UI support for viewing commitments and fee breakdowns.

## 10) Reproducible Demo (Tiny Dataset)
Sample dataset: `docs/demo/cur_data_sample.csv`

Rules:
- Discount: S3 50% off.
- Rate: EC2 flat rate $2 per unit.
- Commitment: S3 usage commitment of 15 gb-hrs.
- Commitment: EC2 spend commitment of $50.

Expected outputs:
- Undiscounted total: $180
- Discounted total (before commitments): $90
- S3 usage fee: 5 gb-hrs shortfall * $5/gb-hr = $25
- EC2 spend fee: $50 - $40 = $10
- Discounted total (after commitments): $125

Code sample (load demo data in DuckDB):
```python
conn.execute(
    "CREATE TABLE cur_data AS SELECT * FROM read_csv_auto('docs/demo/cur_data_sample.csv')"
)
```

## 11) Additional Risks & Proposed Improvements (Not Yet Implemented)
- **Schema redesign for rule criteria**: replace `{}` array columns with a normalized
  `rule_filters` table (`rule_id`, `dimension`, `value`) to improve indexing, query
  flexibility, and validation. This avoids hard-to-validate freeform arrays.
- **UI guardrails**: use `/api/filter-options` to drive dropdowns so users select valid
  service codes/regions/OS values instead of typing freeform strings.
- **Dependent validation**: enforce rule dependencies (e.g., if service is EC2, allow
  instance type families; if S3, hide instance types).
- **Billing period snapshots**: add an `invoice_runs` table that stores the rule set,
  CUR snapshot, and computed fees for a closed period to prevent retroactive changes
  if AWS backfills data.
- **AuthN/AuthZ**: protect all write endpoints (POST/PUT/DELETE) and add role checks so
  only authorized users can alter discounts, rates, or commitments.
- **Audit log table**: record who changed what and when (rule id, old/new values) for
  compliance and debugging.
- **Rule scaling limits**: guard against huge `LEAST(rule1, rule2, ...)` expressions by
  setting a max number of active rules or switching to an ordered evaluation approach.

## 12) Already Implemented in This Submission
- **Strict validation** for discounts, rates, and commitments.
- **Decimal-based commitment fee math** to avoid float rounding drift.
- **Structured logging** for commitment fee calculations and fixture loading.
