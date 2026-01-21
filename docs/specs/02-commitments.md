# Spec: Add Commitment Support

## Goal
Add contractual commitments for spend or usage, and apply shortfall fees to the total discounted cost.

## Plan
- Add a `commitments` table in Postgres with:
  - `commitment_type` (`spend` or `usage`)
  - `commitment_amount` (numeric)
  - The same filter dimensions as discounts/rates.
- Add CRUD helpers in `backend/pg_database.py` and new FastAPI endpoints under `/api/commitments`.
- Extend `backend/queries.py` with commitment loading and fee calculation:
  - Spend commitment fee = `max(0, commitment_amount - actual_spend)`.
  - Usage commitment fee = `max(0, commitment_amount - actual_usage) * average_rate`.
  - Average rate = discounted spend / usage for the matching rows (0 if usage is 0).
- Include commitment fees in `get_discounted_cost` and `get_blended_discount_rate`.
- Allow fixtures to load commitments from `discounts.json`.
- Use Decimal for commitment fee math to avoid float rounding drift.

## Acceptance Criteria
- Commitments are persisted, retrievable, and editable via API.
- Total discounted cost includes commitment fees when under the commitment.
- Usage commitments compute fees based on the matching average rate.
- Existing discount/rate behavior remains unchanged when no commitments exist.

## Assumptions
- If a usage commitment has zero matching usage, its average rate is treated as 0.
- When requesting service-filtered costs, commitment fees are calculated using the same filter.

## Example (Real Numbers)
### Spend Commitment
Before: EC2 Linux spend is $80 for the period. Commitment is $100.
- Shortfall = $100 - $80 = $20
- Fee added = $20
After: Discounted total increases by $20.

### Usage Commitment
Before: S3 storage usage is 60 gb-hrs. Commitment is 100 gb-hrs.
Discounted spend for those rows is $90.
- Average rate = $90 / 60 gb-hrs = $1.50 per gb-hr
- Shortfall = 100 - 60 = 40 gb-hrs
- Fee added = 40 * $1.50 = $60
After: Discounted total increases by $60.

## Implementation Notes (Simple + Extensible)
We used separate commitment classes for spend and usage. This keeps fee math isolated
and makes future commitment types easier to add.

```python
class SpendCommitment(BaseCommitment):
    def calculate_fee(self, events): ...

class UsageCommitment(BaseCommitment):
    def calculate_fee(self, events): ...
```

We also added a fee breakdown endpoint so users can see *why* a fee was applied.

```python
GET /api/commitments/fees
```

Reason: clear, explainable billing logic builds trust and simplifies support.

## Codebase Location
- `backend/commitments.py`
- `backend/queries.py`
- `backend/pg_database.py`
- `backend/main.py`
