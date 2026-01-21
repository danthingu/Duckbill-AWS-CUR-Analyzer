"""FastAPI application for AWS CUR cost analysis."""

from contextlib import asynccontextmanager
from collections.abc import AsyncGenerator
from fastapi import FastAPI, Query, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pathlib import Path
from pydantic import BaseModel
from typing import Literal

from .database import get_connection, close_connection
from .queries import (
    get_all_services,
    get_undiscounted_cost,
    get_discounted_cost,
    get_blended_discount_rate,
    get_discounts,
    get_rates,
    get_commitments,
    get_commitment_fee_breakdown,
    get_filter_options,
)
from .pg_database import (
    init_schema,
    close_pool,
    create_discount,
    update_discount,
    delete_discount,
    get_discount,
    create_rate,
    update_rate,
    delete_rate,
    get_rate,
    create_commitment,
    update_commitment,
    delete_commitment,
    get_commitment,
)


# Pydantic models for request bodies
class DiscountCreate(BaseModel):
    name: str
    discount_percentage: float
    service_codes: list[str] = []
    instance_type_families: list[str] = []
    operating_systems: list[str] = []
    regions: list[str] = []


class RateCreate(BaseModel):
    name: str
    rate_per_unit: float
    service_codes: list[str] = []
    instance_type_families: list[str] = []
    operating_systems: list[str] = []
    regions: list[str] = []


class CommitmentCreate(BaseModel):
    name: str
    commitment_type: Literal["spend", "usage"]
    commitment_amount: float
    service_codes: list[str] = []
    instance_type_families: list[str] = []
    operating_systems: list[str] = []
    regions: list[str] = []


def _validate_discount_payload(discount: DiscountCreate) -> None:
    """Validate discount payload bounds for discount creation and updates."""
    if discount.discount_percentage < 0 or discount.discount_percentage > 1:
        raise HTTPException(
            status_code=422,
            detail="discount_percentage must be between 0 and 1",
        )


def _validate_rate_payload(rate: RateCreate) -> None:
    """Validate rate payload bounds for rate creation and updates."""
    if rate.rate_per_unit < 0:
        raise HTTPException(
            status_code=422,
            detail="rate_per_unit must be greater than or equal to 0",
        )


def _validate_commitment_payload(commitment: CommitmentCreate) -> None:
    """Validate commitment payload bounds for commitment creation and updates."""
    if commitment.commitment_amount < 0:
        raise HTTPException(
            status_code=422,
            detail="commitment_amount must be greater than or equal to 0",
        )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Manage application lifecycle - load data on startup, cleanup on shutdown."""
    # Startup: initialize database connections and schema
    get_connection()  # DuckDB
    init_schema()  # PostgreSQL
    yield
    # Shutdown: close connections
    close_connection()  # DuckDB
    close_pool()  # PostgreSQL


app = FastAPI(
    title="AWS CUR Cost Analysis API",
    description="API for analyzing AWS Cost & Usage Report data with contracted discounts",
    version="1.0.0",
    lifespan=lifespan,
)

# Serve frontend static files
frontend_path = Path(__file__).parent.parent / "frontend"
app.mount("/static", StaticFiles(directory=frontend_path), name="static")


@app.get("/")
async def root():
    """Serve the frontend dashboard."""
    return FileResponse(frontend_path / "index.html")


@app.get("/api/services")
async def list_services() -> dict:
    """Get all available AWS service codes."""
    conn = get_connection()
    services = get_all_services(conn)
    return {"services": services}


@app.get("/api/discounts")
async def list_discounts() -> dict:
    """Get the configured discount and rate rules."""
    discounts = get_discounts()
    rates = get_rates()
    commitments = get_commitments()
    return {"discounts": discounts, "rates": rates, "commitments": commitments}


@app.get("/api/commitments")
async def list_commitments() -> dict:
    """Get the configured commitment rules."""
    commitments = get_commitments()
    return {"commitments": commitments}


@app.get("/api/commitments/{commitment_id}")
async def get_commitment_endpoint(commitment_id: int) -> dict:
    """Get a commitment rule by ID."""
    commitment = get_commitment(commitment_id)
    if commitment is None:
        raise HTTPException(
            status_code=404, detail=f"Commitment {commitment_id} not found"
        )
    return commitment


@app.get("/api/commitments/fees")
async def list_commitment_fees(
    service: str | None = Query(None, description="AWS service code (e.g., AmazonS3)")
) -> dict:
    """Get commitment fee breakdowns for the current period."""
    conn = get_connection()

    if service:
        services = get_all_services(conn)
        if service not in services:
            raise HTTPException(
                status_code=404, detail=f"Service '{service}' not found"
            )

    breakdown = get_commitment_fee_breakdown(conn, service)
    total_fee = sum(item["fee"] for item in breakdown)
    return {"service": service, "total_fee": round(total_fee, 2), "breakdown": breakdown}


@app.get("/api/filter-options")
async def list_filter_options() -> dict:
    """Get available values for each filter dimension."""
    conn = get_connection()
    options = get_filter_options(conn)
    return options


@app.get("/api/costs/undiscounted")
async def undiscounted_cost(
    service: str | None = Query(None, description="AWS service code (e.g., AmazonS3)")
) -> dict:
    """
    Get total undiscounted cost.

    If service is provided, returns cost for that service only.
    Otherwise returns total cost across all services.
    """
    conn = get_connection()

    # Validate service if provided
    if service:
        services = get_all_services(conn)
        if service not in services:
            raise HTTPException(
                status_code=404, detail=f"Service '{service}' not found"
            )

    cost = get_undiscounted_cost(conn, service)
    return {
        "service": service,
        "undiscounted_cost": round(cost, 2),
    }


@app.get("/api/costs/discounted")
async def discounted_cost(
    service: str | None = Query(None, description="AWS service code (e.g., AmazonS3)")
) -> dict:
    """
    Get total discounted cost after applying contracted discounts.

    If service is provided, returns cost for that service only.
    Otherwise returns total cost across all services.
    """
    conn = get_connection()

    # Validate service if provided
    if service:
        services = get_all_services(conn)
        if service not in services:
            raise HTTPException(
                status_code=404, detail=f"Service '{service}' not found"
            )

    cost = get_discounted_cost(conn, service)

    return {
        "service": service,
        "discounted_cost": round(cost, 2),
    }


@app.get("/api/costs/blended-rate")
async def blended_rate() -> dict:
    """
    Get the blended discount rate across all usage.

    This is calculated as: 1 - (total_discounted / total_undiscounted)

    Example: If you have $20 with 30% discount and $40 undiscounted:
    - Total with discounts: 20*0.7 + 40 = $54
    - Total without discounts: 20 + 40 = $60
    - Blended rate: 1 - 54/60 = 10%
    """
    conn = get_connection()
    rate = get_blended_discount_rate(conn)

    # Also get the totals for reference
    undiscounted = get_undiscounted_cost(conn)
    discounted = get_discounted_cost(conn)

    return {
        "blended_discount_rate": round(rate, 4),
        "blended_discount_percentage": f"{rate * 100:.2f}%",
        "total_undiscounted": round(undiscounted, 2),
        "total_discounted": round(discounted, 2),
        "total_savings": round(undiscounted - discounted, 2),
    }


# -------------------- Discount CRUD Endpoints --------------------


@app.post("/api/discounts")
async def create_discount_endpoint(discount: DiscountCreate) -> dict:
    """Create a new discount rule."""
    _validate_discount_payload(discount)
    created = create_discount(
        name=discount.name,
        discount_percentage=discount.discount_percentage,
        service_codes=discount.service_codes,
        instance_type_families=discount.instance_type_families,
        operating_systems=discount.operating_systems,
        regions=discount.regions,
    )
    return created


@app.put("/api/discounts/{discount_id}")
async def update_discount_endpoint(discount_id: int, discount: DiscountCreate) -> dict:
    """Update an existing discount rule."""
    _validate_discount_payload(discount)
    updated = update_discount(
        discount_id=discount_id,
        name=discount.name,
        discount_percentage=discount.discount_percentage,
        service_codes=discount.service_codes,
        instance_type_families=discount.instance_type_families,
        operating_systems=discount.operating_systems,
        regions=discount.regions,
    )
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Discount {discount_id} not found")
    return updated


@app.delete("/api/discounts/{discount_id}")
async def delete_discount_endpoint(discount_id: int) -> dict:
    """Delete a discount rule."""
    deleted = delete_discount(discount_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Discount {discount_id} not found")
    return {"message": f"Discount {discount_id} deleted"}


# -------------------- Rate CRUD Endpoints --------------------


@app.post("/api/rates")
async def create_rate_endpoint(rate: RateCreate) -> dict:
    """Create a new rate rule."""
    _validate_rate_payload(rate)
    created = create_rate(
        name=rate.name,
        rate_per_unit=rate.rate_per_unit,
        service_codes=rate.service_codes,
        instance_type_families=rate.instance_type_families,
        operating_systems=rate.operating_systems,
        regions=rate.regions,
    )
    return created


@app.put("/api/rates/{rate_id}")
async def update_rate_endpoint(rate_id: int, rate: RateCreate) -> dict:
    """Update an existing rate rule."""
    _validate_rate_payload(rate)
    updated = update_rate(
        rate_id=rate_id,
        name=rate.name,
        rate_per_unit=rate.rate_per_unit,
        service_codes=rate.service_codes,
        instance_type_families=rate.instance_type_families,
        operating_systems=rate.operating_systems,
        regions=rate.regions,
    )
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Rate {rate_id} not found")
    return updated


@app.delete("/api/rates/{rate_id}")
async def delete_rate_endpoint(rate_id: int) -> dict:
    """Delete a rate rule."""
    deleted = delete_rate(rate_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Rate {rate_id} not found")
    return {"message": f"Rate {rate_id} deleted"}


# -------------------- Commitment CRUD Endpoints --------------------


@app.post("/api/commitments")
async def create_commitment_endpoint(commitment: CommitmentCreate) -> dict:
    """Create a new commitment rule."""
    _validate_commitment_payload(commitment)
    created = create_commitment(
        name=commitment.name,
        commitment_type=commitment.commitment_type,
        commitment_amount=commitment.commitment_amount,
        service_codes=commitment.service_codes,
        instance_type_families=commitment.instance_type_families,
        operating_systems=commitment.operating_systems,
        regions=commitment.regions,
    )
    return created


@app.put("/api/commitments/{commitment_id}")
async def update_commitment_endpoint(
    commitment_id: int, commitment: CommitmentCreate
) -> dict:
    """Update an existing commitment rule."""
    _validate_commitment_payload(commitment)
    updated = update_commitment(
        commitment_id=commitment_id,
        name=commitment.name,
        commitment_type=commitment.commitment_type,
        commitment_amount=commitment.commitment_amount,
        service_codes=commitment.service_codes,
        instance_type_families=commitment.instance_type_families,
        operating_systems=commitment.operating_systems,
        regions=commitment.regions,
    )
    if updated is None:
        raise HTTPException(
            status_code=404, detail=f"Commitment {commitment_id} not found"
        )
    return updated


@app.delete("/api/commitments/{commitment_id}")
async def delete_commitment_endpoint(commitment_id: int) -> dict:
    """Delete a commitment rule."""
    deleted = delete_commitment(commitment_id)
    if not deleted:
        raise HTTPException(
            status_code=404, detail=f"Commitment {commitment_id} not found"
        )
    return {"message": f"Commitment {commitment_id} deleted"}
