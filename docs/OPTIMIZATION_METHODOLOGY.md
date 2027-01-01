# Optimization Methodology — Reroute AI

## 1. Solver Choice: Google OR-Tools CP-SAT

Reroute AI uses **Google OR-Tools CP-SAT** (Constraint Programming — Satisfiability) for both initial itinerary generation and minimum-change disruption recovery. CP-SAT is ideal for small-to-medium discrete scheduling problems (5–7 days, 15–40 candidate activities) because it natively handles:
- Conditional intervals (`NewOptionalIntervalVar`)
- Sequence-dependent travel times (`AddCircuit` per day)
- Exact integer arithmetic (minutes since midnight, costs in INR)
- Multi-objective weighted sums (preference vs. travel time vs. schedule stability)
- Mathematically proven `OPTIMAL`, `FEASIBLE`, or `INFEASIBLE` statuses.

---

## 2. Time & Cost Discretization

- **Time:** Discretized into **integer minutes** relative to each day's midnight (`0` to `1440`), or global trip minutes (`day_index * 1440 + minute_of_day`). Using per-day intervals `[0, 1440]` with `day_index` simplifies opening-hour constraints.
- **Cost:** Integer INR (e.g., `37500`). For group trips, `activity_cost_total = cost_per_person * num_travellers` (precomputed deterministically before passing to CP-SAT).

---

## 3. Decision Variables

Let $A = \{1, \dots, N\}$ be the set of candidate activities, $D = \{0, \dots, K-1\}$ be the trip days (e.g., $K=5$), and $V_d$ be the nodes on day $d$ (activities + a synthetic `depot_d` node representing the day's accommodation/start-end anchor).

For each activity $i \in A$ and day $d \in D$:
1. **Selection & Day Assignment:**  
   $x_{i,d} \in \{0, 1\}$ — `1` if activity $i$ is scheduled on day $d$, `0` otherwise.  
   $y_i = \sum_{d \in D} x_{i,d} \in \{0, 1\}$ — `1` if activity $i$ is included in the itinerary.
2. **Timing Variables:**  
   $s_{i,d} \in [0, 1440]$ — start time (minutes from midnight) if $x_{i,d} = 1$.  
   $e_{i,d} = s_{i,d} + \text{dur}_i$ — end time.  
   `interval_{i,d} = NewOptionalIntervalVar(s_{i,d}, dur_i, e_{i,d}, x_{i,d})`
3. **Conditional Sequence (Routing) Variables per Day $d$:**  
   $z_{i,j,d} \in \{0, 1\}$ — `1` if on day $d$, node $j$ is visited immediately after node $i$ (where $i, j \in A \cup \{\text{depot}_d\}$).  
   Self-loop $z_{i,i,d} = 1 - x_{i,d}$ allows unselected activities to be skipped in `AddCircuit(arcs_d)`.

---

## 4. Hard Constraints

1. **Single Assignment:** Each activity is scheduled at most once:  
   $$\sum_{d \in D} x_{i,d} \le 1 \quad \forall i \in A$$
2. **Non-Overlapping Daily Schedule:**  
   $$\text{AddNoOverlap}(\{\text{interval}_{i,d} \mid i \in A\}) \quad \forall d \in D$$
3. **Opening & Closing Hours:**  
   If $x_{i,d} = 1$:  
   $$s_{i,d} \ge \text{open}_i \quad \text{and} \quad e_{i,d} \le \text{close}_i$$
   (And if venue is closed on day $d$'s day-of-week, $x_{i,d} = 0$.)
4. **Trip Dates & Transport Arrival/Departure Bounds:**  
   - Day $0$: $s_{i,0} \ge \text{arrival\_time\_day0} + \text{check\_in\_buffer}$ (when $x_{i,0} = 1$).  
   - Day $K-1$: $e_{i,K-1} \le \text{departure\_time\_last\_day} - \text{boarding\_buffer}$ (when $x_{i,K-1} = 1$).
   - Daily active window: $[480, 1320]$ (08:00 to 22:00) unless overridden.
5. **Conditional Sequence-Dependent Travel Time:**  
   Using `AddCircuit(arcs_d)` on day $d$:  
   For every arc $(i, j)$ with $i \neq j$ and $j \neq \text{depot}_d$:  
   $$z_{i,j,d} = 1 \implies e_{i,d} + \text{travel}(i, j) \le s_{j,d}$$
   For arc $(\text{depot}_d, j)$:  
   $$z_{\text{depot}_d, j, d} = 1 \implies \text{day\_start}_d + \text{travel}(\text{depot}_d, j) \le s_{j,d}$$
   This guarantees travel time is enforced **strictly between actual consecutive activities** in the chosen route.
6. **Total Budget Constraint:**  
   $$\text{FixedCost} + \sum_{i \in A} \text{cost}_i \cdot y_i \le \text{TotalBudget}$$
   where $\text{FixedCost} = \text{TransportCost} + \text{AccommodationCost} + \text{FoodBuffer}$.
7. **Fixed Bookings & Availability:**  
   - If activity $i$ is a locked booking ($i \in L_{\text{fixed}}$) and not cancelled: $x_{i, d_{\text{orig}}} = 1$ and $s_{i, d_{\text{orig}}} = s^{\text{orig}}_i$.  
   - If activity $i$ is unavailable/cancelled (e.g., Scenario B outdoor closure): $y_i = 0$.

---

## 5. Soft Constraints & Objective Function

We maximize a weighted integer objective (scaled by 100 to avoid floats):

$$\max \; Z = w_{\text{pref}} \sum_{i \in A} \text{pref}_i \cdot y_i - w_{\text{travel}} \sum_{d \in D} \sum_{i,j} \text{travel}(i,j) \cdot z_{i,j,d} - w_{\text{cost}} \sum_{i \in A} \text{cost}_i \cdot y_i - w_{\text{bal}} \sum_{d \in D} |\text{count}_d - \bar{c}| + w_{\text{var}} \cdot \text{CategoryDiversity} - w_{\text{change}} \cdot \Delta_{\text{schedule}}$$

### Minimum-Change Disruption Recovery Penalty ($\Delta_{\text{schedule}}$)
During **Disruption Recovery**, we reference the original itinerary $(x^{\text{orig}}_{i,d}, s^{\text{orig}}_{i,d})$:
- **Removed activity penalty:** $+500$ if $y^{\text{orig}}_i = 1$ and $y_i = 0$.
- **Day-shift penalty:** $+200$ if activity $i$ moves from $d_{\text{orig}}$ to $d \neq d_{\text{orig}}$.
- **Time-shift penalty:** $+1$ per minute of $|s_{i,d} - s^{\text{orig}}_i|$ if kept on the same day.
- **Added new activity:** $+50$ small tie-breaker so the solver only adds replacements when needed to fill gaps or restore value.

This ensures unaffected activities stay anchored in place while disrupted slots are cleanly repaired.

---

## 6. Travel-Time Matrix Modelling

- Precomputed before invoking CP-SAT as an $M \times M$ integer matrix (in minutes) over all candidate activities + accommodation hubs.
- **Source Priority:**
  1. SQLite `travel_time_cache` (keyed by rounded lat/lon pairs)
  2. OSRM Table/Route API (with `3s` timeout)
  3. Haversine fallback: $\text{minutes} = \lceil \frac{\text{km}}{35.0} \times 60 \rceil + 10$ (urban/regional buffer).
- Guarantees solver determinism and sub-second execution.

---

## 7. Infeasibility Handling & Diagnostics

If `solver.Solve(model)` returns `INFEASIBLE` or `MODEL_INVALID`:
1. **Never fabricate a schedule.**
2. Run a fast **Diagnostic Relaxation Pass** (or `ConstraintValidator` pre-check) to identify which hard constraint caused infeasibility:
   - *Budget check:* `FixedCost > TotalBudget` (even 0 activities exceeds budget).
   - *Locked booking conflict:* A locked booking overlaps with new arrival time (e.g., 6-hour train delay) or exceeds closing time.
   - *Zero feasible window:* Remaining day window < minimum activity duration + transit.
3. Return structured `InfeasibilityReport(reason, conflicting_items, suggested_relaxations)` to the AI orchestrator and UI.
