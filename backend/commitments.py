"""Commitment rule types and fee calculation helpers."""

from dataclasses import dataclass
from decimal import Decimal
from typing import TypedDict

from .pg_database import Commitment


class CommitmentEvent(TypedDict):
    """Aggregate usage and cost data for commitment fee calculation."""

    discounted_cost: Decimal
    usage_amount: Decimal


class CommitmentFeeDetails(TypedDict, total=False):
    """Fee calculation details for a commitment rule."""

    actual_spend: Decimal
    actual_usage: Decimal
    average_rate: Decimal
    shortfall: Decimal
    fee: Decimal


@dataclass(frozen=True)
class BaseCommitment:
    """Base commitment rule shared across commitment types."""

    id: int
    name: str
    commitment_amount: Decimal
    service_codes: list[str]
    instance_type_families: list[str]
    operating_systems: list[str]
    regions: list[str]

    commitment_type: str

    def calculate_fee(self, events: list[CommitmentEvent]) -> CommitmentFeeDetails:
        """Calculate fee details for the provided aggregated events."""
        raise NotImplementedError("calculate_fee must be implemented by subclasses")


@dataclass(frozen=True)
class SpendCommitment(BaseCommitment):
    """Commitment based on minimum spend."""

    commitment_type: str = "spend"

    def calculate_fee(self, events: list[CommitmentEvent]) -> CommitmentFeeDetails:
        """Calculate spend shortfall fee from aggregated events."""
        # Spend commitment fee:
        # fee = max(0, commitment_amount - actual_spend)
        # Example: commitment=$100, actual=$72 => shortfall=$28 => fee=$28.
        zero = Decimal("0")
        actual_spend = sum(
            (event.get("discounted_cost") or zero) for event in events
        )
        shortfall = self.commitment_amount - actual_spend
        fee = shortfall if shortfall > zero else zero
        return {
            "actual_spend": actual_spend,
            "shortfall": shortfall if shortfall > zero else zero,
            "fee": fee,
        }


@dataclass(frozen=True)
class UsageCommitment(BaseCommitment):
    """Commitment based on minimum usage."""

    commitment_type: str = "usage"

    def calculate_fee(self, events: list[CommitmentEvent]) -> CommitmentFeeDetails:
        """Calculate usage shortfall fee from aggregated events."""
        # Usage commitment fee (weighted average rate):
        # average_rate = total_discounted_cost / total_usage
        # fee = max(0, commitment_amount - actual_usage) * average_rate
        # Example: commit=100 gb-hrs, actual=60, shortfall=40,
        # total_cost=$7.20 => avg_rate=$0.12 => fee=$4.80.
        zero = Decimal("0")
        total_usage = sum((event.get("usage_amount") or zero) for event in events)
        total_cost = sum((event.get("discounted_cost") or zero) for event in events)
        average_rate = total_cost / total_usage if total_usage > zero else zero
        shortfall = self.commitment_amount - total_usage
        fee = shortfall * average_rate if shortfall > zero else zero
        return {
            "actual_usage": total_usage,
            "average_rate": average_rate,
            "shortfall": shortfall if shortfall > zero else zero,
            "fee": fee,
        }


def commitment_from_record(record: Commitment) -> BaseCommitment:
    """Create a commitment instance from a stored commitment record."""
    base_kwargs = dict(
        id=record["id"],
        name=record["name"],
        commitment_amount=Decimal(str(record["commitment_amount"])),
        service_codes=record["service_codes"],
        instance_type_families=record["instance_type_families"],
        operating_systems=record["operating_systems"],
        regions=record["regions"],
    )
    if record["commitment_type"] == "spend":
        return SpendCommitment(**base_kwargs)
    if record["commitment_type"] == "usage":
        return UsageCommitment(**base_kwargs)
    raise ValueError(f"Unknown commitment_type: {record['commitment_type']}")
