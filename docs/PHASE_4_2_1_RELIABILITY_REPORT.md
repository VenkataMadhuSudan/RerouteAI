# Phase 4.2.1 — AI Reliability & Workspace Refinement Report

**Date:** January 2, 2027  
**Scope:** Root-cause resolution of live AI multi-turn failure, provider routing & fallback hardening, live browser verification (Q1–Q5), responsive AI Assistant & workspace refinements, 12 readiness-gated Playwright screenshots, and regression tests.

---

## 1. Exact Root Cause of the Screenshot AI Failure
1. **`backend/.env` and `config.py` Default Ordering:** `backend/.env` had `LLM_PROVIDER=gemini` and `LLM_FALLBACK_PROVIDER=groq`, and `backend/app/config.py` defaulted to `llm_provider = "gemini"`. Thus `How much can we still spend?` routed to `gemini-3.5-flash-lite` as primary.
2. **Gemini Multi-Turn `thought_signature` Omission:** On Turn 1, `gemini-3.5-flash-lite` succeeded and generated a native `get_budget` function call, which `ToolExecutor` executed on the backend. On Turn 2 (sending the `function_response` back for synthesis), `GeminiProvider` reconstructed the model turn using `types.Part.from_function_call(name=..., args=...)` **without preserving the `thought_signature`** returned on `candidates[0].content.parts[0]`. Gemini 3.x models reject multi-turn tool histories missing `thought_signature` with `400 INVALID_ARGUMENT`.
3. **Fallback Blocked & Raw Exception Exposed:** `GeminiProvider` raised `LLMInvalidRequestError` with `allow_fallback=False`, preventing `ProviderRouter` from falling back to Groq, and `AgentOrchestrator` formatted `f"AI provider error ({status_code}): {exc}."` directly into the user-facing chat bubble.
4. **Groq SDK Internal Retry Masking (`max_retries=2`):** During subsequent live browser testing, `Groq()`'s default `max_retries=2` caused the SDK to sleep 20s internally on `429 Too Many Requests`, triggering `asyncio.wait_for` (`LLMTimeoutError`) instead of `LLMRateLimitError` and delaying Gemini fallback. Setting `max_retries=0` on `Groq(...)` allows immediate `LLMRateLimitError` detection and sub-2-second fallback to Gemini.

## 2. Error Classification
- The screenshot error (`"AI provider error (unavailable): Gemini invalid request or tool schema (ClientError)."`) was a **current live AI failure** (not historical or mocked), triggered specifically on Turn 2 of the live Gemini multi-turn tool-calling lifecycle.

## 3. Effective Primary & Fallback Providers
- `LLM_PROVIDER=groq` (`GROQ_MODEL=openai/gpt-oss-120b`)
- `LLM_FALLBACK_PROVIDER=gemini` (`GEMINI_MODEL=gemini-3.5-flash-lite`)
- `ENABLE_LLM_FALLBACK=true`

## 4. Provider Compatibility & Reliability Corrections
- **`llm_base.py` & `gemini_provider.py`:** Added `thought_signature: str | None = None` to `LLMToolCall`, extracted `part.thought_signature` (base64-encoded) from `raw.candidates[0].content.parts`, and re-attached it via `types.Part(function_call=..., thought_signature=...)` on Turn 2. Verified live with both `gemini-3.5-flash-lite` and `openai/gpt-oss-120b`.
- **`groq_provider.py`:** Disabled SDK-level retries (`max_retries=0`) so `429` rate limits surface immediately as `LLMRateLimitError` for `ProviderRouter` cooldown and fallback.
- **`provider_router.py` & provider error flags:** Enabled `allow_fallback=True` on provider-specific `400`/`401`/`403`/`404` rejections on primary so cross-provider fallback works without retrying the same malformed request on the failing provider.
- **`orchestrator.py` & `memory.py`:** Replaced raw exception text with consumer-friendly guidance, preserved verified tool summaries when tools succeeded prior to synthesis failure, and tagged failed assistant turns with `failed_turn: True` so `ConversationMemory.load_recent_history` excludes them from future LLM context.

## 5. Live End-to-End Browser AI Query Results (Playwright + FastAPI + Next.js)
Executed on the Kerala 5-day demonstration trip (`85b984e9-666e-46b1-86c2-801c7dd4484e`) in a fresh conversation via `frontend/scripts/visual_qa_4_2_1.mjs`:

| Query | Provider | Model | Tools Executed (ms) | Total Latency | Active State Modified | Grounded Result |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Q1:** How much can we still spend? | `groq` | `openai/gpt-oss-120b` | `get_budget` (`1008.12 ms`) | `4219 ms` | `false` | ₹3,900 remaining; ₹1,400 discretionary after ₹2,500 reserve |
| **Q2:** What activities are scheduled on Day 2? | `groq` | `openai/gpt-oss-120b` | `get_day_schedule` (`974.51 ms`) | `3328 ms` | `false` | Returned Day 2 (`2027-02-11`) Munnar Tea Plantation & Mattupetty Dam |
| **Q3:** What happens if the second activity gets cancelled? | `groq` | `openai/gpt-oss-120b` | `analyze_disruption` (`771.29 ms`) | `3812 ms` | `false` | Resolved contextual "second activity" to Mattupetty Dam & Echo Point |
| **Q4:** Our train is delayed by six hours. Fix the itinerary without changing confirmed bookings. | `gemini` *(fallback from Groq 429)* | `gemini-3.5-flash-lite` | `recover_itinerary` (`2032.11 ms`) | `8594 ms` | `false` | Created `PENDING` proposal `2801da74-932e-4ddd-9f3c-7d12f38ddbe8` (`100%` retained, confirmed bookings untouched) |
| **Q5:** Can we reduce our total budget to INR 32,500? | `gemini` | `gemini-3.5-flash-lite` | `analyze_disruption` (`884.94 ms`) | `6360 ms` | `false` | Reported ₹1,100 shortfall against ₹33,600 projected expenditure |

## 6. Tool Execution & First-Query Reliability
- All 5 live queries executed real backend tools (`get_budget`, `get_day_schedule`, `analyze_disruption`, `recover_itinerary`) with zero mocked responses and `active_state_modified: false`.
- Verified first-query execution after backend restart, contextual follow-up (Q2 -> Q3), seamless live provider fallback (Q4), and `ProposalCard` rendering without auto-approval.

## 7. Workspace & Assistant Layout Refinements
- **Docked Desktop Assistant (`AIAssistantDrawer.tsx`, `globals.css`):** Changed `body` `overflow-x: hidden` to `overflow-x: clip` so `lg:sticky lg:top-20` docks the assistant cleanly alongside `<main>` on desktop (`>= 1024px`) while resizing the workspace and triggering Leaflet `ResizeObserver` `map.invalidateSize()`. On `< 1024px`, uses a `fixed` overlay drawer with backdrop, `h-[100dvh]`, `Escape` close, and body scroll lock.
- **Consumer Error UI:** Hides `"How I checked this"` and success provenance badges when zero tools succeeded; provides `Retry` and `New conversation` actions on failed turns.
- **Visual Refinements:** Compacted `DestinationHeader` height, removed duplicate AI Assistant button, formatted dates as `10–14 February 2027`, capitalized pace (`Moderate pace`), updated wizard subtitle (`"Tell us where you're starting from and where you'd love to go."`) and assistant subtitle (`"Your personal travel companion"`), used 2-column mobile financial cards (`grid-cols-2`), and rendered actual Day 5 return transportation (`Sabari Express Return`) in `ItineraryTimeline`.

## 8. Captured & Inspected Screenshots (`docs/screenshots/phase_4_2_1/`)
1. `01_desktop_trip_overview_1366.png`
2. `02_full_itinerary_timeline_1366.png`
3. `03_day_specific_itinerary_1366.png`
4. `04_interactive_map_markers_1366.png`
5. `05_budget_dashboard_charts_1366.png`
6. `06_bookings_panel_1366.png`
7. `07_ai_budget_conversation_1366.png`
8. `08_ai_itinerary_conversation_1366.png`
9. `09_ai_recovery_proposal_1366.png`
10. `10_mobile_trip_overview_390.png`
11. `11_mobile_itinerary_390.png`
12. `12_mobile_ai_conversation_390.png`

All 12 screenshots passed readiness gates (`h1` visible, `₹37,500` loaded, `.animate-pulse` count `0`, `.leaflet-container` initialized, `ERRORS_COUNT=0`, `overflow=false`).

## 9. Test, Build, Typecheck & Lint Summary
- **Backend (`pytest -v`):** `48 passed, 1 skipped` (`test_postgresql_integration.py` skipped when `TEST_DATABASE_URL` is unset). Includes 4 new regression tests in `tests/test_phase_4_2_1_reliability.py` (provider ordering, Gemini `thought_signature` roundtrip, Groq tool lifecycle, fallback after tool execution + `failed_turn` isolation).
- **Frontend (`npm run typecheck`, `npm run lint`, `npm test`):** `0` TypeScript errors, `0` ESLint errors, `4` Vitest files / `12` tests passed (including 2 new Phase 4.2.1 tests in `workspace_phase4_2.test.tsx`).
- **Production Build (`npm run build`):** Compiled cleanly (`/`, `/new`, `/trips/[id]`).

## 10. Remaining Unresolved Limitations
- Free-tier Groq rate limits (`429`) can still occur under rapid burst queries; `ProviderRouter` mitigates this by immediately falling back to Gemini (`gemini-3.5-flash-lite`) with 60s primary cooldown.
- Live external PostgreSQL integration test (`test_postgresql_integration.py`) remains skipped unless an isolated `TEST_DATABASE_URL` is provided.
- Disruption & What-If Simulation Laboratory and Decision History screens remain scoped for Phase 4.3.
