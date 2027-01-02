# Requirements Traceability Matrix — Reroute AI

Maps every Core Product Requirement and Innovation Pillar to its responsible module, implementation phase, and acceptance test.

| Req ID | Requirement | Backend / Frontend Module | Phase | Acceptance Test |
| :--- | :--- | :--- | :--- | :--- |
| **FR-01** | Personalized trip creation | `trips` router, `TwinSvc`, `/new` Wizard | P1 / P4 | `test_create_trip_and_demo_seed` |
| **FR-02** | Day-by-day itinerary generation | `CPSATOptimizer`, Timeline UI | P2 / P4 | `test_initial_schedule_feasibility` |
| **FR-03** | Activity scheduling (hours, duration, travel) | `CPSATOptimizer`, `TravelTimeMatrix`, `RoutingService` | P2 / P5.1 | `test_sequence_dependent_travel_time`, `test_osrm_coordinate_order_and_unreachable_preservation` |
| **FR-04** | Route optimization | `CPSATOptimizer` (`AddCircuit`), Leaflet OSRM Map | P2 / P5.1 | `test_route_minimizes_travel_time`, `test_arrival_and_departure_geographical_anchors_and_kerala_baseline` |
| **FR-05** | Transport & accommodation management | `TransportLeg`, `Accommodation` models | P1 | `test_fixed_booking_locks` |
| **FR-06** | Daily & total budget calculation | `BudgetCalculator`, Recharts Analytics | P1 / P4 | `test_deterministic_budget_math` |
| **FR-07** | Dynamic constraint modification | `PATCH /constraints`, `ConstraintValidator` | P2 / P3 | `test_constraint_update_triggers_validation` |
| **FR-08** | Scheduling conflict detection | `ConstraintValidator` | P2 | `test_independent_validator_catches_overlap` |
| **FR-09** | Disruption detection & impact analysis | `DisruptionAnalyzer` | P3 | `test_disruption_impact_cascade` |
| **FR-10** | Alternative activity discovery | `CatalogService`, `search_candidate_activities` | P1 / P3 | `test_indoor_backup_discovery` |
| **FR-11** | Intelligent minimum-change replanning | `CPSATOptimizer` (`minimum_change`), `ItineraryComparisonView` | P2 / P4.3 | `test_minimum_change_preservation`, `phase_4_3_disruption.test.tsx` |
| **FR-12** | Natural-language trip interaction | `AgentOrchestrator`, `AIAssistantDrawer` | P3 / P4.2 | `test_chat_disruption_recovery_flow`, `workspace_phase4_2.test.tsx` |
| **FR-13** | Interactive trip dashboard | Next.js Flagship Workspace (`/trips/[id]`, `/simulate`, `/decisions`) | P4.3 | `workspace_phase4_2.test.tsx`, `phase_4_3_disruption.test.tsx`, Playwright E2E |
| **FR-14** | Backup activity recommendations | `CatalogService`, `ScenarioSelector` / `discover_activities` | P1 / P4.3 | `test_indoor_backup_discovery` |
| **FR-15** | Persistent trip state & decision history | `ItineraryVersion`, `DecisionLog`, `/trips/[id]/decisions` | P1 / P4.3 | `test_immutable_version_history`, `test_recover_approve_reject_duplicate_and_stale_409` |
| **Pillar 1** | Agentic AI Orchestrator | `AgentOrchestrator` + 9 Tools | P3 | `test_bounded_tool_iterations` |
| **Pillar 2** | Trip Digital Twin | `TwinSvc` + SQLAlchemy models | P1 | `test_digital_twin_completeness` |
| **Pillar 3** | Constraint-Based Optimization (CP-SAT) | `CPSATOptimizer` + `InfeasibilityReport` | P2 | `test_infeasible_budget_returns_diagnostic` |
| **Pillar 4** | Minimum-Change Disruption Recovery | `DisruptionAnalyzer` + `ProposalService` | P3 | `test_scenario_a_b_c_recovery` |
| **Pillar 5** | What-If Simulation | `SimulationEngine` | P3 | `test_what_if_simulation_non_destructive` |
| **Pillar 6** | Explainable Decision Intelligence | `DecisionRecord` + Decision History UI | P3 / P4 | `test_decision_record_populated` |
| **Pillar 7** | Trip Health Score (0–100) | `TripHealthService` + Health Card | P1 / P4 | `test_health_score_bounds_and_breakdown` |
