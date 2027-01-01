# AI Reliability & Integration Tests — Reroute AI

## 1. Mocked-Provider Integration Suites (Deterministic)
- `backend/tests/test_agent_q1_to_q10.py`: Tests all 10 mandatory demonstration queries (`Q1`–`Q10`) against the **real** Kerala demo trip, `BudgetCalculator`, `CPSATItineraryOptimizer`, `WhatIfSimulationEngine`, and `MinimumChangeRecoveryEngine`.
- `backend/tests/test_agent_reliability.py`: Tests tool allowlist rejection (`TOOL_NOT_ALLOWED`), Pydantic argument validation, `trip_id` injection isolation, Gemini → Groq rate-limit fallback, missing credentials (`not_configured`), iteration limit & duplicate loop detection, first-query `request_id` idempotency, timeout & non-retryable `401/400` errors, and Phase 3 REST endpoints.

## 2. Opt-In Live AI Smoke Test
- Script: `backend/scripts/live_ai_smoke_test.py` (never executed inside `pytest`).
- Uses locally configured credentials from `backend/.env` without printing secrets.
- Verifies native tool calling (`get_budget`), grounded response generation, provider/model used, and end-to-end latency.
