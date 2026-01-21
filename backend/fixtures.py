"""
Fixture loader for discounts, rates, and commitments.

Usage:
    uv run python -m backend.fixtures

This will clear existing discounts, rates, and commitments, then load them from
discounts.json.
"""

import json
import logging
from pathlib import Path

from .pg_database import (
    init_schema,
    clear_all_data,
    create_discount,
    create_rate,
    create_commitment,
    close_pool,
)


# Path to the discounts config file
DISCOUNTS_FILE = Path(__file__).parent.parent / "discounts.json"


def load_fixtures(logger: logging.Logger | None = None) -> None:
    """Load discounts, rates, and commitments from JSON file into PostgreSQL."""
    logger = logger or logging.getLogger(__name__)

    logger.info("loading fixtures from %s", DISCOUNTS_FILE)

    # Read JSON file
    with open(DISCOUNTS_FILE) as f:
        data = json.load(f)
    
    discounts = data.get("discounts", [])
    rates = data.get("rates", [])
    commitments = data.get("commitments", [])
    
    # Initialize schema if needed
    logger.info("initializing database schema")
    init_schema()
    
    # Clear existing data
    logger.info("clearing existing data")
    clear_all_data()
    
    # Load discounts
    logger.info("loading %s discounts", len(discounts))
    for discount in discounts:
        create_discount(
            name=discount["name"],
            discount_percentage=discount["discount_percentage"],
            service_codes=discount.get("service_codes", []),
            instance_type_families=discount.get("instance_type_families", []),
            operating_systems=discount.get("operating_systems", []),
            regions=discount.get("regions", []),
        )
        logger.info("loaded discount name=%s", discount["name"])
    
    # Load rates
    logger.info("loading %s rates", len(rates))
    for rate in rates:
        create_rate(
            name=rate["name"],
            rate_per_unit=rate["rate_per_unit"],
            service_codes=rate.get("service_codes", []),
            instance_type_families=rate.get("instance_type_families", []),
            operating_systems=rate.get("operating_systems", []),
            regions=rate.get("regions", []),
        )
        logger.info("loaded rate name=%s", rate["name"])

    # Load commitments
    logger.info("loading %s commitments", len(commitments))
    for commitment in commitments:
        create_commitment(
            name=commitment["name"],
            commitment_type=commitment["commitment_type"],
            commitment_amount=commitment["commitment_amount"],
            service_codes=commitment.get("service_codes", []),
            instance_type_families=commitment.get("instance_type_families", []),
            operating_systems=commitment.get("operating_systems", []),
            regions=commitment.get("regions", []),
        )
        logger.info("loaded commitment name=%s", commitment["name"])
    
    logger.info("fixtures loaded successfully")
    logger.info("total_discounts=%s", len(discounts))
    logger.info("total_rates=%s", len(rates))
    logger.info("total_commitments=%s", len(commitments))


if __name__ == "__main__":
    try:
        logging.basicConfig(level=logging.INFO)
        load_fixtures()
    finally:
        close_pool()

