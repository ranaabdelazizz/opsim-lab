"""Text report for both studies. The dashboard is `streamlit run app.py`."""

from __future__ import annotations

from opsim.inventory import compare_review_periods
from opsim.petrol import run_pump_study


def main() -> None:
    petrol = run_pump_study(n_cars=200, replications=40, seed=331)
    print("Petrol station — mean wait per car (minutes)")
    for row in petrol["summary"]:
        low, high = row["wait_ci"]
        print(
            f"  {row['scenario']:<12} {row['mean_wait']:6.3f}   "
            f"95% CI [{low:6.3f}, {high:6.3f}]   "
            f"reduction {row['mean_reduction']:6.3f}"
        )
    print(f"Recommendation: {petrol['best']}  (wins {petrol['wins']})")
    print(
        "Theoretical service A/B "
        f"{petrol['theoretical_service']['A']:.2f}, C {petrol['theoretical_service']['C']:.2f}; "
        f"inter-arrival {petrol['theoretical_interarrival']:.2f}"
    )

    stock = compare_review_periods(
        days=180,
        max_basement=30,
        max_first_floor=10,
        periods=range(2, 13),
        replications=30,
        seed=331,
    )
    print("\nHospital stockroom — mean cost by review period")
    for row in stock["summary"]:
        low, high = row["cost_ci"]
        print(
            f"  every {row['review_period']} days   cost {row['mean_cost']:8.1f}   "
            f"CI [{low:8.1f}, {high:8.1f}]   "
            f"fill {row['mean_fill_rate']:.3f}   "
            f"shortage days {row['mean_shortage_days']:.1f}"
        )
    print(f"Recommendation: review every {stock['best_period']} days")
    print(
        f"Theoretical demand {stock['theoretical_demand']:.2f} boxes/day, "
        f"lead time {stock['theoretical_lead_time']:.2f} days"
    )


if __name__ == "__main__":
    main()
