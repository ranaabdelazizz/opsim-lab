# OpsSim Lab

Two operations simulations with a decision at the end of each one.

A petrol station wants to know **which extra pump** cuts waiting time. A hospital stockroom wants to know **how often to reorder**. Both answers come from a discrete-event (or day-by-day) simulation, repeated on shared random draws, with a 95% confidence interval — not from a single lucky run.

The models started as a DS331 Systems Modeling and Simulation course project by Rana Abdelaziz Ali, Retaj Mohammed El-Nady, and Hassan Ashraf Mofreh. This repository is a reimplementation: the queue and the inventory lead time follow the brief, the experiments are paired, and the result is a dashboard you can rerun.

## A result you can cite

Seed `331`. Petrol: 200 cars × 40 replications. Stockroom: 180 days × 30 replications, basement target 30, first floor 10.

| Station | Mean wait | 95% CI |
| --- | ---: | --- |
| Base (one pump each) | 7.95 min | 7.50 – 8.39 |
| Extra 95 | 7.86 min | 7.42 – 8.31 |
| Extra 90 | 6.48 min | 6.18 – 6.78 |
| **Extra gas** | **0.83 min** | 0.74 – 0.91 |

Extra gas won all 40 paired replications. Category C is 45% of cars and takes about 5.2 minutes to fuel, so the gas pump is the bottleneck. Adding 95 barely moves the station average.

| Review every | Mean cost | Fill rate | Shortage days |
| --- | ---: | ---: | ---: |
| 6 days | 5,464 | 100% | 0.0 |
| **10 days** | **3,801** | 95.3% | 11.3 |
| 12 days | 4,651 | 80.8% | 39.1 |

Cost is holding (1 per unit-day) + shortage (20 per unit) + 25 per order. Ordering every 10 days is the cheapest point in the 2–12 day range: shorter cycles pay for stock you do not need, longer cycles start missing demand. `python -m opsim` reprints both tables.

## Run it

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Tests and the text report:

```powershell
pytest
python -m opsim
```

Python 3.10 or newer. The dashboard opens in a browser. Change the inputs and press **Run study**. The seed is fixed so a screenshot matches a later run.

## What each study is doing

**Petrol station.** Cars arrive 0–3 minutes apart (mean 1.78). Category A (20%) can only use 95. Category B (35%) uses 90 unless more than 3 cars are already waiting, then it switches to 95. Category C (45%) uses gas unless more than 4 cars are waiting, then it switches to 90. A and B take 1, 2, or 3 minutes (mean 2.3). C takes 3, 5, or 7 minutes (mean 5.2). Each fuel has its own queue. An “extra pump” is a second server on that fuel, judged against the base station on the **same** arrivals.

**Hospital stockroom.** Demand is 1–5 boxes a day (mean 3.15). It is filled from the first floor, then the basement; the rest is lost. The first floor is topped up from the basement the same day. Every review day the basement orders enough that on-hand plus pipeline equals its target. Lead time is 1, 2, or 3 days (mean 1.9), and the delivery shows up on a later morning.

## Why this is not the original script

The course scripts were the starting point. A few things in them do not match the brief, and the numbers above depend on the fixes:

- The petrol clock advanced by a full service time while it was still serving the queue, so waits and idle time were not a real queue.
- Category C was sent to gas every time. The brief has it switch to 90 when that queue is long.
- Waiting averages dropped the cars that did not wait, which pulls the mean up.
- A replenishment order was added to the basement on the review day. Lead time never delayed it.
- The search over review periods kept testing the last day of the outer loop, so every candidate period was the same policy.

The theoretical inter-arrival mean is 1.78 minutes and category C’s service mean is 5.2. The write-up’s 2.03 and 5.1 are arithmetic slips; the dashboard uses the sums of the probability tables.

## Layout

```
app.py                 Streamlit dashboard
opsim/petrol.py        Pump queues and the extra-pump study
opsim/inventory.py     Two-level stockroom and the review-period study
opsim/cli.py           Same headlines, printed
tests/                 Hand-checked queues, lead time, and paired seeds
```

## License

MIT. See [LICENSE](LICENSE).
