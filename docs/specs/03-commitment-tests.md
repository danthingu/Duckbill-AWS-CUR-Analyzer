# Spec: Tests for Commitment Fees

## Goal
Verify commitment fee calculations for spend and usage commitments.

## Plan
- Use an in-memory DuckDB connection with a minimal `cur_data` table.
- Monkeypatch `load_discounts`, `load_rates`, and `load_commitments` to avoid Postgres.
- Add tests that cover:
  - Spend commitment shortfall adds a fee.
  - Usage commitment shortfall multiplies by the average rate.
  - No fee when the commitment threshold is met.
  - Injection payload does not bypass rule matching.
  - Multiple commitments in the same scope add up.
  - Service-filtered costs apply matching commitments only.
  - Zero-usage commitments return zero fee.
  - Overlapping discount/rate rules still compute the correct usage average rate.

## Acceptance Criteria
- Tests pass without relying on Postgres or the parquet file.
- Fee calculations match the expected shortfalls and rates.

## Benefits of These Tests
- Proves commitment math is correct for both spend and usage.
- Covers real-world edge cases that commonly break billing logic.
- Ensures safety from SQL injection in rule conditions.
- Verifies filters and overlaps behave predictably for users.
- Confirms Decimal-based fee math still returns stable, user-facing totals.

## What We Tested (Checklist)
- Spend shortfall fee adds the missing dollars.
- Usage shortfall fee multiplies missing units by weighted average rate.
- No fee when commitments are satisfied.
- Zero usage does not produce divide-by-zero or unexpected fees.
- Multiple commitments add up instead of overwriting each other.
- Service filters apply to commitment fees consistently.
- Overlapping discounts/rates pick the lowest effective cost.
- Injection-style payloads are treated as literal values.

## Example Injection Test (Why the Fix Matters)
```python
def test_injection_payload_does_not_bypass_rule_matching(monkeypatch):
    conn = duckdb.connect()
    _setup_cur_data(conn, [
        ("AmazonS3", "", "", "us-east-1", 100.0, 10.0),
        ("AmazonEC2", "", "", "us-east-1", 50.0, 5.0),
    ])

    injection_value = "AmazonS3' OR 1=1 --"
    monkeypatch.setattr(queries, "load_discounts", lambda: [{
        "id": 12,
        "name": "Injected discount",
        "discount_percentage": 1.0,
        "service_codes": [injection_value],
        "instance_type_families": [],
        "operating_systems": [],
        "regions": [],
    }])
    monkeypatch.setattr(queries, "load_rates", lambda: [])
    monkeypatch.setattr(queries, "load_commitments", lambda: [])

    undiscounted = queries.get_undiscounted_cost(conn)
    discounted = queries.get_discounted_cost(conn)
    assert discounted == pytest.approx(undiscounted)
```

## Example Service-Filter Test (Why It Matters)
This ensures commitment fees respect the requested service filter.

```python
assert queries.get_discounted_cost(conn, service="AmazonS3") == pytest.approx(20.0)
```

Reason: without this, EC2 commitments could leak into S3-only views.
