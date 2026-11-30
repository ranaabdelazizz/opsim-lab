"""OpsSim Lab dashboard. Run with: streamlit run app.py"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from opsim.inventory import compare_review_periods, simulate_inventory
from opsim.petrol import CATEGORIES, PUMPS, run_pump_study

st.set_page_config(
    page_title="OpsSim Lab",
    page_icon="◎",
    layout="wide",
    initial_sidebar_state="expanded",
)

ACCENT = "#e3a008"
COLORS = {"95": "#3b82f6", "90": "#22c55e", "gas": "#f97316", "A": "#3b82f6", "B": "#22c55e", "C": "#f97316"}
SCENARIO_COLOR = {"Base": "#8b9cb3", "Extra 95": "#3b82f6", "Extra 90": "#22c55e", "Extra gas": "#f97316"}

st.markdown(
    """
    <style>
    .block-container {padding-top: 1.4rem; padding-bottom: 3rem; max-width: 1180px;}
    div[data-testid="stMetric"] {
        background: rgba(22, 27, 34, 0.9);
        border: 1px solid #30363d;
        border-radius: 12px;
        padding: 14px 16px;
    }
    div[data-testid="stMetricValue"] {font-variant-numeric: tabular-nums;}
    .banner {
        border: 1px solid #3d4f2f;
        background: #172112;
        color: #d6f5c8;
        border-radius: 12px;
        padding: 14px 16px;
        margin: 8px 0 18px 0;
        line-height: 1.45;
    }
    .banner strong {color: #ffffff;}
    </style>
    """,
    unsafe_allow_html=True,
)


def _apply(fig: go.Figure, height: int = 380) -> go.Figure:
    fig.update_layout(
        template="plotly_dark",
        height=height,
        margin=dict(l=16, r=16, t=48, b=16),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
        font=dict(family="Segoe UI, sans-serif", size=13),
    )
    fig.update_xaxes(showgrid=True, gridcolor="#30363d", zeroline=False)
    fig.update_yaxes(showgrid=True, gridcolor="#30363d", zeroline=False)
    return fig


def petrol_page() -> None:
    st.title("Petrol station")
    st.caption(
        "Three pumps, three kinds of car, and one decision: which extra pump cuts waiting time the most."
    )

    with st.form("petrol_form"):
        left, mid, right = st.columns(3)
        n_cars = left.number_input("Cars per replication", min_value=20, max_value=2000, value=200, step=20)
        replications = mid.number_input("Replications", min_value=5, max_value=200, value=40, step=5)
        seed = right.number_input("Random seed", min_value=0, max_value=10_000, value=331, step=1)
        run = st.form_submit_button("Run study", type="primary", width="stretch")

    if run or "petrol" not in st.session_state:
        with st.spinner("Running paired replications…"):
            st.session_state.petrol = run_pump_study(int(n_cars), int(replications), int(seed))
            st.session_state.petrol_inputs = (int(n_cars), int(replications), int(seed))

    study = st.session_state.petrol
    summary = pd.DataFrame(study["summary"])
    base = summary.loc[summary["scenario"] == "Base"].iloc[0]
    best = summary.loc[summary["scenario"] == study["best"]].iloc[0]
    wins = study["wins"][study["best"]]
    cut = best["mean_reduction"]
    pct = 100 * cut / base["mean_wait"] if base["mean_wait"] else 0

    st.markdown(
        f"<div class='banner'>Add a <strong>{study['best'].replace('Extra ', '')}</strong> pump. "
        f"Across {study['replications']} paired replications it cuts mean waiting time by "
        f"<strong>{cut:.2f} min</strong> ({pct:.0f}%) versus the station as it is, "
        f"and it is the best of the three options in <strong>{wins} of {study['replications']}</strong> runs. "
        f"Each run reuses the same arrivals, so the comparison is the pump, not a lucky random draw.</div>",
        unsafe_allow_html=True,
    )

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Base wait", f"{base['mean_wait']:.2f} min")
    c2.metric("Best wait", f"{best['mean_wait']:.2f} min", delta=f"-{cut:.2f} min", delta_color="inverse")
    c3.metric("Best option wins", f"{wins}/{study['replications']}")
    low, high = best["wait_ci"]
    c4.metric("95% CI, best wait", f"{low:.2f} – {high:.2f}")

    chart, side = st.columns((1.4, 1))
    with chart:
        ci_low = summary["wait_ci"].map(lambda pair: pair[0])
        ci_high = summary["wait_ci"].map(lambda pair: pair[1])
        fig = go.Figure(
            go.Bar(
                x=summary["scenario"],
                y=summary["mean_wait"],
                error_y=dict(
                    type="data",
                    array=ci_high - summary["mean_wait"],
                    arrayminus=summary["mean_wait"] - ci_low,
                    thickness=1.4,
                    width=6,
                ),
                marker_color=[SCENARIO_COLOR[name] for name in summary["scenario"]],
                text=[f"{value:.2f}" for value in summary["mean_wait"]],
                textposition="outside",
            )
        )
        fig.update_layout(title="Mean wait per car", yaxis_title="Minutes", xaxis_title="")
        _apply(fig)
        fig.update_yaxes(range=[0, float(ci_high.max()) * 1.28])
        st.plotly_chart(fig, width="stretch")
    with side:
        rows = pd.DataFrame(study["rows"])
        base_rows = rows[rows["scenario"] == "Base"]
        pumps = list(PUMPS)
        fig = go.Figure(
            go.Bar(
                x=pumps,
                y=[base_rows[f"util_{pump}"].mean() for pump in pumps],
                marker_color=[COLORS[pump] for pump in pumps],
                text=[f"{base_rows[f'util_{pump}'].mean():.0%}" for pump in pumps],
                textposition="outside",
            )
        )
        fig.update_layout(title="Base station utilization", yaxis_title="Busy fraction", yaxis_tickformat=".0%")
        _apply(fig, 380)
        fig.update_yaxes(range=[0, 1.15])
        st.plotly_chart(fig, width="stretch")

    left, right = st.columns(2)
    with left:
        fig = go.Figure()
        example = study["example"]["cars"]
        running = pd.Series([car.wait for car in example]).expanding().mean()
        fig.add_scatter(x=list(range(1, len(running) + 1)), y=running, name="Running mean wait", line=dict(color=ACCENT, width=2))
        fig.add_hline(y=float(running.iloc[-1]), line_dash="dot", line_color="#94a3b8", annotation_text="this run")
        fig.update_layout(title="Waiting time settling over one replication", xaxis_title="Car number", yaxis_title="Minutes")
        _apply(fig)
        fig.update_yaxes(rangemode="tozero")
        st.plotly_chart(fig, width="stretch")
    with right:
        labels = []
        theoretical = []
        experimental = []
        for category in CATEGORIES:
            labels.append(f"Service {category}")
            theoretical.append(study["theoretical_service"][category])
            experimental.append(base_rows[f"service_{category}"].mean())
        labels.append("Inter-arrival")
        theoretical.append(study["theoretical_interarrival"])
        experimental.append(base_rows["interarrival_mean"].mean())
        fig = go.Figure()
        fig.add_bar(name="Theoretical", x=labels, y=theoretical, marker_color="#64748b")
        fig.add_bar(name="Experimental", x=labels, y=experimental, marker_color=ACCENT)
        fig.update_layout(barmode="group", title="Distribution check", yaxis_title="Minutes")
        _apply(fig)
        st.plotly_chart(fig, width="stretch")

    history = pd.DataFrame(study["example"]["history"])
    fig = go.Figure()
    for pump in PUMPS:
        fig.add_scatter(
            x=history["time"],
            y=history[pump],
            name=f"{pump} queue",
            line=dict(color=COLORS[pump], shape="hv", width=2),
        )
    fig.update_layout(title="Queue length in the first base-case replication", xaxis_title="Minute", yaxis_title="Cars waiting")
    _apply(fig, 340)
    st.plotly_chart(fig, width="stretch")

    shown = study["example"]["cars"][:40]
    fig = go.Figure()
    for category in CATEGORIES:
        subset = [car for car in shown if car.category == category]
        fig.add_bar(
            name=f"Category {category}",
            orientation="h",
            y=[car.pump for car in subset],
            x=[car.service for car in subset],
            base=[car.start for car in subset],
            marker_color=COLORS[category],
            hovertext=[f"{car.category} arrived {car.arrival:.0f}, waited {car.wait:.0f}" for car in subset],
            hoverinfo="text",
        )
    fig.update_layout(barmode="overlay", title="Who is at which pump (first 40 cars)", xaxis_title="Minute", yaxis_title="")
    _apply(fig, 320)
    st.plotly_chart(fig, width="stretch")

    with st.expander("Routing rules and the numbers behind the charts"):
        st.markdown(
            """
            - **A (20%)** can only use 95. Service time is 1, 2, or 3 minutes.
            - **B (35%)** uses 90 unless more than 3 cars are already waiting there, then it pays for 95.
            - **C (45%)** uses gas unless more than 4 cars are waiting there, then it uses 90.
              Category C service time is 3, 5, or 7 minutes.
            - Inter-arrival time is 0, 1, 2, or 3 minutes. The theoretical mean is **1.78**, not the 2.03 printed in the original write-up.
            - Waiting time averages include cars that did not wait. Idle time is the share of pump-minutes with nobody in service.
            """
        )
        table = summary.copy()
        table["95% CI"] = table["wait_ci"].apply(lambda pair: f"{pair[0]:.2f} – {pair[1]:.2f}")
        st.dataframe(
            table[["scenario", "mean_wait", "95% CI", "mean_reduction"]],
            hide_index=True,
            width="stretch",
        )
        log = pd.DataFrame(car.as_dict() for car in study["example"]["cars"])
        st.download_button(
            "Download first replication (CSV)",
            log.to_csv(index=False).encode(),
            file_name="petrol_replication.csv",
            mime="text/csv",
        )


def inventory_page() -> None:
    st.title("Hospital stockroom")
    st.caption("Working stock on the first floor, reserve in the basement, and a review period that orders too late or too often.")

    with st.form("stock_form"):
        a, b, c, d = st.columns(4)
        days = a.number_input("Days", min_value=30, max_value=1000, value=180, step=30)
        review = b.number_input("Review period to inspect", min_value=2, max_value=14, value=6, step=1)
        basement = c.number_input("Basement target", min_value=5, max_value=200, value=30, step=5)
        floor = d.number_input("First-floor target", min_value=1, max_value=50, value=10, step=1)
        e, f, g, h = st.columns(4)
        replications = e.number_input("Replications", min_value=5, max_value=100, value=30, step=5)
        holding = f.number_input("Holding cost / unit-day", min_value=0.0, value=1.0, step=0.5)
        shortage_cost = g.number_input("Shortage cost / unit", min_value=0.0, value=20.0, step=5.0)
        order_cost = h.number_input("Cost per order", min_value=0.0, value=25.0, step=5.0)
        seed = st.number_input("Random seed", min_value=0, max_value=10_000, value=331, step=1)
        run = st.form_submit_button("Run study", type="primary", width="stretch")

    signature = (
        int(days),
        int(review),
        int(basement),
        int(floor),
        int(replications),
        float(holding),
        float(shortage_cost),
        float(order_cost),
        int(seed),
    )
    if run or "stock" not in st.session_state:
        with st.spinner("Comparing review periods on shared demand…"):
            periods = sorted(set(range(2, 13)) | {int(review)})
            st.session_state.stock = compare_review_periods(
                days=int(days),
                max_basement=int(basement),
                max_first_floor=int(floor),
                periods=periods,
                replications=int(replications),
                seed=int(seed),
                holding=float(holding),
                shortage_cost=float(shortage_cost),
                order_cost=float(order_cost),
            )
            st.session_state.stock_inputs = signature

    study = st.session_state.stock
    chosen = int(st.session_state.stock_inputs[1])
    summary = pd.DataFrame(study["summary"]).sort_values("review_period")
    picked = summary.loc[summary["review_period"] == chosen].iloc[0]
    best_period = int(study["best_period"])
    path = simulate_inventory(
        days=len(study["demands"]),
        review_period=chosen,
        max_basement=int(st.session_state.stock_inputs[2]),
        max_first_floor=int(st.session_state.stock_inputs[3]),
        demands=study["demands"],
        lead_times=list(study["lead_times"]),
    )

    st.markdown(
        f"<div class='banner'>The lowest-cost review period in this experiment is "
        f"<strong>every {best_period} days</strong>, at about "
        f"<strong>{study['best']['mean_cost']:.0f}</strong> "
        f"(holding {study['costs']['holding']:.0f} / unit-day, "
        f"shortage {study['costs']['shortage']:.0f} / unit, "
        f"order {study['costs']['order']:.0f}). "
        f"The period you are inspecting, every {chosen} days, fills "
        f"<strong>{picked['mean_fill_rate']:.1%}</strong> of demand.</div>",
        unsafe_allow_html=True,
    )

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Fill rate", f"{picked['mean_fill_rate']:.1%}")
    m2.metric("Shortage days", f"{picked['mean_shortage_days']:.1f}")
    m3.metric("On-hand, both levels", f"{picked['mean_first_floor'] + picked['mean_basement']:.1f}")
    m4.metric("Mean cost", f"{picked['mean_cost']:.0f}")

    left, right = st.columns(2)
    with left:
        colors = ["#e3a008" if int(period) == best_period else "#334155" for period in summary["review_period"]]
        cost_low = summary["cost_ci"].map(lambda pair: pair[0])
        cost_high = summary["cost_ci"].map(lambda pair: pair[1])
        error_plus = cost_high - summary["mean_cost"]
        error_minus = summary["mean_cost"] - cost_low
        fig = go.Figure(
            go.Bar(
                x=summary["review_period"].astype(str),
                y=summary["mean_cost"],
                marker_color=colors,
                error_y=dict(type="data", array=error_plus, arrayminus=error_minus, thickness=1.2, width=5),
            )
        )
        fig.update_layout(title="Cost by review period (gold is cheapest)", xaxis_title="Review every N days", yaxis_title="Mean cost")
        _apply(fig)
        st.plotly_chart(fig, width="stretch")
    with right:
        fig = go.Figure()
        fig.add_scatter(
            x=summary["review_period"],
            y=summary["mean_fill_rate"],
            name="Fill rate",
            mode="lines+markers",
            line=dict(color="#22c55e", width=2),
        )
        shortage_scale = float(summary["mean_shortage_days"].max()) or 1.0
        fig.add_scatter(
            x=summary["review_period"],
            y=summary["mean_shortage_days"] / shortage_scale,
            name="Shortage days (scaled)",
            mode="lines+markers",
            line=dict(color="#f97316", width=2),
        )
        fig.update_layout(title="Service gets worse as orders get rarer", xaxis_title="Review every N days", yaxis_title="Fill rate, and shortage days scaled to 1")
        _apply(fig)
        st.plotly_chart(fig, width="stretch")

    daily = pd.DataFrame(path.days)
    fig = go.Figure()
    fig.add_scatter(x=daily["day"], y=daily["first_floor"], name="First floor", line=dict(color="#3b82f6", width=2))
    fig.add_scatter(x=daily["day"], y=daily["basement"], name="Basement", line=dict(color="#22c55e", width=2))
    fig.update_layout(
        title=f"Sample path, review every {chosen} days",
        xaxis_title="Day",
        yaxis_title="Units on hand",
    )
    _apply(fig, 360)
    st.plotly_chart(fig, width="stretch")

    check_l, check_r = st.columns(2)
    with check_l:
        fig = go.Figure(
            go.Bar(
                x=["Theoretical", "This sample"],
                y=[study["theoretical_demand"], path.experimental_demand],
                marker_color=["#64748b", ACCENT],
                text=[f"{study['theoretical_demand']:.2f}", f"{path.experimental_demand:.2f}"],
                textposition="outside",
            )
        )
        fig.update_layout(title="Demand (boxes per day)", yaxis_title="Boxes")
        _apply(fig, 320)
        fig.update_yaxes(range=[0, max(study["theoretical_demand"], path.experimental_demand) * 1.35])
        st.plotly_chart(fig, width="stretch")
    with check_r:
        fig = go.Figure(
            go.Bar(
                x=["Theoretical", "Orders in this sample"],
                y=[study["theoretical_lead_time"], path.experimental_lead_time],
                marker_color=["#64748b", "#a78bfa"],
                text=[f"{study['theoretical_lead_time']:.2f}", f"{path.experimental_lead_time:.2f}"],
                textposition="outside",
            )
        )
        fig.update_layout(title="Lead time (days)", yaxis_title="Days")
        _apply(fig, 320)
        top = max(study["theoretical_lead_time"], path.experimental_lead_time, 1) * 1.35
        fig.update_yaxes(range=[0, top])
        st.plotly_chart(fig, width="stretch")

    with st.expander("How the stockroom is simulated"):
        st.markdown(
            """
            Each morning, orders that are due are added to the basement. Demand is drawn from
            1–5 boxes. It is filled from the first floor, then the basement. Anything still short
            is lost and counted. The first floor is then topped back up from the basement.

            On every review day the basement orders enough to bring **on-hand plus pipeline**
            back to its target. A lead time of 1, 2, or 3 days means the boxes arrive at the
            start of that later day, not during the review. Policies are compared on the same
            demand draws, so a lower cost is not an accident of a quieter month.

            The original script delivered the order on the review day itself, and its search
            over review periods kept using the last day of the main loop. Both of those are
            fixed here. The written brief in the course PDF covers the petrol station only;
            this stockroom follows that script's demand and lead-time tables.
            """
        )
        show = summary.copy()
        show["95% CI"] = show["cost_ci"].apply(lambda pair: f"{pair[0]:.0f} – {pair[1]:.0f}")
        st.dataframe(
            show[["review_period", "mean_cost", "95% CI", "mean_fill_rate", "mean_shortage_days", "mean_orders"]],
            hide_index=True,
            width="stretch",
        )
        st.download_button(
            "Download sample path (CSV)",
            daily.to_csv(index=False).encode(),
            file_name="inventory_path.csv",
            mime="text/csv",
        )


def about_page() -> None:
    st.title("About this lab")
    st.markdown(
        """
        OpsSim Lab is a small operations-research project: two discrete simulations,
        a decision at the end of each, and enough replications to tell a real effect
        from noise.

        ### Petrol station
        Cars arrive with a short inter-arrival distribution and join one of three pumps.
        Category decides the fuel, and two categories will switch pumps when the preferred
        queue is already long. The question from the brief is practical: if the station
        can install **one** extra pump, should it be 95, 90, or gas?

        ### Hospital stockroom
        A two-bin inventory system. The first floor is the working stock and the basement
        is the reserve. Replenishment uses a periodic-review, order-up-to policy with a
        random lead time. The question is which review period is cheapest once holding,
        shortage, and ordering costs are all counted.

        ### What makes the numbers trustworthy
        - Event-driven pumps. A car starts service when a pump is free, not when a global clock jumps by a service time.
        - Waiting averages include the cars that walked straight up to a free pump.
        - An extra pump is judged on the **same** arrivals as the base station.
        - Inventory orders arrive after their lead time.
        - Each chart's bar is a mean across replications, with a 95% confidence interval.

        The models started as a DS331 Systems Modeling and Simulation course project
        (Rana Abdelaziz Ali, Retaj Mohammed El-Nady, Hassan Ashraf Mofreh). This
        repository is a reimplementation aimed at a portfolio: corrected logic, tests,
        and a dashboard.
        """
    )
    st.subheader("Run it locally")
    st.code(
        "python -m venv .venv\n"
        ".venv\\Scripts\\activate\n"
        "pip install -r requirements.txt\n"
        "streamlit run app.py\n"
        "pytest\n"
        "python -m opsim",
        language="powershell",
    )


page = st.sidebar.radio("Case", ["Petrol station", "Hospital stockroom", "About"], label_visibility="collapsed")
st.sidebar.markdown("### OpsSim Lab")
st.sidebar.caption("Queueing and inventory, with the decision written on the chart.")
st.sidebar.divider()
st.sidebar.markdown(
    "Change the inputs, then **Run study**. "
    "The seed is there so a result you put in a README can be reproduced."
)

if page == "Petrol station":
    petrol_page()
elif page == "Hospital stockroom":
    inventory_page()
else:
    about_page()
