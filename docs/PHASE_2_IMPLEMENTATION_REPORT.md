# Phase 2 Implementation Report — Reroute AI

**Phase:** Phase 2 — Computational Intelligence, Constraint Optimization, Disruption Recovery & Scenario Simulation  
**Status:** Complete & Validated  
**Date:** 2027-01-01  

---

## 1. Modules Implemented

- **Dependencies:** Installed `ortools==9.15.6755` and `pytest-cov==7.1.0` in `backend/.venv` and pinned in `backend/requirements.txt`.
- **TravelTimeMatrix (`backend/app/core/travel_matrix.py`):** Asymmetric pairwise travel-time matrix with configurable road detour factor (`1.35` regional), speed (`35 km/h`), transition buffer (`10 min`), conservative ceiling rounding, `0 min` self-travel/identical locations, explicit `available=False` for missing coordinates, `estimated` provenance, and `RoutingProvider` protocol for Phase 5 OSRM integration.
- **Expanded Kerala Catalog (`backend/app/db/seed_demo.py`):** Expanded from 10 to **22 curated Kerala activities** across Kochi, Munnar, Alleppey, and Varkala (indoor/outdoor, weather-sensitive, free, low-cost, short/long durations, and 8 indoor backup candidates) while preserving the exact `INR 37,500` budget and `INR 33,600` baseline expenditure.
- **CP-SAT Itinerary Optimizer (`backend/app/core/optimizer.py`):** Google OR-Tools CP-SAT solver with separated prechecks, per-day `AddCircuit` sequence-dependent travel-time formulation (acyclic open-path propagation), integer minor-unit budget & reserve constraints, minimum-change recovery penalties, and explicit `OPTIMAL` / `FEASIBLE` / `INFEASIBLE` / `UNKNOWN` / `MODEL_INVALID` status handling.
- **Independent Constraint Validator (`backend/app/core/validator.py`):** Independently validates all 12 hard constraints on extracted or manually constructed schedules.
- **Disruption Analyzer (`backend/app/services/disruption_analyzer.py`):** Handles all 8 disruption types, updating arrival/departure anchors and distinguishing advisory weather risks from confirmed closures.
- **Minimum-Change Recovery Engine (`backend/app/services/recovery_engine.py`):** Runs on isolated snapshots, creates `PENDING` proposals, and leaves active state untouched until approved.
- **Itinerary Comparison Engine (`backend/app/services/itinerary_comparison.py`):** Diffs preserved, rescheduled, replaced, removed, and added activities without double-counting.
- **What-If Simulation Engine (`backend/app/services/simulation_engine.py`):** Isolated snapshot execution storing `SimulationResult` (`active_state_modified = False`).
- **Proposal Approval & Versioning (`backend/app/services/proposal_service.py`):** Atomic transaction enforcing trip ownership, `base_version_id` optimistic locking, constraint-fingerprint drift detection, revalidation, immutable version activation, and `DecisionLog` recording.
- **Phase 2 REST Endpoints (`backend/app/api/v1/router.py`):** 9 new endpoints running CPU-bound solver work via `run_in_threadpool`.

---

## 2. Exact Test & Coverage Results

Command: `.\.venv\Scripts\python.exe -m pytest -v --cov=app --cov-branch --cov-report=term-missing`
- **Result:** **24 passed, 0 failed** in `45.87s` (1 pre-existing Starlette `TestClient` `BlockingPortal` deprecation warning inside `starlette==0.41.3`).
- **Overall Coverage:** **91% combined** (`2259` statements, `137` missed → **93.94% statement coverage**; `500` branches, `95` partial/missed → **81.00% branch coverage**).
- **Computational Intelligence (`app/core/`):** `budget.py` 89%, `health_score.py` 91%, `optimizer.py` 90%, `travel_matrix.py` 90%, `validator.py` 85%.
- **Recovery & Simulation (`app/services/`):** `recovery_engine.py` 100%, `simulation_engine.py` 100%, `itinerary_comparison.py` 97%, `proposal_service.py` 82%, `disruption_analyzer.py` 81%.

---

## 3. Known Limitations & Remaining Risks

- At $N = 30$ activities across 5 days with single-worker deterministic settings (`num_search_workers = 1`), CP-SAT hits the 5s timeout with `UNKNOWN`. Interactive workflows should keep `candidate_limit <= 20` (which solves in `0.1s–5.2s`).
- Live OSRM routing and Open-Meteo weather are deferred to later phases; all current travel estimates are explicitly tagged `estimated` (Haversine fallback).
- LLM orchestrator and 6-screen Next.js frontend remain deferred to Phases 3 and 4.
