# RFC: Commitment Support for AWS CUR Analyzer

## Context
We need to extend the contract model beyond discounts and rates to include commitments.
Commitments represent a minimum spend or minimum usage agreement in an AWS contract.
If actual spend/usage falls below the committed amount, a shortfall fee is applied.

The existing system applies discounts and rates to line items in DuckDB, with rules
stored in Postgres. We must add commitments without breaking current behavior and
ensure the logic stays explainable and testable.

## Proposed Solution
1. **Data model**
   - Add a `commitments` table in Postgres with:
     - `commitment_type` = `spend` or `usage`
     - `commitment_amount`
     - Same filter dimensions as discounts/rates (service, instance family, OS, region).
2. **API**
   - CRUD endpoints for commitments.
   - Add `GET /api/commitments/fees` to return per-commitment fee breakdown + total.
3. **Computation**
   - Spend commitment fee:
     - `fee = max(0, commitment_amount - actual_spend)`
   - Usage commitment fee:
     - `average_rate = discounted_cost / total_usage` (weighted average)
     - `fee = max(0, commitment_amount - actual_usage) * average_rate`
   - Add total commitment fees to the discounted cost and blended rate outputs.
4. **SQL safety**
   - All rule conditions use parameterized queries to avoid injection risk.
5. **Polymorphism for commitments**
   - Use a base commitment class with spend/usage subclasses to keep logic isolated
     and make future commitment types straightforward.
6. **Financial precision**
   - Use Decimal for fee math in Python to avoid float rounding drift.
7. **Operational quality**
   - Structured logs for fee calculations to aid debugging.
   - Fixture loading uses logging instead of print for reuse in scripts/CI.

## Trade-offs
- **Standalone entity vs. Rule subclass**
  - Considered modeling commitments as a subclass of “Rule.” Rejected because
    commitments are evaluated on aggregates (period totals), while discounts/rates
    are evaluated per line item. Mixing these would blur the evaluation model.
- **Discounted vs. undiscounted rate for usage commitments**
  - Using discounted cost for the average rate aligns with “what you paid,” but can
    make commitments feel cheaper than undiscounted usage. Alternative: base average
    rate on undiscounted cost if commitments should ignore discounts.
- **Per-service filtering**
  - Applying the service filter to both usage/spend and commitment fee keeps the
    user’s view consistent, but it can hide cross-service commitments if those were
    intended to be global.

## Implementation Sketch
```python
class SpendCommitment(BaseCommitment):
    def calculate_fee(self, events): ...

class UsageCommitment(BaseCommitment):
    def calculate_fee(self, events): ...
```
Reason: keeps fee math scoped to each commitment type and reduces branching.

## Alternatives Considered
- **Compute fees in Postgres**
  - Rejected to avoid duplicating the DuckDB cost expression logic and to keep all
    cost computation in one engine.
- **Pre-aggregated commitment ledger**
  - Rejected for now due to added schema complexity. Could be revisited for scale.
- **Use ORM instead of SQL builders**
  - Rejected for now; parameterization already addresses SQL injection and keeps the
  DuckDB-specific SQL minimal and explicit.
 - **Continue using float for fee math**
  - Rejected to avoid rounding drift in financial calculations.

## Ambiguities & Assumptions
- **“Average rate” definition**
  - The prompt says “average rate you paid.” I assume a *weighted average*:
    `Total Discounted Cost / Total Usage`, not a simple average of hourly rates.
    This avoids skew from small usage spikes at high prices.
- **Zero usage for usage commitments**
  - If usage is zero, average rate is treated as 0 to avoid divide-by-zero; fee is 0.
- **Service-filtered endpoints**
  - Commitment fees respect the same service filter used in cost endpoints.

## Implementation Notes (Callouts)
- Injection risk eliminated via parameterized rule conditions; verified with an
  injection-style test payload.
- Commitment fee logic is polymorphic (spend vs. usage) for clarity and extensibility.
- `/api/commitments/fees` returns per-commitment fee breakdowns for transparency.
- Commitment fee calculations use Decimal to keep money math deterministic.

## Non-Goals
- Building a full CUR ingestion pipeline or data validation service.
- Frontend UI changes for commitments or fee breakdowns.
- Multi-period rollups or historical time-series tracking.

## Success Metrics
- Commitment fees are correctly computed for spend and usage.
- Existing discount/rate behavior is unchanged when no commitments exist.
- Tests cover core and edge cases (zero usage, overlapping rules, multiple commitments).
