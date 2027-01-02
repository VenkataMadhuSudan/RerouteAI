# API Contracts — Reroute AI

**Base URL:** `http://localhost:8000/api/v1`  
**Format:** JSON (validated by Pydantic v2)

---

## 1. Error Response Envelope

All non-2xx responses return a consistent structured envelope:

```json
{
  "error": {
    "code": "INFEASIBLE_SCHEDULE | STALE_PROPOSAL | VALIDATION_ERROR | LLM_UNAVAILABLE | NOT_FOUND",
    "message": "Human-readable explanation of what failed.",
    "details": {}
  }
}
```

---

## 2. Core Endpoints

### 2.1 Health & Demo Bootstrap
- `GET /health` → `200 OK` `{ "status": "ok", "llm_configured": true, "db": "connected" }`
- `POST /demo/kerala` → `201 Created`  
  Creates (or resets) the 5-day Hyderabad → Kerala demo trip (5 travellers, INR 37,500 budget, train + affordable stay + initial CP-SAT optimized itinerary) tagged `is_demo: true`. Returns full `TripDigitalTwinResponse`.

### 2.2 Trip Digital Twin CRUD
- `GET /trips` → Lists all trips with summary metadata (`id`, `title`, `dates`, `health_score`, `is_demo`).
- `POST /trips` → Creates a new trip from Wizard inputs (`origin`, `destination`, `start_date`, `end_date`, `num_travellers`, `total_budget_inr`, `preferences`) and runs initial CP-SAT itinerary generation.
- `GET /trips/{trip_id}` → Returns full `TripDigitalTwinResponse`:
  - `trip`, `active_version`, `scheduled_activities`, `transport_legs`, `accommodations`, `budget_summary`, `health_score`, `active_disruptions`, `backup_recommendations`.
- `PATCH /trips/{trip_id}/constraints` → Updates budget, traveller count, or activity `is_locked` status; runs `ConstraintValidator` + recalculates `health_score`.
- `GET /trips/{trip_id}/versions/{version_id}` → Retrieves a historical `ItineraryVersion` for comparison.

### 2.3 Optimization & Validation
- `POST /trips/{trip_id}/optimize` → Runs CP-SAT optimizer on current constraints. Accepts optional `create_proposal: bool = false`; when `true` and a valid `OPTIMAL`/`FEASIBLE` schedule is produced, persists a `PENDING` `Proposal` and returns `proposal_id` on `OptimizationResult` for explicit user activation via `POST /trips/{trip_id}/proposals/{proposal_id}/approve`.
- `POST /trips/{trip_id}/validate` → Runs independent `ConstraintValidator` on the active itinerary and returns `ValidationResult`.

### 2.4 Disruption Recovery (Flagship)
- `POST /trips/{trip_id}/disruptions/recover`  
  **Request:**
  ```json
  {
    "disruption_type": "transport_delay | activity_cancellation | venue_closure | weather_disruption | budget_reduction | duration_overrun | preference_change",
    "parameters": {
      "delay_minutes": 360,
      "target_id": "leg_train_1",
      "description": "Train 17230 Sabari Express delayed by 6 hours"
    }
  }
  ```
  **Response (`200 OK`):**
  - `disruption_id`
  - `impact_analysis`: `{ directly_affected, indirectly_affected, preserved_locked_items }`
  - `proposal`: `{ proposal_id, base_version_id, status: "pending", proposed_schedule, diff, budget_impact, validation_result, explanation, decision_record_id }`
  - *(If infeasible, returns `422 Unprocessable Entity` with `code: "INFEASIBLE_SCHEDULE"` and `details.infeasibility_report` — never a fake schedule.)*

### 2.5 What-If Simulation Laboratory
- `POST /trips/{trip_id}/simulate`  
  **Request:** Same schema as disruption recovery (plus multi-constraint overrides like `new_budget_inr`, `weather_override`).  
  **Response (`200 OK`):**
  - `simulation_id` (ephemeral or tagged `simulated`, **zero mutation** to active itinerary)
  - `comparison`: `{ total_cost_before, total_cost_after, remaining_budget_before, remaining_budget_after, activities_preserved, activities_removed, activities_added, schedule_changes, travel_duration_delta_min, constraint_violations, booking_impact }`
  - `can_promote`: `boolean`

### 2.6 Proposal Approval & Rejection
- `POST /trips/{trip_id}/proposals/{proposal_id}/approve`  
  **Request:** `{ "base_version_id": 1 }`  
  **Behavior:** Checks `trip.active_version_id == base_version_id` (returns `409 Conflict` if stale). Atomically creates new `ItineraryVersion`, updates `DecisionRecord.approval_status = "approved"`, and returns updated `TripDigitalTwinResponse`.
- `POST /trips/{trip_id}/proposals/{proposal_id}/reject`  
  Marks proposal `rejected` and updates `DecisionRecord`.

### 2.7 AI Travel Assistant
- `POST /trips/{trip_id}/chat`  
  **Request:** `{ "message": "Our train is delayed by 6 hours. Repair Day 1 without touching our houseboat." }`  
  **Response (`200 OK`):**
  ```json
  {
    "reply": "...",
    "tools_executed": ["get_trip_state", "analyze_disruption_impact", "run_cp_sat_optimizer", "validate_itinerary_constraints", "create_change_proposal"],
    "proposal_id": "prop_123",
    "decision_record_id": "dec_456",
    "provenance": ["curated", "estimated"]
  }
  ```

### 2.8 Decision History & Health
- `GET /trips/{trip_id}/decisions` → Chronological list of `DecisionRecord` items.
- `GET /trips/{trip_id}/health` → Detailed `TripHealthScore` breakdown and improvement tips.
