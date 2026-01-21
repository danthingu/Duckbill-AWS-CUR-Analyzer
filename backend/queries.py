"""SQL queries for AWS CUR cost calculations."""

import logging
from decimal import Decimal
from typing import TypedDict

import duckdb

from .commitments import CommitmentEvent, commitment_from_record
from .pg_database import (
    get_all_discounts,
    get_all_rates,
    get_all_commitments,
    Discount,
    Rate,
    Commitment,
)

logger = logging.getLogger(__name__)

_RULE_FIELDS: dict[str, str] = {
    "service_codes": "product_servicecode",
    "instance_type_families": "product_instance_type_family",
    "operating_systems": "product_operating_system",
    "regions": "product_region",
}


def _normalize_rule_values(values: list[str]) -> list[str]:
    """Normalize rule values by trimming whitespace and dropping blanks."""
    return [value.strip() for value in values if value and value.strip()]


class CommitmentFeeBreakdownItem(TypedDict, total=False):
    """Typed structure for commitment fee breakdown responses."""

    commitment_id: int
    name: str
    commitment_type: str
    commitment_amount: float
    actual_spend: float
    actual_usage: float
    average_rate: float
    shortfall: float
    fee: float
    service_codes: list[str]
    instance_type_families: list[str]
    operating_systems: list[str]
    regions: list[str]


_NUMERIC_KEYS: tuple[str, ...] = (
    "commitment_amount",
    "actual_spend",
    "actual_usage",
    "average_rate",
    "shortfall",
    "fee",
)


def _decimal_to_float(value: Decimal | None) -> float | None:
    """Convert Decimal to float for JSON-friendly responses."""
    if value is None:
        return None
    return float(value)


def load_discounts() -> list[Discount]:
    """Load discount rules from PostgreSQL."""
    return get_all_discounts()


def load_rates() -> list[Rate]:
    """Load rate rules from PostgreSQL."""
    return get_all_rates()


def load_commitments() -> list[Commitment]:
    """Load commitment rules from PostgreSQL."""
    return get_all_commitments()


def get_discounts() -> list[Discount]:
    """Get all configured discount rules."""
    return load_discounts()


def get_rates() -> list[Rate]:
    """Get all configured rate rules."""
    return load_rates()


def get_commitments() -> list[Commitment]:
    """Get all configured commitment rules."""
    return load_commitments()


def _build_rule_condition(rule: Discount | Rate | Commitment) -> tuple[str, list[str]]:
    """
    Build a SQL condition for a single discount, rate, or commitment rule.

    Uses AND logic across criteria (all non-empty criteria must match).
    Within each criterion, uses OR logic (any value matches).
    Empty lists mean "match all" for that dimension.
    """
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
        # No criteria specified - this rule matches everything
        return "1=1", []

    return " AND ".join(conditions), params


def _build_cost_expression() -> tuple[str, list[str]]:
    """
    Build a SQL expression that calculates the final cost for each line item.

    Multiple discounts and rates can apply to the same line item.
    The final cost is the MINIMUM across:
    - All applicable discount calculations: cost * (1 - discount_percentage)
    - All applicable rate calculations: usage_amount * rate_per_unit
    - The original undiscounted cost (fallback)

    Returns a LEAST() expression that evaluates all options.
    """
    discounts = load_discounts()
    rates = load_rates()

    # If no discounts or rates, just return the original cost
    if not discounts and not rates:
        return "line_item_unblended_cost", []

    logger.debug(
        "building_cost_expression discounts=%s rates=%s",
        len(discounts),
        len(rates),
    )

    # Build list of all cost expressions to compare
    cost_expressions = ["line_item_unblended_cost"]  # fallback: original cost
    params: list[str] = []

    # Add discount expressions
    for discount in discounts:
        condition, condition_params = _build_rule_condition(discount)
        multiplier = 1 - discount["discount_percentage"]
        # If condition matches, return discounted cost; else return original cost
        cost_expressions.append(
            f"CASE WHEN ({condition}) THEN line_item_unblended_cost * {multiplier} "
            f"ELSE line_item_unblended_cost END"
        )
        params.extend(condition_params)

    # Add rate expressions
    for rate in rates:
        condition, condition_params = _build_rule_condition(rate)
        rate_per_unit = rate["rate_per_unit"]
        # If condition matches, return rate-based cost; else return original cost
        cost_expressions.append(
            f"CASE WHEN ({condition}) THEN line_item_usage_amount * {rate_per_unit} "
            f"ELSE line_item_unblended_cost END"
        )
        params.extend(condition_params)

    return f"LEAST({', '.join(cost_expressions)})", params


def _build_where_clause(
    rule: Discount | Rate | Commitment, service: str | None = None
) -> tuple[str, list[str]]:
    """Build WHERE clause and parameters for a rule and optional service filter."""
    condition, condition_params = _build_rule_condition(rule)
    where_clauses = [condition] if condition else []
    params = condition_params[:]

    if service:
        where_clauses.append("product_servicecode = ?")
        params.append(service)

    where_sql = " AND ".join(where_clauses) if where_clauses else "1=1"
    return where_sql, params


def _fetch_commitment_events(
    conn: duckdb.DuckDBPyConnection,
    cost_expr: str,
    cost_params: list[str],
    where_sql: str,
    params: list[str],
) -> list[CommitmentEvent]:
    """Fetch aggregated usage and cost data for commitment calculations."""
    result = conn.execute(
        f"""
        SELECT
            COALESCE(SUM({cost_expr}), 0) as discounted_cost,
            COALESCE(SUM(line_item_usage_amount), 0) as usage_amount
        FROM cur_data
        WHERE {where_sql}
    """,
        cost_params + params,
    ).fetchone()
    discounted_cost = Decimal(str(result[0])) if result else Decimal("0")
    usage_amount = Decimal(str(result[1])) if result else Decimal("0")
    return [{"discounted_cost": discounted_cost, "usage_amount": usage_amount}]


def _calculate_commitment_breakdown_decimal(
    conn: duckdb.DuckDBPyConnection, service: str | None = None
) -> list[dict]:
    """Return commitment fee details with Decimal values for financial accuracy."""
    commitments = load_commitments()
    if not commitments:
        return []

    cost_expr, cost_params = _build_cost_expression()
    breakdown: list[dict] = []

    for commitment in commitments:
        if (
            service
            and commitment["service_codes"]
            and service not in commitment["service_codes"]
        ):
            continue
        where_sql, params = _build_where_clause(commitment, service)
        events = _fetch_commitment_events(
            conn=conn,
            cost_expr=cost_expr,
            cost_params=cost_params,
            where_sql=where_sql,
            params=params,
        )
        rule = commitment_from_record(commitment)
        fee_details = rule.calculate_fee(events)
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
        breakdown.append(
            {
                "commitment_id": commitment["id"],
                "name": commitment["name"],
                "commitment_type": commitment["commitment_type"],
                "commitment_amount": rule.commitment_amount,
                "service_codes": commitment["service_codes"],
                "instance_type_families": commitment["instance_type_families"],
                "operating_systems": commitment["operating_systems"],
                "regions": commitment["regions"],
                **fee_details,
            }
        )

    return breakdown


def get_all_services(conn: duckdb.DuckDBPyConnection) -> list[str]:
    """Get all unique product service codes."""
    result = conn.execute(
        """
        SELECT DISTINCT product_servicecode
        FROM cur_data
        WHERE product_servicecode IS NOT NULL
        ORDER BY product_servicecode
    """
    ).fetchall()
    return [row[0] for row in result]


def get_undiscounted_cost(
    conn: duckdb.DuckDBPyConnection, service: str | None = None
) -> float:
    """
    Get total undiscounted cost (sum of line_item_unblended_cost).
    If service is provided, filter by that service code.
    """
    if service:
        result = conn.execute(
            """
            SELECT COALESCE(SUM(line_item_unblended_cost), 0)
            FROM cur_data
            WHERE product_servicecode = ?
        """,
            [service],
        ).fetchone()
    else:
        result = conn.execute(
            """
            SELECT COALESCE(SUM(line_item_unblended_cost), 0)
            FROM cur_data
        """
        ).fetchone()

    return float(result[0]) if result else 0.0


def get_discounted_cost(
    conn: duckdb.DuckDBPyConnection, service: str | None = None
) -> float:
    """
    Get total discounted cost after applying contracted discounts, rates, and commitments.
    Calculations are done entirely in SQL as required.
    """
    cost_expr, cost_params = _build_cost_expression()

    if service:
        result = conn.execute(
            f"""
            SELECT COALESCE(SUM({cost_expr}), 0)
            FROM cur_data
            WHERE product_servicecode = ?
        """,
            cost_params + [service],
        ).fetchone()
    else:
        result = conn.execute(
            f"""
            SELECT COALESCE(SUM({cost_expr}), 0)
            FROM cur_data
        """
            ,
            cost_params,
        ).fetchone()

    discounted_total = float(result[0]) if result else 0.0
    commitment_fees = get_commitment_fees(conn, service)
    return discounted_total + commitment_fees


def get_commitment_fees(
    conn: duckdb.DuckDBPyConnection, service: str | None = None
) -> float:
    """Calculate total commitment shortfall fees."""
    breakdown = _calculate_commitment_breakdown_decimal(conn, service)
    total_fees = sum(
        (item.get("fee") or Decimal("0")) for item in breakdown
    )
    if breakdown:
        logger.info(
            "commitment_fees_total=%s commitment_count=%s",
            total_fees,
            len(breakdown),
        )
    return float(total_fees)


def get_commitment_fee_breakdown(
    conn: duckdb.DuckDBPyConnection, service: str | None = None
) -> list[CommitmentFeeBreakdownItem]:
    """Return commitment fee details per commitment rule."""
    breakdown_decimal = _calculate_commitment_breakdown_decimal(conn, service)
    breakdown: list[CommitmentFeeBreakdownItem] = []
    for item in breakdown_decimal:
        serialized: CommitmentFeeBreakdownItem = {
            "commitment_id": item["commitment_id"],
            "name": item["name"],
            "commitment_type": item["commitment_type"],
            "service_codes": item["service_codes"],
            "instance_type_families": item["instance_type_families"],
            "operating_systems": item["operating_systems"],
            "regions": item["regions"],
        }
        for key in _NUMERIC_KEYS:
            if key in item:
                serialized[key] = _decimal_to_float(item[key])
        breakdown.append(serialized)
    return breakdown


def get_blended_discount_rate(conn: duckdb.DuckDBPyConnection) -> float:
    """
    Calculate the blended discount rate across all usage.

    Formula: 1 - (total_discounted / total_undiscounted)
    (total_discounted includes commitment fees)

    Example from challenge:
    - $20 with 30% discount + $40 undiscounted
    - Discounted total: 20*0.7 + 40 = $54
    - Undiscounted total: 20 + 40 = $60
    - Blended rate: 1 - 54/60 = 0.10 (10%)
    """
    cost_expr, cost_params = _build_cost_expression()

    result = conn.execute(
        f"""
        SELECT 
            COALESCE(SUM(line_item_unblended_cost), 0) as undiscounted,
            COALESCE(SUM({cost_expr}), 0) as discounted
        FROM cur_data
    """,
        cost_params,
    ).fetchone()

    if result:
        undiscounted, discounted = float(result[0]), float(result[1])
        discounted += get_commitment_fees(conn)
        if undiscounted > 0:
            return 1 - (discounted / undiscounted)

    return 0.0


def get_filter_options(conn: duckdb.DuckDBPyConnection) -> dict[str, list[str]]:
    """Get all available values for each filter dimension."""
    options = {}

    # Service codes
    result = conn.execute(
        """
        SELECT DISTINCT product_servicecode
        FROM cur_data
        WHERE product_servicecode IS NOT NULL
        ORDER BY product_servicecode
    """
    ).fetchall()
    options["service_codes"] = [row[0] for row in result]

    # Instance type families
    result = conn.execute(
        """
        SELECT DISTINCT product_instance_type_family
        FROM cur_data
        WHERE product_instance_type_family IS NOT NULL 
          AND product_instance_type_family != ''
        ORDER BY product_instance_type_family
    """
    ).fetchall()
    options["instance_type_families"] = [row[0] for row in result]

    # Operating systems
    result = conn.execute(
        """
        SELECT DISTINCT product_operating_system
        FROM cur_data
        WHERE product_operating_system IS NOT NULL
          AND product_operating_system != ''
        ORDER BY product_operating_system
    """
    ).fetchall()
    options["operating_systems"] = [row[0] for row in result]

    # Regions
    result = conn.execute(
        """
        SELECT DISTINCT product_region
        FROM cur_data
        WHERE product_region IS NOT NULL
        ORDER BY product_region
    """
    ).fetchall()
    options["regions"] = [row[0] for row in result]

    return options
