"""Two-level hospital inventory with periodic review and a delivery lag.

The first floor holds the working stock. The basement is the reserve. Each
morning, due orders arrive. Demand is filled from the first floor and then the
basement. The first floor is topped up from the basement. Every review day an
order is placed so that basement on-hand plus pipeline equals the basement
target. The order arrives at the start of the day `lead time` days later.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from opsim.distributions import Discrete

DEMAND = Discrete((1, 2, 3, 4, 5), (0.10, 0.20, 0.30, 0.25, 0.15))
LEAD_TIME = Discrete((1, 2, 3), (0.30, 0.50, 0.20))


@dataclass
class InventoryResult:
    days: list[dict] = field(default_factory=list)
    orders: list[dict] = field(default_factory=list)
    shortage_days: int = 0
    shortage_units: float = 0.0
    demand_total: float = 0.0
    lead_times: list[float] = field(default_factory=list)

    @property
    def horizon(self) -> int:
        return len(self.days)

    @property
    def average_first_floor(self) -> float:
        if not self.days:
            return 0.0
        return float(sum(day["first_floor"] for day in self.days) / len(self.days))

    @property
    def average_basement(self) -> float:
        if not self.days:
            return 0.0
        return float(sum(day["basement"] for day in self.days) / len(self.days))

    @property
    def fill_rate(self) -> float:
        if self.demand_total <= 0:
            return 1.0
        return 1.0 - self.shortage_units / self.demand_total

    @property
    def experimental_demand(self) -> float:
        if not self.days:
            return 0.0
        return self.demand_total / len(self.days)

    @property
    def experimental_lead_time(self) -> float:
        if not self.lead_times:
            return 0.0
        return float(sum(self.lead_times) / len(self.lead_times))

    def total_cost(self, holding: float, shortage_cost: float, order_cost: float) -> float:
        holding_units = sum(day["first_floor"] + day["basement"] for day in self.days)
        return holding * holding_units + shortage_cost * self.shortage_units + order_cost * len(self.orders)

    def as_metrics(self) -> dict:
        return {
            "average_first_floor": self.average_first_floor,
            "average_basement": self.average_basement,
            "shortage_days": self.shortage_days,
            "shortage_units": self.shortage_units,
            "fill_rate": self.fill_rate,
            "experimental_demand": self.experimental_demand,
            "experimental_lead_time": self.experimental_lead_time,
            "theoretical_demand": DEMAND.mean,
            "theoretical_lead_time": LEAD_TIME.mean,
            "orders": len(self.orders),
        }


def simulate_inventory(
    days: int,
    review_period: int,
    max_basement: int,
    max_first_floor: int,
    rng: np.random.Generator | None = None,
    demands: list[float] | None = None,
    lead_times: list[float] | None = None,
) -> InventoryResult:
    """Run one inventory path. Pass `demands` and `lead_times` to replay a path."""
    if days < 1:
        raise ValueError("days must be at least 1")
    if review_period < 1:
        raise ValueError("review period must be at least 1")
    if max_basement < 0 or max_first_floor < 0:
        raise ValueError("capacities must be non-negative")
    if demands is not None and len(demands) != days:
        raise ValueError("demands must contain one value per day")

    rng = rng or np.random.default_rng()
    lead_queue = list(lead_times or [])
    first_floor = float(max_first_floor)
    basement = float(max_basement)
    pipeline: list[tuple[int, float]] = []
    result = InventoryResult()

    for day in range(1, days + 1):
        arrived = 0.0
        still_open: list[tuple[int, float]] = []
        for due, qty in pipeline:
            if due == day:
                arrived += qty
            else:
                still_open.append((due, qty))
        pipeline = still_open
        basement += arrived

        if demands is None:
            demand = float(DEMAND.sample(rng))
        else:
            demand = float(demands[day - 1])

        from_floor = min(first_floor, demand)
        first_floor -= from_floor
        remaining = demand - from_floor
        from_base = min(basement, remaining)
        basement -= from_base
        shortage = remaining - from_base

        transfer = min(max_first_floor - first_floor, basement)
        first_floor += transfer
        basement -= transfer

        placed = 0.0
        lead = None
        if day % review_period == 0:
            position = basement + sum(qty for _, qty in pipeline)
            placed = max(0.0, max_basement - position)
            if placed > 0:
                if lead_queue:
                    lead = float(lead_queue.pop(0))
                else:
                    lead = float(LEAD_TIME.sample(rng))
                pipeline.append((day + int(lead), placed))
                result.lead_times.append(lead)
                result.orders.append({"day": day, "quantity": placed, "lead_time": lead, "arrives": day + int(lead)})

        if shortage > 0:
            result.shortage_days += 1
            result.shortage_units += shortage
        result.demand_total += demand
        result.days.append(
            {
                "day": day,
                "demand": demand,
                "shortage": shortage,
                "first_floor": first_floor,
                "basement": basement,
                "arrived": arrived,
                "ordered": placed,
            }
        )

    return result


def sample_path(days: int, rng: np.random.Generator) -> tuple[list[float], list[float]]:
    """Demand for every day and a pool of lead times long enough for any review period."""
    demands = [float(value) for value in DEMAND.sample(rng, size=days)]
    leads = [float(value) for value in LEAD_TIME.sample(rng, size=days)]
    return demands, leads


def compare_review_periods(
    days: int,
    max_basement: int,
    max_first_floor: int,
    periods: range | list[int] = range(3, 10),
    replications: int = 30,
    seed: int = 331,
    holding: float = 1.0,
    shortage_cost: float = 20.0,
    order_cost: float = 25.0,
) -> dict:
    """Compare review periods on shared demand paths."""
    if replications < 1:
        raise ValueError("replications must be at least 1")
    periods = list(periods)
    rng = np.random.default_rng(seed)
    rows: list[dict] = []
    example: InventoryResult | None = None
    example_period: int | None = None
    first_demands: list[float] | None = None
    first_leads: list[float] | None = None

    for rep in range(replications):
        demands, leads = sample_path(days, rng)
        if rep == 0:
            first_demands = demands
            first_leads = leads
        for period in periods:
            outcome = simulate_inventory(
                days,
                period,
                max_basement,
                max_first_floor,
                demands=demands,
                lead_times=list(leads),
            )
            cost = outcome.total_cost(holding, shortage_cost, order_cost)
            rows.append(
                {
                    "replication": rep,
                    "review_period": period,
                    "shortage_days": outcome.shortage_days,
                    "shortage_units": outcome.shortage_units,
                    "fill_rate": outcome.fill_rate,
                    "average_first_floor": outcome.average_first_floor,
                    "average_basement": outcome.average_basement,
                    "orders": len(outcome.orders),
                    "cost": cost,
                    "experimental_demand": outcome.experimental_demand,
                    "experimental_lead_time": outcome.experimental_lead_time,
                }
            )
            if example is None and period == periods[0]:
                example = outcome
                example_period = period

    summary = []
    for period in periods:
        group = [row for row in rows if row["review_period"] == period]
        summary.append(
            {
                "review_period": period,
                "mean_cost": _mean(group, "cost"),
                "cost_ci": _ci(group, "cost"),
                "mean_shortage_days": _mean(group, "shortage_days"),
                "mean_shortage_units": _mean(group, "shortage_units"),
                "mean_fill_rate": _mean(group, "fill_rate"),
                "mean_first_floor": _mean(group, "average_first_floor"),
                "mean_basement": _mean(group, "average_basement"),
                "mean_orders": _mean(group, "orders"),
            }
        )
    best = min(summary, key=lambda item: item["mean_cost"])
    return {
        "rows": rows,
        "summary": summary,
        "best_period": best["review_period"],
        "best": best,
        "example": example,
        "example_period": example_period,
        "demands": first_demands,
        "lead_times": first_leads,
        "costs": {"holding": holding, "shortage": shortage_cost, "order": order_cost},
        "theoretical_demand": DEMAND.mean,
        "theoretical_lead_time": LEAD_TIME.mean,
    }


def _mean(rows: list[dict], key: str) -> float:
    return float(sum(row[key] for row in rows) / len(rows))


def _ci(rows: list[dict], key: str) -> tuple[float, float]:
    values = np.array([row[key] for row in rows], dtype=float)
    mean = float(values.mean())
    if len(values) < 2:
        return (mean, mean)
    half = 1.96 * float(values.std(ddof=1) / np.sqrt(len(values)))
    return (mean - half, mean + half)
