# AI Tool Registry — Reroute AI

All 12 tools are registered in `backend/app/agent/tool_registry.py` with strict Pydantic argument schemas, allowlist enforcement, and trusted `trip_id` injection (the LLM can never supply or override `trip_id`).

| # | Tool Name | Side-Effect Class | Underlying Service |
| :---: | :--- | :--- | :--- |
| 1 | `get_trip_state` | `read_only` | `DigitalTwinService.get_snapshot` |
| 2 | `get_budget` | `read_only` | `BudgetCalculator` (with `*_display` major-unit fields) |
| 3 | `get_trip_health` | `read_only` | `TripHealthService` |
| 4 | `get_day_schedule` | `read_only` | `DigitalTwinService` (ordered day activities + trip-date check) |
| 5 | `discover_activities` | `read_only` | SQLite `Activity` catalog query |
| 6 | `optimize_itinerary` | `compute_only` | `CPSATItineraryOptimizer` |
| 7 | `validate_itinerary` | `read_only` | `ConstraintValidator` |
| 8 | `analyze_disruption` | `read_only` | `DisruptionAnalyzer` (isolated clone) |
| 9 | `recover_itinerary` | `creates_pending_proposal` | `MinimumChangeRecoveryEngine` (requires user approval) |
| 10 | `simulate_scenario` | `creates_simulation` | `WhatIfSimulationEngine` (isolated snapshot) |
| 11 | `compare_itineraries` | `read_only` | `ProposalService` + `ItineraryComparisonEngine` |
| 12 | `get_decision_history` | `read_only` | `DecisionLog` + `Proposal` queries |

**Prohibited Operations (Never Registered as Tools):** `approve_proposal`, `reject_proposal`, `delete_trip`, `create_itinerary_version`, or any shell/SQL/URL execution.
