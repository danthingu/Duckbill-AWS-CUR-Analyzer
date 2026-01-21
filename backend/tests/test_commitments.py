import sys
from pathlib import Path
from typing import TypeAlias

import duckdb
import pytest

# Ensure repo root is on sys.path for local test runs.
sys.path.append(str(Path(__file__).resolve().parents[2]))

from backend import queries

# The alias documents the cur_data row shape used in tests for readability.
CurRow: TypeAlias = tuple[str, str, str, str, float, float]


def _setup_cur_data(conn: duckdb.DuckDBPyConnection, rows: list[CurRow]) -> None:
    """Create and populate the cur_data table for test fixtures."""
    conn.execute(
        """
        CREATE TABLE cur_data (
            product_servicecode TEXT,
            product_instance_type_family TEXT,
            product_operating_system TEXT,
            product_region TEXT,
            line_item_unblended_cost DOUBLE,
            line_item_usage_amount DOUBLE
        )
    """
    )
    conn.executemany(
        """
        INSERT INTO cur_data (
            product_servicecode,
            product_instance_type_family,
            product_operating_system,
            product_region,
            line_item_unblended_cost,
            line_item_usage_amount
        ) VALUES (?, ?, ?, ?, ?, ?)
    """,
        rows,
    )


def test_spend_commitment_shortfall_adds_fee(monkeypatch: pytest.MonkeyPatch) -> None:
    """Apply a spend commitment and assert the shortfall fee is added."""
    conn = duckdb.connect()
    _setup_cur_data(
        conn,
        [
            ("AmazonEC2", "m5", "Linux", "us-east-1", 30.0, 10.0),
            ("AmazonEC2", "m5", "Linux", "us-east-1", 20.0, 5.0),
        ],
    )

    monkeypatch.setattr(queries, "load_discounts", lambda: [])
    monkeypatch.setattr(queries, "load_rates", lambda: [])
    monkeypatch.setattr(
        queries,
        "load_commitments",
        lambda: [
            {
                "id": 1,
                "name": "EC2 Linux spend",
                "commitment_type": "spend",
                "commitment_amount": 100.0,
                "service_codes": ["AmazonEC2"],
                "instance_type_families": [],
                "operating_systems": ["Linux"],
                "regions": [],
            }
        ],
    )

    discounted_cost = queries.get_discounted_cost(conn)
    assert discounted_cost == pytest.approx(100.0)


def test_usage_commitment_shortfall_uses_average_rate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Apply a usage commitment and assert the weighted average rate is used."""
    conn = duckdb.connect()
    _setup_cur_data(
        conn,
        [
            ("AmazonS3", "", "", "us-east-1", 40.0, 20.0),
            ("AmazonS3", "", "", "us-east-1", 60.0, 30.0),
        ],
    )

    monkeypatch.setattr(queries, "load_discounts", lambda: [])
    monkeypatch.setattr(queries, "load_rates", lambda: [])
    monkeypatch.setattr(
        queries,
        "load_commitments",
        lambda: [
            {
                "id": 2,
                "name": "S3 storage usage",
                "commitment_type": "usage",
                "commitment_amount": 100.0,
                "service_codes": ["AmazonS3"],
                "instance_type_families": [],
                "operating_systems": [],
                "regions": ["us-east-1"],
            }
        ],
    )

    commitment_fees = queries.get_commitment_fees(conn)
    assert commitment_fees == pytest.approx(100.0)
    assert queries.get_discounted_cost(conn) == pytest.approx(200.0)


def test_commitment_fee_zero_when_threshold_met(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Return zero fee when actual spend meets or exceeds the commitment."""
    conn = duckdb.connect()
    _setup_cur_data(
        conn,
        [
            ("AWSGlue", "", "", "us-east-1", 75.0, 25.0),
        ],
    )

    monkeypatch.setattr(queries, "load_discounts", lambda: [])
    monkeypatch.setattr(queries, "load_rates", lambda: [])
    monkeypatch.setattr(
        queries,
        "load_commitments",
        lambda: [
            {
                "id": 3,
                "name": "Glue spend",
                "commitment_type": "spend",
                "commitment_amount": 50.0,
                "service_codes": ["AWSGlue"],
                "instance_type_families": [],
                "operating_systems": [],
                "regions": [],
            }
        ],
    )

    assert queries.get_commitment_fees(conn) == pytest.approx(0.0)


def test_usage_commitment_zero_usage_fee_zero(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Return zero fee for usage commitments when there is no usage."""
    conn = duckdb.connect()
    _setup_cur_data(
        conn,
        [
            ("AmazonS3", "", "", "us-east-1", 0.0, 0.0),
        ],
    )

    monkeypatch.setattr(queries, "load_discounts", lambda: [])
    monkeypatch.setattr(queries, "load_rates", lambda: [])
    monkeypatch.setattr(
        queries,
        "load_commitments",
        lambda: [
            {
                "id": 4,
                "name": "S3 usage",
                "commitment_type": "usage",
                "commitment_amount": 10.0,
                "service_codes": ["AmazonS3"],
                "instance_type_families": [],
                "operating_systems": [],
                "regions": [],
            }
        ],
    )

    assert queries.get_commitment_fees(conn) == pytest.approx(0.0)


def test_multiple_commitments_same_scope_sum_fees(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sum fees when multiple commitments target the same scope."""
    conn = duckdb.connect()
    _setup_cur_data(
        conn,
        [
            ("AmazonEC2", "", "", "us-east-1", 50.0, 10.0),
        ],
    )

    monkeypatch.setattr(queries, "load_discounts", lambda: [])
    monkeypatch.setattr(queries, "load_rates", lambda: [])
    monkeypatch.setattr(
        queries,
        "load_commitments",
        lambda: [
            {
                "id": 5,
                "name": "EC2 spend 60",
                "commitment_type": "spend",
                "commitment_amount": 60.0,
                "service_codes": ["AmazonEC2"],
                "instance_type_families": [],
                "operating_systems": [],
                "regions": [],
            },
            {
                "id": 6,
                "name": "EC2 spend 80",
                "commitment_type": "spend",
                "commitment_amount": 80.0,
                "service_codes": ["AmazonEC2"],
                "instance_type_families": [],
                "operating_systems": [],
                "regions": [],
            },
        ],
    )

    assert queries.get_commitment_fees(conn) == pytest.approx(40.0)


def test_service_filtered_costs_apply_matching_commitments(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Apply commitment fees only within the requested service filter."""
    conn = duckdb.connect()
    _setup_cur_data(
        conn,
        [
            ("AmazonS3", "", "", "us-east-1", 10.0, 5.0),
            ("AmazonEC2", "", "", "us-east-1", 40.0, 10.0),
        ],
    )

    monkeypatch.setattr(queries, "load_discounts", lambda: [])
    monkeypatch.setattr(queries, "load_rates", lambda: [])
    monkeypatch.setattr(
        queries,
        "load_commitments",
        lambda: [
            {
                "id": 7,
                "name": "S3 spend",
                "commitment_type": "spend",
                "commitment_amount": 20.0,
                "service_codes": ["AmazonS3"],
                "instance_type_families": [],
                "operating_systems": [],
                "regions": [],
            },
            {
                "id": 8,
                "name": "EC2 spend",
                "commitment_type": "spend",
                "commitment_amount": 100.0,
                "service_codes": ["AmazonEC2"],
                "instance_type_families": [],
                "operating_systems": [],
                "regions": [],
            },
        ],
    )

    assert queries.get_discounted_cost(conn, service="AmazonS3") == pytest.approx(20.0)


def test_overlapping_discount_rate_rules_use_lowest_cost_for_usage_average(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Use the lowest effective cost for usage average rate calculations."""
    conn = duckdb.connect()
    _setup_cur_data(
        conn,
        [
            ("AmazonS3", "", "", "us-east-1", 100.0, 10.0),
        ],
    )

    monkeypatch.setattr(
        queries,
        "load_discounts",
        lambda: [
            {
                "id": 9,
                "name": "S3 50% off",
                "discount_percentage": 0.5,
                "service_codes": ["AmazonS3"],
                "instance_type_families": [],
                "operating_systems": [],
                "regions": [],
            }
        ],
    )
    monkeypatch.setattr(
        queries,
        "load_rates",
        lambda: [
            {
                "id": 10,
                "name": "S3 flat rate",
                "rate_per_unit": 3.0,
                "service_codes": ["AmazonS3"],
                "instance_type_families": [],
                "operating_systems": [],
                "regions": [],
            }
        ],
    )
    monkeypatch.setattr(
        queries,
        "load_commitments",
        lambda: [
            {
                "id": 11,
                "name": "S3 usage 20",
                "commitment_type": "usage",
                "commitment_amount": 20.0,
                "service_codes": ["AmazonS3"],
                "instance_type_families": [],
                "operating_systems": [],
                "regions": [],
            }
        ],
    )

    breakdown = queries.get_commitment_fee_breakdown(conn)
    assert breakdown[0]["average_rate"] == pytest.approx(3.0)
    assert queries.get_discounted_cost(conn) == pytest.approx(60.0)


def test_injection_payload_does_not_bypass_rule_matching(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Treat injection payloads as literals instead of query logic."""
    conn = duckdb.connect()
    _setup_cur_data(
        conn,
        [
            ("AmazonS3", "", "", "us-east-1", 100.0, 10.0),
            ("AmazonEC2", "", "", "us-east-1", 50.0, 5.0),
        ],
    )

    # Before parameterization, this payload could turn the filter into "OR 1=1".
    injection_value = "AmazonS3' OR 1=1 --"

    monkeypatch.setattr(
        queries,
        "load_discounts",
        lambda: [
            {
                "id": 12,
                "name": "Injected discount",
                "discount_percentage": 1.0,
                "service_codes": [injection_value],
                "instance_type_families": [],
                "operating_systems": [],
                "regions": [],
            }
        ],
    )
    monkeypatch.setattr(queries, "load_rates", lambda: [])
    monkeypatch.setattr(queries, "load_commitments", lambda: [])

    undiscounted = queries.get_undiscounted_cost(conn)
    discounted = queries.get_discounted_cost(conn)
    assert discounted == pytest.approx(undiscounted)
