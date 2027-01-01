# Phase 2.1 Refinement Report — Reroute AI

**Phase:** Phase 2.1 — Optimization Correctness & Performance Refinement  
**Status:** Complete & Validated  
**Date:** 2027-01-01  

---

## 1. Root-Cause Audit Findings (Task 1)

1. **Why Scenario A & B Added 8 Unrelated Activities:**  
   In Phase 2, the recovery objective rewarded every activity with `100 * preference_score` (`5,000–8,500`) while penalizing new additions by only `150`, creating a net `+4,850` to `+8,350` incentive to pack every remaining free/cheap catalog item into the 5-day schedule.
2. **Why Day 4 `Kerala Kathakali Centre Evening Show` Was Replaced in Both Scenarios:**  
   In the Phase 1 curated Kerala demo seed (`seed_demo.py`), `train_out` departs at `18:30` (`1110 min`), giving a 90-minute boarding cutoff (`day_end_min[4] = 1020 min` / `17:00`). However, the curated Day 4 Kathakali show was placed at `1020–1110 min` (`17:00–18:30`). When CP-SAT enforced the departure buffer, that slot was infeasible, forcing Stage 1 to escalate to Stage 3 and replace/remove the Day 4 evening item.
3. **Why Scenario B Replaced 2 Day-1 Activities:**  
   Passing `affected_day_index=1, confirmed_closure=True` without `target_id` closed all outdoor activities on Day 1 (`Munnar Tea Plantation` + `Mattupetty Dam`).

---

## 2. Implemented Refinements

- **Separated Planning vs. Recovery Objectives (`backend/app/core/optimizer.py`):**
  - `INITIAL` mode enforces travel-pace density caps (`relaxed <= 2/day`, `moderate <= 3/day`, `packed <= 4/day`).
  - `MINIMUM_CHANGE_RECOVERY` mode enforces $\sum_{j \notin O} y_j \le \sum_{i \in O} (1 - y_i) + \text{filtered\_out\_origs}$ when `allow_expansion=False`, preventing unrelated additions, and uses hierarchical retention rewards (`reward_retain_original = 100,000`, `reward_same_day = 20,000`, `penalty_shift_per_min = 5`, replacement relevance `500 + preference_score`).
- **3-Stage Local-First Recovery (`backend/app/services/recovery_engine.py`):**
  - Stage 1 (`stage_1_local_repair`) → Stage 2 (`stage_2_impacted_days_relaxed`) → Stage 3 (`stage_3_global_minimum_change`) under a shared total `timeout_seconds` budget.
- **Performance Optimizations (`optimizer.py`):**
  - Pre-solve filtering of unavailable, time-impossible, and budget-impossible non-original candidates.
  - Impossible-arc pruning in `AddCircuit` (`eff_open_i + dur_i + travel(i, j) + dur_j <= eff_close_j`).
  - Warm-start solution hints (`model.add_hint`) for original assignments.
- **Budget Consistency (`backend/app/core/budget.py`, `schemas/budget.py`):**
  - Added `protected_emergency_reserve_minor`, `discretionary_remaining_minor`, `minimum_unavoidable_expenditure_minor`, and `constraint_shortfall_minor`.

---

## 3. Before vs. After Comparison (Kerala Scenarios A, B, C)

| Metric | Scenario A (Before) | Scenario A (After) | Scenario B (Before) | Scenario B (After) | Scenario C (Before) | Scenario C (After) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Original Activities | 8 | **8** | 8 | **8** | 8 | **8** |
| Revised Activities | 16 | **8** | 16 | **8** | 0 | **0** |
| Unchanged (`preserved`) | 4 | **5** | 4 | **5** | 0 | **0** |
| Rescheduled | 3 | **2** | 1 | **1** | 0 | **0** |
| Replaced | 1 | **0** | 3 | **1** | 0 | **0** |
| Removed | 0 | **1** | 0 | **1** | 0 | **0** |
| Unrelated New Additions | 8 | **0** | 8 | **0** | 0 | **0** |
| Retention (%) | 87.5% | **87.5%** | 62.5% | **75.0%** | 0% | **0%** |
| Total Expenditure (INR) | 34,925 | **33,850** | 34,325 | **34,000** | 30,000 | **30,000** |
| Discretionary Remaining (INR) | 75 | **1,150** | 675 | **1,000** | N/A | **N/A** |
| Solver Status | `OPTIMAL` | **`OPTIMAL`** | `FEASIBLE` | **`OPTIMAL`** | `INFEASIBLE` | **`INFEASIBLE`** |
| Total Recovery Time (ms) | ~500 | **1322.28** | ~5000 | **1795.51** | ~234 | **243.29** |
| Independent Validation | `True` (0 viol) | **`True` (0 viol)** | `True` (0 viol) | **`True` (0 viol)** | `False` | **`False`** |

---

## 4. Test & Coverage Results

Command: `.\.venv\Scripts\python.exe -m pytest -v --cov=app --cov-branch --cov-report=term-missing`
- **Result:** **31 passed, 0 failed** in `30.57s` (including all 10 new Phase 2.1 regression tests).
- **Statement Coverage:** **94.47%** (`2351` statements, `130` missed).
- **Branch Coverage:** **82.42%** (`546` branches, `96` partial/missed).
- **Combined `pytest-cov` Score:** **91%**.
