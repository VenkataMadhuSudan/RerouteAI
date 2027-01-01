# Disruption Recovery Design — Reroute AI

## 1. Overview
The **Minimum-Change Disruption Recovery Engine** (`backend/app/services/recovery_engine.py`) repairs disrupted itineraries while preserving unaffected activities and fixed bookings, validating every proposed change, and never mutating the active `ItineraryVersion` without explicit user approval.

---

## 2. Supported Disruption Types (8)
Implemented in `backend/app/services/disruption_analyzer.py`:
1. `transport_delay`: Shifts Day 0 arrival anchor (`end_at + delay + 60m buffer`) or last-day departure anchor; identifies affected vs. unaffected activities.
2. `transport_cancellation`: Flags non-refundable costs and Day 0 impacts while preserving later days.
3. `activity_cancellation`: Marks target activity unavailable and computes cost delta.
4. `venue_closure`: Marks closed venue unavailable on affected days.
5. `weather_disruption`: Explicitly distinguishes **advisory risks** (`confirmed_closure=False`, flags outdoor items without forced cancellation) from **confirmed closures** (`confirmed_closure=True`, excludes affected outdoor items and enables indoor backup selection).
6. `budget_reduction`: Computes shortfall against projected expenditure without deleting existing expenses.
7. `activity_overrun`: Flags downstream same-day impacts.
8. `preference_change`: Updates interest weights for flexible re-scoring.

---

## 3. Minimum-Change Recovery Workflow
1. Reconstruct active `TripDigitalTwinSnapshot` from SQLite.
2. Deep-copy into an isolated working snapshot (`clone_snapshot()`).
3. Run `DisruptionAnalyzer.analyze(working, event)`.
4. Build `OptimizationProblem` via `ProblemBuilder.build(...)` (prevents double-counting between activity expenses and scheduled activities; excludes `emergency_reserve` from expenditure).
5. Run `CPSATItineraryOptimizer` in `MINIMUM_CHANGE_RECOVERY` mode with hierarchical change penalties:
   - Remove original activity: `5000`
   - Change assigned day: `2000`
   - Shift start time: `2` per minute
   - Add new activity: `150`
6. Independently validate via `ConstraintValidator` (12 checks).
7. Compare original vs. proposed via `ItineraryComparisonEngine` (no double-counting of replacements).
8. Persist a `PENDING` `Proposal` with `base_version_id` and `constraint_fingerprint` — **active itinerary remains untouched**.
9. If `INFEASIBLE` or `UNKNOWN`, return diagnostics and relaxation suggestions without fabricating a schedule.

---

## 4. Atomic Proposal Approval & Stale Protection
Implemented in `backend/app/services/proposal_service.py`:
- Verifies `proposal.trip_id == trip_id`, `proposal.status == "pending"`, `proposal.base_version_id == trip.active_version_id`, and `constraint_fingerprint` (budget/travellers unchanged).
- Any mismatch marks the proposal `STALE` and returns `409 Conflict`.
- Revalidates proposed activities via `ConstraintValidator`, then atomically creates a new immutable `ItineraryVersion`, activates it, marks `Proposal` `APPROVED`, and writes a `DecisionLog` entry in one SQLite transaction.
