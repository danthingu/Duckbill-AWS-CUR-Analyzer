"""DuckDB connection and data loading for AWS CUR analysis."""

import duckdb
from pathlib import Path

# Path to the parquet file
PARQUET_FILE = Path(__file__).parent.parent / "Oct2018-WorkshopCUR-00001.snappy.parquet"

# Global connection
_connection: duckdb.DuckDBPyConnection | None = None


def get_connection() -> duckdb.DuckDBPyConnection:
    """Get or create the DuckDB connection."""
    global _connection
    if _connection is None:
        _connection = duckdb.connect(":memory:")
        _load_data(_connection)
    return _connection


def _load_data(conn: duckdb.DuckDBPyConnection) -> None:
    """Load parquet data into DuckDB, filtering to Usage line items only."""
    conn.execute(f"""
        CREATE TABLE cur_data AS
        SELECT *
        FROM read_parquet('{PARQUET_FILE}')
        WHERE line_item_line_item_type = 'Usage'
    """)
    
    # Create index on product_servicecode for faster queries
    conn.execute("""
        CREATE INDEX idx_servicecode ON cur_data(product_servicecode)
    """)


def close_connection() -> None:
    """Close the database connection."""
    global _connection
    if _connection is not None:
        _connection.close()
        _connection = None


