import numpy as np
import pytest

from opsim.inventory import DEMAND, LEAD_TIME, compare_review_periods, simulate_inventory


def test_theoretical_means():
    assert DEMAND.mean == pytest.approx(3.15)
    assert LEAD_TIME.mean == pytest.approx(1.9)


def test_shortage_is_only_what_both_stocks_cannot_cover():
    result = simulate_inventory(
        days=1,
        review_period=6,
        max_basement=2,
        max_first_floor=2,
        demands=[10],
        lead_times=[2],
    )
    assert result.shortage_units == 6
    assert result.shortage_days == 1
    assert result.days[0]["first_floor"] == 0
    assert result.days[0]["basement"] == 0
    assert result.orders == []


def test_order_arrives_after_the_lead_time_not_on_review_day():
    # One review on day 3. Lead time 1, so the boxes are there on the morning of day 4.
    result = simulate_inventory(
        days=4,
        review_period=3,
        max_basement=5,
        max_first_floor=2,
        demands=[10, 0, 0, 0],
        lead_times=[1],
    )
    assert result.orders[0]["day"] == 3
    assert result.orders[0]["quantity"] == 5
    assert result.orders[0]["arrives"] == 4
    assert [day["arrived"] for day in result.days] == [0, 0, 0, 5]
    assert result.days[3]["first_floor"] == 2
    assert result.days[3]["basement"] == 3


def test_review_clock_follows_the_candidate_period():
    result = simulate_inventory(
        days=18,
        review_period=6,
        max_basement=30,
        max_first_floor=10,
        demands=[1] * 18,
        lead_times=[1, 2, 3],
    )
    assert [order["day"] for order in result.orders] == [6, 12, 18]


def test_basement_covers_the_first_floor_before_a_shortage_is_counted():
    result = simulate_inventory(
        days=1,
        review_period=9,
        max_basement=10,
        max_first_floor=2,
        demands=[5],
        lead_times=[],
    )
    assert result.shortage_units == 0
    assert result.days[0]["first_floor"] == 2
    assert result.days[0]["basement"] == 5


def test_review_comparison_shares_demand_and_picks_a_period():
    study = compare_review_periods(
        days=40,
        max_basement=30,
        max_first_floor=10,
        periods=[3, 6, 9],
        replications=4,
        seed=11,
    )
    again = compare_review_periods(
        days=40,
        max_basement=30,
        max_first_floor=10,
        periods=[3, 6, 9],
        replications=4,
        seed=11,
    )
    assert study["rows"] == again["rows"]
    assert study["best_period"] in {3, 6, 9}
    assert len(study["demands"]) == 40


def test_bad_review_period_is_rejected():
    with pytest.raises(ValueError):
        simulate_inventory(5, 0, 10, 10, rng=np.random.default_rng(1))
