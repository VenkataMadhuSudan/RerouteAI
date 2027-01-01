# AI Connectivity & Diagnosis Report — Reroute AI (Phase 3.1)

## 1. Gemini Root-Cause Diagnosis
1. **Phase 3 `LLMUnavailableError` Root Cause:** Calling `gemini-2.5-flash` returned `404 NOT_FOUND` (*"This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite"*). Because `gemini_provider.py` previously lacked a `404` handler, it misclassified the `404` as `LLMUnavailableError`.
2. **Updated Diagnostics:** `gemini_provider.py` now classifies `404` (`allow_fallback=True`), `401/403` auth errors (`allow_fallback=False`), `400` invalid tool schemas, `429` rate limits, and network timeouts distinctly.
3. **Current Live Status:** `gemini-3.5-flash-lite` succeeded (`OK`) on plain text generation, while Pydantic `anyOf` JSON schemas in tool declarations triggered a `400 ClientError` that cleanly fell back to Groq.

## 2. Groq Primary Verification
- **Provider/Model:** `groq` / `openai/gpt-oss-120b`
- **Live Scenario 1 (`get_budget`):** `2,469.0 ms` total (`initial_provider_ms: 2390.0`, `tool_execution_ms: 37.8`, `synthesis_ms: 750.0`), returning `"₹ 1,400.00 (1,400 INR)..."`.
- **Live Scenario 2 (`get_day_schedule` via fallback):** `5,266.0 ms` total (`tool_execution_ms: 35.61`).
