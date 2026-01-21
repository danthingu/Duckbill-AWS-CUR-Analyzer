"""PostgreSQL connection and CRUD operations for discounts and rates."""

import os
from collections.abc import Iterator
from typing import TypedDict
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool


# Database URL from environment or default
DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/aws_cur"
)

# Global connection pool
_pool: ConnectionPool | None = None


class Discount(TypedDict):
    """Type definition for a discount rule."""

    id: int
    name: str
    discount_percentage: float
    service_codes: list[str]
    instance_type_families: list[str]
    operating_systems: list[str]
    regions: list[str]


class Rate(TypedDict):
    """Type definition for a rate rule."""

    id: int
    name: str
    rate_per_unit: float
    service_codes: list[str]
    instance_type_families: list[str]
    operating_systems: list[str]
    regions: list[str]


class Commitment(TypedDict):
    """Type definition for a commitment rule."""

    id: int
    name: str
    commitment_type: str
    commitment_amount: float
    service_codes: list[str]
    instance_type_families: list[str]
    operating_systems: list[str]
    regions: list[str]


def get_pool() -> ConnectionPool:
    """Get or create the connection pool."""
    global _pool
    if _pool is None:
        _pool = ConnectionPool(DATABASE_URL, min_size=1, max_size=10)
    return _pool


def close_pool() -> None:
    """Close the connection pool."""
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


@contextmanager
def get_connection() -> Iterator[psycopg.Connection]:
    """Get a connection from the pool."""
    # Contextmanager yields a connection, so typing uses Iterator for the yield type.
    pool = get_pool()
    with pool.connection() as conn:
        yield conn


def init_schema() -> None:
    """Initialize the database schema."""
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS discounts (
                id SERIAL PRIMARY KEY,
                name VARCHAR(255) NOT NULL,
                discount_percentage DECIMAL(5,4) NOT NULL,
                service_codes TEXT[] DEFAULT '{}',
                instance_type_families TEXT[] DEFAULT '{}',
                operating_systems TEXT[] DEFAULT '{}',
                regions TEXT[] DEFAULT '{}'
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS rates (
                id SERIAL PRIMARY KEY,
                name VARCHAR(255) NOT NULL,
                rate_per_unit DECIMAL(10,4) NOT NULL,
                service_codes TEXT[] DEFAULT '{}',
                instance_type_families TEXT[] DEFAULT '{}',
                operating_systems TEXT[] DEFAULT '{}',
                regions TEXT[] DEFAULT '{}'
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS commitments (
                id SERIAL PRIMARY KEY,
                name VARCHAR(255) NOT NULL,
                commitment_type VARCHAR(16) NOT NULL,
                commitment_amount DECIMAL(12,4) NOT NULL,
                service_codes TEXT[] DEFAULT '{}',
                instance_type_families TEXT[] DEFAULT '{}',
                operating_systems TEXT[] DEFAULT '{}',
                regions TEXT[] DEFAULT '{}'
            )
        """)
        conn.commit()


# -------------------- Discount CRUD --------------------


def get_all_discounts() -> list[Discount]:
    """Get all discount rules."""
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute("SELECT * FROM discounts ORDER BY id")
            rows = cur.fetchall()
            return [
                Discount(
                    id=row["id"],
                    name=row["name"],
                    discount_percentage=float(row["discount_percentage"]),
                    service_codes=row["service_codes"] or [],
                    instance_type_families=row["instance_type_families"] or [],
                    operating_systems=row["operating_systems"] or [],
                    regions=row["regions"] or [],
                )
                for row in rows
            ]


def get_discount(discount_id: int) -> Discount | None:
    """Get a single discount by ID."""
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute("SELECT * FROM discounts WHERE id = %s", (discount_id,))
            row = cur.fetchone()
            if row is None:
                return None
            return Discount(
                id=row["id"],
                name=row["name"],
                discount_percentage=float(row["discount_percentage"]),
                service_codes=row["service_codes"] or [],
                instance_type_families=row["instance_type_families"] or [],
                operating_systems=row["operating_systems"] or [],
                regions=row["regions"] or [],
            )


def create_discount(
    name: str,
    discount_percentage: float,
    service_codes: list[str] | None = None,
    instance_type_families: list[str] | None = None,
    operating_systems: list[str] | None = None,
    regions: list[str] | None = None,
) -> Discount:
    """Create a new discount rule."""
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                INSERT INTO discounts 
                    (name, discount_percentage, service_codes, instance_type_families, operating_systems, regions)
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING *
                """,
                (
                    name,
                    discount_percentage,
                    service_codes or [],
                    instance_type_families or [],
                    operating_systems or [],
                    regions or [],
                ),
            )
            row = cur.fetchone()
            conn.commit()
            return Discount(
                id=row["id"],
                name=row["name"],
                discount_percentage=float(row["discount_percentage"]),
                service_codes=row["service_codes"] or [],
                instance_type_families=row["instance_type_families"] or [],
                operating_systems=row["operating_systems"] or [],
                regions=row["regions"] or [],
            )


def update_discount(
    discount_id: int,
    name: str,
    discount_percentage: float,
    service_codes: list[str] | None = None,
    instance_type_families: list[str] | None = None,
    operating_systems: list[str] | None = None,
    regions: list[str] | None = None,
) -> Discount | None:
    """Update an existing discount rule."""
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                UPDATE discounts 
                SET name = %s, discount_percentage = %s, service_codes = %s,
                    instance_type_families = %s, operating_systems = %s, regions = %s
                WHERE id = %s
                RETURNING *
                """,
                (
                    name,
                    discount_percentage,
                    service_codes or [],
                    instance_type_families or [],
                    operating_systems or [],
                    regions or [],
                    discount_id,
                ),
            )
            row = cur.fetchone()
            conn.commit()
            if row is None:
                return None
            return Discount(
                id=row["id"],
                name=row["name"],
                discount_percentage=float(row["discount_percentage"]),
                service_codes=row["service_codes"] or [],
                instance_type_families=row["instance_type_families"] or [],
                operating_systems=row["operating_systems"] or [],
                regions=row["regions"] or [],
            )


def delete_discount(discount_id: int) -> bool:
    """Delete a discount rule. Returns True if deleted, False if not found."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM discounts WHERE id = %s RETURNING id", (discount_id,))
            deleted = cur.fetchone() is not None
            conn.commit()
            return deleted


# -------------------- Rate CRUD --------------------


def get_all_rates() -> list[Rate]:
    """Get all rate rules."""
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute("SELECT * FROM rates ORDER BY id")
            rows = cur.fetchall()
            return [
                Rate(
                    id=row["id"],
                    name=row["name"],
                    rate_per_unit=float(row["rate_per_unit"]),
                    service_codes=row["service_codes"] or [],
                    instance_type_families=row["instance_type_families"] or [],
                    operating_systems=row["operating_systems"] or [],
                    regions=row["regions"] or [],
                )
                for row in rows
            ]


def get_rate(rate_id: int) -> Rate | None:
    """Get a single rate by ID."""
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute("SELECT * FROM rates WHERE id = %s", (rate_id,))
            row = cur.fetchone()
            if row is None:
                return None
            return Rate(
                id=row["id"],
                name=row["name"],
                rate_per_unit=float(row["rate_per_unit"]),
                service_codes=row["service_codes"] or [],
                instance_type_families=row["instance_type_families"] or [],
                operating_systems=row["operating_systems"] or [],
                regions=row["regions"] or [],
            )


def create_rate(
    name: str,
    rate_per_unit: float,
    service_codes: list[str] | None = None,
    instance_type_families: list[str] | None = None,
    operating_systems: list[str] | None = None,
    regions: list[str] | None = None,
) -> Rate:
    """Create a new rate rule."""
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                INSERT INTO rates 
                    (name, rate_per_unit, service_codes, instance_type_families, operating_systems, regions)
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING *
                """,
                (
                    name,
                    rate_per_unit,
                    service_codes or [],
                    instance_type_families or [],
                    operating_systems or [],
                    regions or [],
                ),
            )
            row = cur.fetchone()
            conn.commit()
            return Rate(
                id=row["id"],
                name=row["name"],
                rate_per_unit=float(row["rate_per_unit"]),
                service_codes=row["service_codes"] or [],
                instance_type_families=row["instance_type_families"] or [],
                operating_systems=row["operating_systems"] or [],
                regions=row["regions"] or [],
            )


def update_rate(
    rate_id: int,
    name: str,
    rate_per_unit: float,
    service_codes: list[str] | None = None,
    instance_type_families: list[str] | None = None,
    operating_systems: list[str] | None = None,
    regions: list[str] | None = None,
) -> Rate | None:
    """Update an existing rate rule."""
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                UPDATE rates 
                SET name = %s, rate_per_unit = %s, service_codes = %s,
                    instance_type_families = %s, operating_systems = %s, regions = %s
                WHERE id = %s
                RETURNING *
                """,
                (
                    name,
                    rate_per_unit,
                    service_codes or [],
                    instance_type_families or [],
                    operating_systems or [],
                    regions or [],
                    rate_id,
                ),
            )
            row = cur.fetchone()
            conn.commit()
            if row is None:
                return None
            return Rate(
                id=row["id"],
                name=row["name"],
                rate_per_unit=float(row["rate_per_unit"]),
                service_codes=row["service_codes"] or [],
                instance_type_families=row["instance_type_families"] or [],
                operating_systems=row["operating_systems"] or [],
                regions=row["regions"] or [],
            )


def delete_rate(rate_id: int) -> bool:
    """Delete a rate rule. Returns True if deleted, False if not found."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM rates WHERE id = %s RETURNING id", (rate_id,))
            deleted = cur.fetchone() is not None
            conn.commit()
            return deleted


# -------------------- Commitment CRUD --------------------


def get_all_commitments() -> list[Commitment]:
    """Get all commitment rules."""
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute("SELECT * FROM commitments ORDER BY id")
            rows = cur.fetchall()
            return [
                Commitment(
                    id=row["id"],
                    name=row["name"],
                    commitment_type=row["commitment_type"],
                    commitment_amount=float(row["commitment_amount"]),
                    service_codes=row["service_codes"] or [],
                    instance_type_families=row["instance_type_families"] or [],
                    operating_systems=row["operating_systems"] or [],
                    regions=row["regions"] or [],
                )
                for row in rows
            ]


def get_commitment(commitment_id: int) -> Commitment | None:
    """Get a single commitment by ID."""
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute("SELECT * FROM commitments WHERE id = %s", (commitment_id,))
            row = cur.fetchone()
            if row is None:
                return None
            return Commitment(
                id=row["id"],
                name=row["name"],
                commitment_type=row["commitment_type"],
                commitment_amount=float(row["commitment_amount"]),
                service_codes=row["service_codes"] or [],
                instance_type_families=row["instance_type_families"] or [],
                operating_systems=row["operating_systems"] or [],
                regions=row["regions"] or [],
            )


def create_commitment(
    name: str,
    commitment_type: str,
    commitment_amount: float,
    service_codes: list[str] | None = None,
    instance_type_families: list[str] | None = None,
    operating_systems: list[str] | None = None,
    regions: list[str] | None = None,
) -> Commitment:
    """Create a new commitment rule."""
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                INSERT INTO commitments 
                    (name, commitment_type, commitment_amount, service_codes, instance_type_families, operating_systems, regions)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING *
                """,
                (
                    name,
                    commitment_type,
                    commitment_amount,
                    service_codes or [],
                    instance_type_families or [],
                    operating_systems or [],
                    regions or [],
                ),
            )
            row = cur.fetchone()
            conn.commit()
            return Commitment(
                id=row["id"],
                name=row["name"],
                commitment_type=row["commitment_type"],
                commitment_amount=float(row["commitment_amount"]),
                service_codes=row["service_codes"] or [],
                instance_type_families=row["instance_type_families"] or [],
                operating_systems=row["operating_systems"] or [],
                regions=row["regions"] or [],
            )


def update_commitment(
    commitment_id: int,
    name: str,
    commitment_type: str,
    commitment_amount: float,
    service_codes: list[str] | None = None,
    instance_type_families: list[str] | None = None,
    operating_systems: list[str] | None = None,
    regions: list[str] | None = None,
) -> Commitment | None:
    """Update an existing commitment rule."""
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                UPDATE commitments 
                SET name = %s, commitment_type = %s, commitment_amount = %s,
                    service_codes = %s, instance_type_families = %s,
                    operating_systems = %s, regions = %s
                WHERE id = %s
                RETURNING *
                """,
                (
                    name,
                    commitment_type,
                    commitment_amount,
                    service_codes or [],
                    instance_type_families or [],
                    operating_systems or [],
                    regions or [],
                    commitment_id,
                ),
            )
            row = cur.fetchone()
            conn.commit()
            if row is None:
                return None
            return Commitment(
                id=row["id"],
                name=row["name"],
                commitment_type=row["commitment_type"],
                commitment_amount=float(row["commitment_amount"]),
                service_codes=row["service_codes"] or [],
                instance_type_families=row["instance_type_families"] or [],
                operating_systems=row["operating_systems"] or [],
                regions=row["regions"] or [],
            )


def delete_commitment(commitment_id: int) -> bool:
    """Delete a commitment rule. Returns True if deleted, False if not found."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM commitments WHERE id = %s RETURNING id", (commitment_id,)
            )
            deleted = cur.fetchone() is not None
            conn.commit()
            return deleted


def clear_all_data() -> None:
    """Clear all discounts, rates, and commitments. Used for fixture loading."""
    with get_connection() as conn:
        conn.execute("DELETE FROM discounts")
        conn.execute("DELETE FROM rates")
        conn.execute("DELETE FROM commitments")
        conn.commit()
