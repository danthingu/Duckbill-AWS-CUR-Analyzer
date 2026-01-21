# Spec: Fix SQL Injection in _build_rule_condition

## Goal
Remove SQL injection risk from `_build_rule_condition` while preserving the rule-matching behavior used by discounts and rates.

## Plan
- Replace string interpolation of rule values with parameter placeholders.
- Thread parameters through `_build_cost_expression` and the queries that execute it.
- Keep the same matching semantics (AND across dimensions, OR within each dimension).

## Acceptance Criteria
- Rule values never appear directly in SQL strings.
- Discounted cost and blended rate calculations still work with parameterized queries.
- Behavior for empty criteria lists remains "match all."

## Codebase Location
- `backend/queries.py`

## Example Snippet (Explain why the Fix Works)
```python
_RULE_FIELDS = {
    "service_codes": "product_servicecode",
    "instance_type_families": "product_instance_type_family",
    "operating_systems": "product_operating_system",
    "regions": "product_region",
}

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

    if not conditions:
        return "1=1", []

    return " AND ".join(conditions), params
```

```python
cost_expr, cost_params = _build_cost_expression()
result = conn.execute(
    f"SELECT COALESCE(SUM({cost_expr}), 0) FROM cur_data",
    cost_params,
).fetchone()
```

For example, instead of writing:

"Only include rows where service code is 'AmazonEC2' OR 'AmazonS3'"

Now, we have:

"Only include rows where service code is IN (?, ?)"

and then pass the values ["AmazonEC2", "AmazonS3"] separately. 
By using `?` placeholders and supplying values separately in `cost_params`, user-provided
values never appear inside the SQL string, preventing injection while preserving matching logic.

## Verification (Injection Test)
We added a test that uses a payload like `"AmazonS3' OR 1=1 --"` to prove the match
does not expand and the discounted cost stays unchanged.

```python
injection_value = "AmazonS3' OR 1=1 --"
monkeypatch.setattr(queries, "load_discounts", lambda: [{
    "discount_percentage": 1.0,
    "service_codes": [injection_value],
    ...
}])
assert queries.get_discounted_cost(conn) == pytest.approx(undiscounted)
```

Reason: it demonstrates the fix in a way that is easy to reason about and hard to
regress later.
