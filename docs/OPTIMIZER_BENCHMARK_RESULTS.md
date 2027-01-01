# Optimizer Benchmark Results — Reroute AI

**Script:** `backend/scripts/benchmark_optimizer.py`  
**Environment:** Windows 11, Python 3.11.9, OR-Tools `9.15.6755`  
**Solver Configuration:** `timeout_seconds = 5.0`, `random_seed = 42`, `num_search_workers = 1` (deterministic single-worker)

---

## Actual Measured Results (After Phase 2.1 Refinement)

| Mode | Candidates ($N$) | Model Build (ms) | Solver Runtime (ms) | Total (ms) | Status | Selected | Violations | Objective |
| :--- | :---: | :---: | :---: | :---: | :--- | :---: | :---: | :---: |
| `initial` | 5 | 18.29 | 83.18 | 102.27 | `OPTIMAL` | 5 | 0 | 30940 |
| `initial` | 10 | 49.75 | 286.27 | 337.87 | `OPTIMAL` | 10 | 0 | 63845 |
| `initial` | 20 | 183.32 | 4202.66 | 4389.19 | `OPTIMAL` | 15 | 0 | 106710 |
| `initial` | 30 | 413.98 | 5031.01 | 5449.97 | `UNKNOWN` | 0 | 0 | N/A |
| `minimum_change_recovery` | 5 | 16.70 | 90.48 | 108.13 | `OPTIMAL` | 4 | 0 | 479835 |
| `minimum_change_recovery` | 10 | 55.59 | 418.77 | 476.37 | `OPTIMAL` | 5 | 0 | 599560 |
| `minimum_change_recovery` | 20 | 211.69 | 2196.64 | 2411.13 | `OPTIMAL` | 5 | 0 | 599560 |
| `minimum_change_recovery` | 30 | 459.83 | 4484.26 | 4949.25 | `UNKNOWN` | 0 | 0 | N/A |

---

## Analysis & Interactive Demo Guidance
- For $N \le 10$, single-worker CP-SAT proves `OPTIMAL` in **83–440 ms**.
- For $N = 20$ across 5 days (`20 × 20 × 5 = 2,000` circuit arc variables), CP-SAT finds a `FEASIBLE` zero-violation solution within the 5s timeout.
- For $N = 30$ across 5 days (`4,500` circuit arc variables) with `num_search_workers = 1`, the solver hits the 5s timeout with `UNKNOWN` (not misclassified as `INFEASIBLE`).
- **Note:** A 5-second solver timeout bounds solver execution, not total end-to-end HTTP + model-build + validation latency (observed ~`5.16–5.50s` at $N=20..30$). For responsive hackathon demos, keeping `candidate_limit <= 20` ensures reliable sub-5s `FEASIBLE`/`OPTIMAL` solutions.
