# Test Strategy — Reroute AI

## 1. Testing Pyramid & Tooling

- **Backend Unit & Solver Tests:** `pytest` (fast, deterministic, offline-safe).
- **API Integration Tests:** `pytest` + `fastapi.testclient.TestClient` against an isolated in-memory/temp SQLite DB.
- **Agent Orchestration Tests:** Mocked `LLMProvider` returning deterministic tool-call sequences + schema validation checks.
- **Frontend Tests:** TypeScript type-checking (`tsc --noEmit`), build check (`next build`), and smoke tests for key dashboard components.
- **End-to-End Smoke Tests:** Python/Playwright or API+UI smoke script running the 3 Kerala demo scenarios end-to-end.

---

## 2. Critical Test Suites

### 2.1 CP-SAT Optimizer & Constraint Validator Tests
- `test_initial_schedule_feasibility`: Verifies 5-day Kerala schedule has zero overlaps, respects opening hours, obeys sequence-dependent travel times, and stays `<= 37,500 INR`.
- `test_minimum_change_preservation`: Given a 6-hour train delay on Day 1, verifies Day 2–5 activities remain unchanged (`>= 80%` retention) and locked bookings do not move.
- `test_infeasible_budget_returns_diagnostic`: Setting budget to `INR 1,000` (below fixed train/stay cost) must return `INFEASIBLE` with `InfeasibilityReport`, never a fabricated schedule.
- `test_independent_validator_catches_overlap`: Deliberately passes an overlapping schedule to `ConstraintValidator` and asserts `is_valid == False`.

### 2.2 Simulation Isolation & Versioning Tests
- `test_what_if_simulation_non_destructive`: Runs `POST /simulate` for a ₹5,000 budget cut and asserts `active_version_id`, `scheduled_activities`, and `total_budget_inr` in SQLite are completely unchanged.
- `test_stale_proposal_approval_rejected`: Approves Proposal A (creating `v2`), then attempts to approve Proposal B (still targeting `base_version_id = 1`) and asserts `409 Conflict`.

### 2.3 AI Agent Orchestrator Tests
- `test_bounded_tool_iterations`: Mock LLM looping infinitely on tool calls; assert orchestrator terminates cleanly at `MAX_TOOL_ITERATIONS = 8`.
- `test_invalid_tool_args_handled`: Mock LLM emits malformed JSON args; assert Pydantic validation error is fed back to LLM without crashing.
- `test_missing_api_key_graceful`: Unset `GEMINI_API_KEY`; assert `/chat` returns structured `LLM_UNAVAILABLE` while `/disruptions/recover` and `/simulate` succeed.

### 2.4 End-to-End Kerala Demo Scenarios
- **Scenario A:** 6h train delay → Day 1 morning activity shifted/swapped, Day 2–5 preserved, `v2` committed on approval.
- **Scenario B:** Heavy rain cancels outdoor trek → replaced with indoor cultural/museum backup within budget.
- **Scenario C:** Budget reduced by ₹5,000 → non-essential paid activities trimmed/swapped for free beaches, `total_cost <= 32,500 INR`.
