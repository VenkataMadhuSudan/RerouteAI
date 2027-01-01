# Risk Register — Reroute AI

| ID | Risk | Category | Likelihood | Impact | Mitigation Strategy |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **R-01** | **Tight 52-hour solo hackathon timeline** | Schedule | High | High | Ruthless P0/P1/P2 cut-line; zero microservices/Docker; reuse shadcn/ui + curated Kerala dataset. |
| **R-02** | **CP-SAT `AddCircuit` complexity or slow solve times** | Technical | Medium | High | Keep candidate pool per optimization `<= 30` activities; enforce `5.0s` solver time limit; precompute integer travel-time matrix. |
| **R-03** | **LLM hallucinating numbers or failing tool calls** | AI Reliability | Medium | High | Pydantic validation on all tool args; deterministic Python services own all math/validation; `MAX_TOOL_ITERATIONS = 8`; explicit fallback to UI Disruption Centre. |
| **R-04** | **Missing or rate-limited LLM API key during demo** | External API | Medium | High | Store key in `.env` with graceful `LLMUnavailableError`; deterministic Disruption Recovery & What-If Lab work 100% offline without LLM. |
| **R-05** | **OSRM public server timeout or rate limit** | External API | Medium | Medium | `3.0s` HTTP timeout + SQLite `travel_time_cache` + deterministic Haversine fallback tagged `estimated`. |
| **R-06** | **Open-Meteo network failure during demo** | External API | Low | Medium | `3.0s` timeout + `weather_cache` + explicit simulated weather override for Scenario B. |
| **R-07** | **Stale proposal approval overwriting newer version** | Concurrency | Low | Medium | Optimistic concurrency check (`base_version_id == active_version_id`), returning `409 Conflict` on mismatch. |
| **R-08** | **Over-scoped UI delaying backend testing** | Schedule | Medium | Medium | Build and test backend + CP-SAT + API contracts first (Phases 1–3) before 6-screen UI assembly (Phase 4); core testing is P0. |
