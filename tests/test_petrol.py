import numpy as np
import pytest

from opsim.petrol import (
    SERVICE_AB,
    SERVICE_C,
    INTER_ARRIVAL,
    Arrival,
    choose_pump,
    run_pump_study,
    simulate_station,
)


def _car(time, category, service, gap=1):
    return Arrival(time, category, service, gap)


def test_theoretical_means_match_the_tables():
    assert SERVICE_AB.mean == pytest.approx(2.3)
    assert SERVICE_C.mean == pytest.approx(5.2)
    assert INTER_ARRIVAL.mean == pytest.approx(1.78)


def test_fifo_waiting_and_idle_balance():
    arrivals = [
        _car(0, "A", 2),
        _car(1, "A", 2),
        _car(1, "B", 1),
        _car(10, "C", 3),
    ]
    result = simulate_station(arrivals)
    cars = {(car.category, car.arrival): car for car in result["cars"]}

    assert cars[("A", 0)].wait == 0
    assert cars[("A", 0)].end == 2
    assert cars[("A", 1)].start == 2
    assert cars[("A", 1)].wait == 1
    assert cars[("B", 1)].pump == "90"
    assert cars[("B", 1)].wait == 0
    assert cars[("C", 10)].pump == "gas"
    assert cars[("C", 10)].wait == 0

    assert result["average_wait"]["95"] == pytest.approx(0.5)
    assert result["max_queue"]["95"] == 1
    assert result["wait_probability"]["95"] == pytest.approx(0.5)
    assert result["horizon"] == pytest.approx(13)

    busy = sum(result["utilization"][name] * result["servers"][name] * result["horizon"] for name in ("95", "90", "gas"))
    assert busy == pytest.approx(sum(car.service for car in result["cars"]))


def test_category_b_switches_only_after_three_cars_are_waiting():
    # One car in service, then a queue. The sixth B car sees 4 waiting.
    arrivals = [_car(index, "B", 10, gap=1) for index in range(6)]
    result = simulate_station(arrivals)
    pumps = [car.pump for car in result["cars"]]
    assert pumps[:5] == ["90", "90", "90", "90", "90"]
    assert pumps[5] == "95"
    assert result["cars"][5].queue_ahead == 0


def test_category_c_switches_when_the_gas_queue_is_long():
    arrivals = [_car(index, "C", 10, gap=1) for index in range(7)]
    result = simulate_station(arrivals)
    pumps = [car.pump for car in result["cars"]]
    assert pumps[:6] == ["gas"] * 6
    assert pumps[6] == "90"


def test_extra_pump_removes_the_wait():
    arrivals = [_car(0, "A", 5), _car(0, "A", 5)]
    single = simulate_station(arrivals, {"95": 1, "90": 1, "gas": 1})
    double = simulate_station(arrivals, {"95": 2, "90": 1, "gas": 1})
    assert sorted(car.wait for car in single["cars"]) == [0, 5]
    assert [car.wait for car in double["cars"]] == [0, 0]


def test_paired_study_is_reproducible_and_names_a_winner():
    first = run_pump_study(n_cars=40, replications=8, seed=7)
    second = run_pump_study(n_cars=40, replications=8, seed=7)
    assert first["rows"] == second["rows"]
    assert first["best"] in {"Extra 95", "Extra 90", "Extra gas"}
    assert sum(first["wins"].values()) == 8


def test_unknown_pump_is_rejected():
    with pytest.raises(ValueError):
        simulate_station([_car(0, "A", 1)], {"diesel": 1})


def test_choose_pump_defaults():
    assert choose_pump("A", {"95": 9, "90": 0, "gas": 0}) == "95"
    assert choose_pump("B", {"95": 0, "90": 3, "gas": 0}) == "90"
    assert choose_pump("B", {"95": 0, "90": 4, "gas": 0}) == "95"
    assert choose_pump("C", {"95": 0, "90": 0, "gas": 4}) == "gas"
    assert choose_pump("C", {"95": 0, "90": 0, "gas": 5}) == "90"
