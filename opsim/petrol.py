"""Petrol-station queue: three fuels, category routing, optional extra pump.

Cars are served by a discrete-event simulation. Each fuel type has its own
queue and one or more pumps. Category B and C switch pumps when the preferred
queue is longer than the threshold in the problem statement.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

import numpy as np

from opsim.distributions import Discrete

PUMPS = ("95", "90", "gas")
CATEGORIES = ("A", "B", "C")

# Problem tables. Means are exact: service C is 5.2 and inter-arrival is 1.78.
# The course write-up printed 5.1 and 2.03.
INTER_ARRIVAL = Discrete((0, 1, 2, 3), (0.17, 0.23, 0.25, 0.35))
SERVICE_AB = Discrete((1, 2, 3), (0.20, 0.30, 0.50))
SERVICE_C = Discrete((3, 5, 7), (0.20, 0.50, 0.30))
CATEGORY = Discrete((0, 1, 2), (0.20, 0.35, 0.45))  # indexes CATEGORIES

# Switch when MORE than this many cars are waiting (not counting the car in service).
QUEUE_SWITCH = {"B": ("90", "95", 3), "C": ("gas", "90", 4)}

THEORETICAL_SERVICE = {"A": SERVICE_AB.mean, "B": SERVICE_AB.mean, "C": SERVICE_C.mean}
THEORETICAL_INTERARRIVAL = INTER_ARRIVAL.mean


@dataclass(frozen=True)
class Arrival:
    time: float
    category: str
    service: float
    interarrival: float


@dataclass
class ServedCar:
    arrival: float
    category: str
    service: float
    pump: str
    start: float
    end: float
    wait: float
    queue_ahead: int

    def as_dict(self) -> dict:
        return {
            "arrival": self.arrival,
            "category": self.category,
            "service": self.service,
            "pump": self.pump,
            "start": self.start,
            "end": self.end,
            "wait": self.wait,
            "queue_ahead": self.queue_ahead,
        }


@dataclass
class _Server:
    free_at: float = 0.0
    idle: float = 0.0


@dataclass
class _Pump:
    name: str
    servers: list[_Server]
    queue: deque[ServedCar] = field(default_factory=deque)
    max_queue: int = 0

    def earliest(self) -> _Server:
        return min(self.servers, key=lambda server: server.free_at)

    def idle_server(self, time: float) -> _Server | None:
        ready = [server for server in self.servers if server.free_at <= time + 1e-12]
        if not ready:
            return None
        return min(ready, key=lambda server: server.free_at)


def sample_arrivals(n_cars: int, rng: np.random.Generator) -> list[Arrival]:
    """Draw inter-arrival, category, and service times for one replication."""
    if n_cars < 0:
        raise ValueError("n_cars must be non-negative")
    if n_cars == 0:
        return []
    gaps = INTER_ARRIVAL.sample(rng, size=n_cars).astype(float)
    categories = CATEGORY.sample(rng, size=n_cars)
    arrivals: list[Arrival] = []
    clock = 0.0
    for gap, category_index in zip(gaps, categories):
        clock += float(gap)
        category = CATEGORIES[int(category_index)]
        service_dist = SERVICE_C if category == "C" else SERVICE_AB
        service = float(service_dist.sample(rng))
        arrivals.append(Arrival(clock, category, service, float(gap)))
    return arrivals


def choose_pump(category: str, queue_lengths: dict[str, int]) -> str:
    """Route a car from its category and the waiting lines it can see."""
    if category == "A":
        return "95"
    preferred, alternate, limit = QUEUE_SWITCH[category]
    if queue_lengths[preferred] > limit:
        return alternate
    return preferred


def _start(pump: _Pump, car: ServedCar, start: float, server: _Server, queue_ahead: int) -> None:
    server.idle += max(0.0, start - server.free_at)
    car.pump = pump.name
    car.start = start
    car.end = start + car.service
    car.wait = start - car.arrival
    car.queue_ahead = queue_ahead
    server.free_at = car.end


def _release(pump: _Pump, until: float) -> None:
    """Start queued cars in FIFO order as soon as a pump is free, up to `until`."""
    while pump.queue:
        server = pump.earliest()
        if server.free_at > until + 1e-12:
            return
        car = pump.queue.popleft()
        ahead = car.queue_ahead
        _start(pump, car, max(server.free_at, car.arrival), server, queue_ahead=ahead)


def simulate_station(
    arrivals: list[Arrival],
    servers: dict[str, int] | None = None,
) -> dict:
    """Simulate one replication. `arrivals` is not modified."""
    counts = {"95": 1, "90": 1, "gas": 1}
    if servers:
        for name, count in servers.items():
            if name not in counts:
                raise ValueError(f"unknown pump {name}")
            if count < 1:
                raise ValueError("each fuel must keep at least one pump")
            counts[name] = count

    arrivals = sorted(arrivals, key=lambda item: item.time)
    pumps = {name: _Pump(name, [_Server() for _ in range(count)]) for name, count in counts.items()}
    served: list[ServedCar] = []

    def lengths() -> dict[str, int]:
        return {name: len(pump.queue) for name, pump in pumps.items()}

    pending = [
        ServedCar(a.time, a.category, a.service, "", 0.0, 0.0, 0.0, 0) for a in arrivals
    ]

    for car in pending:
        for pump in pumps.values():
            _release(pump, car.arrival)
        pump_name = choose_pump(car.category, lengths())
        pump = pumps[pump_name]
        server = pump.idle_server(car.arrival)
        if server is not None:
            _start(pump, car, car.arrival, server, queue_ahead=0)
        else:
            car.queue_ahead = len(pump.queue)
            pump.queue.append(car)
            pump.max_queue = max(pump.max_queue, len(pump.queue))
        served.append(car)

    for pump in pumps.values():
        _release(pump, float("inf"))

    horizon = 0.0
    for pump in pumps.values():
        for server in pump.servers:
            horizon = max(horizon, server.free_at)
    if not arrivals:
        horizon = 0.0

    idle = {}
    busy = {}
    for name, pump in pumps.items():
        idle_time = 0.0
        for server in pump.servers:
            if horizon > server.free_at:
                server.idle += horizon - server.free_at
            idle_time += server.idle
        capacity_time = len(pump.servers) * horizon
        idle[name] = (idle_time / capacity_time) if capacity_time else 0.0
        busy[name] = 1.0 - idle[name] if capacity_time else 0.0

    by_pump: dict[str, list[ServedCar]] = {name: [] for name in PUMPS}
    by_category: dict[str, list[ServedCar]] = {name: [] for name in CATEGORIES}
    for car in served:
        by_pump[car.pump].append(car)
        by_category[car.category].append(car)

    def mean_wait(cars: list[ServedCar]) -> float:
        if not cars:
            return 0.0
        return float(sum(car.wait for car in cars) / len(cars))

    waiting_probability = {}
    average_wait = {}
    for name in PUMPS:
        cars = by_pump[name]
        average_wait[name] = mean_wait(cars)
        waiting_probability[name] = (
            sum(1 for car in cars if car.wait > 1e-12) / len(cars) if cars else 0.0
        )

    service_mean = {
        name: (sum(car.service for car in cars) / len(cars) if cars else 0.0)
        for name, cars in by_category.items()
    }
    overall_wait = mean_wait(served)
    interarrival = (
        float(sum(a.interarrival for a in arrivals) / len(arrivals)) if arrivals else 0.0
    )

    return {
        "cars": served,
        "history": _queue_history(served),
        "horizon": horizon,
        "servers": counts,
        "average_wait": average_wait,
        "overall_wait": overall_wait,
        "max_queue": {name: pump.max_queue for name, pump in pumps.items()},
        "wait_probability": waiting_probability,
        "idle_portion": idle,
        "utilization": busy,
        "service_mean": service_mean,
        "category_counts": {name: len(cars) for name, cars in by_category.items()},
        "pump_counts": {name: len(cars) for name, cars in by_pump.items()},
        "interarrival_mean": interarrival,
        "theoretical_service": dict(THEORETICAL_SERVICE),
        "theoretical_interarrival": THEORETICAL_INTERARRIVAL,
    }


def _queue_history(cars: list[ServedCar]) -> list[dict]:
    """Waiting-line length over time. Departures are applied before arrivals at the same minute."""
    events: list[tuple[float, str, int]] = []
    for car in cars:
        if car.wait > 1e-9:
            events.append((car.arrival, car.pump, 1))
            events.append((car.start, car.pump, -1))
    events.sort(key=lambda item: (item[0], item[2]))
    lengths = {name: 0 for name in PUMPS}
    history = [{"time": 0.0, **lengths}]
    for time, pump, delta in events:
        lengths[pump] += delta
        history.append({"time": time, **lengths})
    return history


def run_pump_study(
    n_cars: int,
    replications: int = 40,
    seed: int = 331,
) -> dict:
    """Paired comparison of the base station and one extra pump of each type.

    Every scenario in a replication sees the same arrivals (common random numbers).
    """
    if replications < 1:
        raise ValueError("replications must be at least 1")
    if n_cars < 1:
        raise ValueError("simulate at least one car")

    rng = np.random.default_rng(seed)
    scenarios = ("Base", "Extra 95", "Extra 90", "Extra gas")
    rows: list[dict] = []
    example: dict | None = None

    for rep in range(replications):
        arrivals = sample_arrivals(n_cars, rng)
        configs = {
            "Base": {"95": 1, "90": 1, "gas": 1},
            "Extra 95": {"95": 2, "90": 1, "gas": 1},
            "Extra 90": {"95": 1, "90": 2, "gas": 1},
            "Extra gas": {"95": 1, "90": 1, "gas": 2},
        }
        outcomes = {name: simulate_station(arrivals, servers) for name, servers in configs.items()}
        if example is None:
            example = outcomes["Base"]
            example["arrivals"] = arrivals
        base_wait = outcomes["Base"]["overall_wait"]
        for name in scenarios:
            outcome = outcomes[name]
            rows.append(
                {
                    "replication": rep,
                    "scenario": name,
                    "overall_wait": outcome["overall_wait"],
                    "reduction": base_wait - outcome["overall_wait"],
                    **{f"wait_{pump}": outcome["average_wait"][pump] for pump in PUMPS},
                    **{f"idle_{pump}": outcome["idle_portion"][pump] for pump in PUMPS},
                    **{f"util_{pump}": outcome["utilization"][pump] for pump in PUMPS},
                    **{f"maxq_{pump}": outcome["max_queue"][pump] for pump in PUMPS},
                    **{f"pwait_{pump}": outcome["wait_probability"][pump] for pump in PUMPS},
                    **{f"service_{cat}": outcome["service_mean"][cat] for cat in CATEGORIES},
                    "interarrival_mean": outcome["interarrival_mean"],
                }
            )

    assert example is not None
    base_rows = [row for row in rows if row["scenario"] == "Base"]
    summary = []
    for name in scenarios:
        waits = np.array([row["overall_wait"] for row in rows if row["scenario"] == name])
        reductions = np.array([row["reduction"] for row in rows if row["scenario"] == name])
        summary.append(
            {
                "scenario": name,
                "mean_wait": float(waits.mean()),
                "wait_ci": _ci(waits),
                "mean_reduction": float(reductions.mean()),
                "reduction_ci": _ci(reductions),
            }
        )

    extras = [item for item in summary if item["scenario"] != "Base"]
    best = max(extras, key=lambda item: item["mean_reduction"])
    wins = {item["scenario"]: 0 for item in extras}
    for rep in range(replications):
        rep_rows = [row for row in rows if row["replication"] == rep and row["scenario"] != "Base"]
        winner = max(rep_rows, key=lambda row: row["reduction"])
        wins[winner["scenario"]] += 1

    return {
        "rows": rows,
        "summary": summary,
        "best": best["scenario"],
        "wins": wins,
        "replications": replications,
        "example": example,
        "base_mean_wait": float(np.mean([row["overall_wait"] for row in base_rows])),
        "theoretical_service": dict(THEORETICAL_SERVICE),
        "theoretical_interarrival": THEORETICAL_INTERARRIVAL,
    }


def _ci(values: np.ndarray) -> tuple[float, float]:
    if len(values) < 2:
        mean = float(values.mean()) if len(values) else 0.0
        return (mean, mean)
    mean = float(values.mean())
    half = 1.96 * float(values.std(ddof=1) / np.sqrt(len(values)))
    return (mean - half, mean + half)
