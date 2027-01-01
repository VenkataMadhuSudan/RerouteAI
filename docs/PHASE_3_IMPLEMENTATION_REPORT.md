# Phase 3 Implementation Report — Reroute AI

**Phase:** Phase 3 — Agentic AI Orchestrator, Providers, Tooling & Reliability  
**Status:** Complete & Validated  
**Date:** 2027-01-01  

---

## 1. Resolution of Phase 2.1 Inconsistencies (Task 0)
- **Comparison Reconciliation:** Added `original_count` and `revised_count` to `ItineraryComparisonDiff` so every original and revised item reconciles 1-to-1 without double-counting.
- **Baseline Demonstration Validity:** Moved Day 4's evening cultural show (`1020–1110 min`, which conflicted with `train_out` `18:30` departure cutoff `1020 min`) to Day 0 (`kalaripayattu-martial-arts-show`, `960–1020 min`). Verified `seed_kerala_demo(reset=True)` passes `ConstraintValidator` with **`is_valid=True`, `0` violations** while keeping `INR 37,500` budget and `INR 33,600` expense ledger intact.
- **Test-Count Audit:** Phase 2 had 24 tests; Phase 2.1 had 7 functions (combining 3 pairs into 2+3, 7+8, 9+10) for 31 total. Split into 10 distinct test functions (`24 + 10 = 34` before Phase 3; `44` total with Phase 3).

---

## 2. AI Architecture & Verified Models
- **Primary Provider (`GeminiProvider`):** `google-genai==3.12.0`, default model `gemini-2.5-flash` (AFC disabled so `AgentOrchestrator` owns all tool validation & bounds).
- **Fallback Provider (`GroqProvider`):** `groq==1.7.0`, default model `openai/gpt-oss-120b`.
- **12 Allowlisted Tools (`app/agent/tool_registry.py`):** `get_trip_state`, `get_budget`, `get_trip_health`, `get_day_schedule`, `discover_activities`, `optimize_itinerary`, `validate_itinerary`, `analyze_disruption`, `recover_itinerary`, `simulate_scenario`, `compare_itineraries`, `get_decision_history`. `trip_id` is injected from trusted context; approval/deletion tools are excluded.

---

## 3. Test, Coverage & Live Verification Results
- **Automated Mocked Suite (`pytest -v --cov=app --cov-branch`):** **44 passed, 0 failed** in `24.65s`.
  - Statement coverage: **90.10%** (`3153` statements, `312` missed)
  - Branch coverage: **83.15%** (`730` branches, `123` partial/missed)
  - Combined `pytest-cov` score: **86%**
- **Opt-In Live AI Smoke Test (`scripts/live_ai_smoke_test.py`):**
  - Primary `gemini` (`gemini-2.5-flash`) failed with `LLMUnavailableError` and automatically fell back to `groq` (`openai/gpt-oss-120b`).
  - Groq executed native tool calling (`['get_budget']`) and returned a grounded answer (`₹1,400.00 INR` discretionary budget remaining) in `11,319.23 ms`.
