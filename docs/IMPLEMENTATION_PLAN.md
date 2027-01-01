# Implementation Plan — Reroute AI

**Available Window:** ~52.5 hours (Jan 1, 2027 19:25 IST → Jan 3, 2027 23:59 IST)  
**Effective Engineering Budget:** ~32–34 focused hours (accounting for rest, testing, demo recording, and LinkedIn content).

---

## 1. Phased Execution Schedule

### Phase 1: Backend Foundation & Digital Twin (Hours 1–6) — P0
- Initialize `backend/` with FastAPI, SQLAlchemy 2.0, Pydantic v2, SQLite.
- Implement database models (`Trip`, `ItineraryVersion`, `ScheduledActivity`, `TransportLeg`, `Accommodation`, `Disruption`, `Proposal`, `DecisionRecord`, `ActivityCatalog`).
- Build Kerala 5-day demo seed script (`Hyderabad → Kerala`, 5 travellers, ₹37,500, train + affordable stay + 20+ curated Kerala activities including indoor backups).
- Implement `BudgetCalculator` and `TripHealthService`.
- **Completion Criteria:** `POST /demo/kerala` and `GET /trips/{id}` return valid Digital Twin JSON.

### Phase 2: Computational Intelligence & Validation (Hours 6–13) — P0 [COMPLETE]
- Implemented `TravelTimeMatrix` (`estimated` Haversine fallback), `CPSATItineraryOptimizer` (OR-Tools `9.15.6755`, per-day `AddCircuit`), and independent `ConstraintValidator` (12 checks).
- Implemented `DisruptionAnalyzer` (8 types), `MinimumChangeRecoveryEngine`, `ItineraryComparisonEngine`, `WhatIfSimulationEngine`, and atomic `ProposalService`.
- Verified 24/24 Pytest tests (93.94% statement / 81.00% branch coverage) and performance benchmarks (`N=5..30`).

### Phase 3: Disruption Analyzer, What-If Simulator & AI Orchestrator (Hours 13–20) — P0 [COMPLETE]
- Implemented provider-agnostic `LLMProvider` (`GeminiProvider` via `google-genai==3.12.0` + `GroqProvider` via `groq==1.7.0`) and `ProviderRouter` with controlled fallback.
- Implemented bounded `AgentOrchestrator` (`MAX_TOOL_ITERATIONS=8`), 12 typed allowlisted tools, `ConversationMemory`, `ContextManager`, and `GroundingVerifier`.
- Exposed `/chat`, `/conversations`, `/conversations/{id}/messages`, `/decisions`, and `/ai/status` REST endpoints.

### Phase 4.1: Frontend Foundation, Landing, Wizard & Initial Workspace — P0 [COMPLETE]
- Scaffolded `frontend/` (Next.js `15.1.7`, TypeScript `5.7.3`, Tailwind `4.0.8`, TanStack Query, React Hook Form + Zod, Framer Motion, Vitest).
- Implemented Design System (`#102A43` navy, `#087F8C` teal, `#10B981` emerald, `#F8FAF9` canvas), reusable component library, typed API client, `/`, `/new` (6-step wizard), and `/trips/[id]` workspace.
- Verified `typecheck`, `lint`, `vitest` (6/6), `next build`, and live HTTP responses.

### Phase 5: P1 Polish & Live Weather/Routing (Hours 29–32) — P1
- Wire live Open-Meteo weather integration (with simulated storm toggle for Scenario B).
- Add Framer Motion micro-interactions, provenance badges, and responsive polish.
- Run E2E smoke tests across the 6 consolidated frontend screens.

> **Note (Phase 0 Amendment):** Core automated testing (Pytest unit, database, Digital Twin, versioning, budget, health score, and FastAPI integration tests) is **P0** and is implemented continuously in Phases 1–3, not deferred to P1.

### Phase 6: Demo Recording, LinkedIn & Submission (Hours 32–34)
- Record 3-minute demo video, capture screenshots/GIFs, publish LinkedIn post, verify clean repo & README.

---

## 2. Priority Cut-Line (Scope Protection)

- **Must Ship (P0):** Phases 1–4.
- **Ship if on schedule (P1):** Live Open-Meteo/OSRM (fallbacks already in P0), backup activity drawer, Framer Motion polish.
- **Cut if behind schedule (P2):** User authentication/login, PDF/ICS export, external Google Places API.
