# System Architecture — Reroute AI

## 1. Architectural Style: Modular Monolith

Reroute AI uses a **Modular Monolith** backend (FastAPI + Python) paired with a **Next.js App Router** frontend. This avoids microservice overhead (no Kafka, Redis, Docker, or distributed RPC) while enforcing strict internal module boundaries between presentation, API, AI orchestration, domain logic, computational intelligence, external providers, and persistence.

```mermaid
graph TB
    subgraph Frontend ["Frontend (Next.js App Router + TypeScript)"]
        UI[Dashboard, Timeline, Map, Budget, What-If Lab]
        API_Client[Typed REST Client]
        UI --> API_Client
    end

    subgraph Backend ["Backend Modular Monolith (FastAPI + Python 3.11)"]
        Router[API Layer / FastAPI Routers]
        
        subgraph AgentLayer ["AI Agent Orchestration"]
            Orch[Lightweight Tool-Calling Orchestrator]
            LLM[Provider-Agnostic LLM Adapter]
            Mem[Trip Memory & Context Builder]
            Orch --> LLM
            Orch --> Mem
        end

        subgraph DomainLayer ["Domain Services"]
            TwinSvc[Trip Digital Twin Service]
            DisruptSvc[Disruption Impact Analyzer]
            SimSvc[What-If Simulation Engine]
            HealthSvc[Trip Health Score Service]
            DecisionSvc[Decision Audit Service]
        end

        subgraph CompLayer ["Computational Intelligence (Deterministic)"]
            CPSAT[OR-Tools CP-SAT Optimizer]
            BudgetCalc[Deterministic Budget Calculator]
            Validator[Independent Constraint Validator]
            Matrix[Travel-Time Matrix Engine]
        end

        subgraph ProviderLayer ["External & Data Providers"]
            Weather[Open-Meteo Weather Client]
            OSRM[OSRM Routing Client + Haversine Fallback]
            Catalog[Curated Activity & Kerala Demo Catalog]
        end

        subgraph Persistence ["Persistence (SQLite + SQLAlchemy)"]
            DB[(reroute.db)]
        end

        Router --> Orch
        Router --> TwinSvc
        Router --> SimSvc
        Router --> DisruptSvc
        
        Orch --> TwinSvc
        Orch --> DisruptSvc
        Orch --> SimSvc
        Orch --> CPSAT
        Orch --> BudgetCalc
        Orch --> Validator

        DisruptSvc --> CPSAT
        DisruptSvc --> Catalog
        DisruptSvc --> Weather
        SimSvc --> TwinSvc
        SimSvc --> CPSAT
        SimSvc --> Validator
        CPSAT --> Matrix
        Matrix --> OSRM
        TwinSvc --> HealthSvc
        TwinSvc --> BudgetCalc
        TwinSvc --> Validator
        TwinSvc --> DecisionSvc
        TwinSvc --> DB
        DecisionSvc --> DB
    end

    API_Client -->|HTTP / JSON| Router
```

---

## 2. Layer Responsibilities & Boundaries

| Layer | Responsibility | Key Rule |
| :--- | :--- | :--- |
| **Presentation (Next.js)** | Renders Trip Digital Twin, Leaflet map, Recharts analytics, diff views, and AI assistant UI. | Zero business logic or constraint math in frontend; displays backend-verified state & provenance badges. |
| **API Layer (FastAPI)** | Request/response Pydantic validation, HTTP status mapping, CORS, optimistic version checks. | Thin controllers; delegates to domain services or orchestrator. |
| **Agent Orchestration** | Interprets natural language, selects & invokes typed tools, observes results, proposes actions. | Bounded loop (`<= 8` steps). Never mutates active itinerary directly without user approval. |
| **Domain Services** | Manages Trip Digital Twin lifecycle, disruption impact analysis, isolated simulation snapshots, health scoring, and decision records. | Enforces snapshot isolation for simulations and atomic versioning on commits. |
| **Computational Intelligence** | Solves scheduling/reoptimization (OR-Tools CP-SAT), computes exact budgets, validates all hard constraints independently, computes travel-time matrices. | **Single source of truth** for feasibility and math. Never trusts LLM arithmetic. |
| **External Providers** | Fetches weather (Open-Meteo), road routing (OSRM), and curated activity data with timeouts, retries, and SQLite caching. | Every output tagged with `DataProvenance` (`live`, `cached`, `estimated`, `simulated`, `curated`). |
| **Persistence** | SQLite via SQLAlchemy 2.0 ORM. Stores trips, versioned itineraries, activities, transport, stays, expenses, disruptions, and decision records. | All state transitions use SQLite transactions. |

---

## 3. End-to-End Data Flows

### 3.1 Minimum-Change Disruption Recovery Flow

```mermaid
sequenceDiagram
    actor User
    participant UI as Next.js Dashboard
    participant API as FastAPI Router
    participant Orch as Agent Orchestrator
    participant Impact as Disruption Analyzer
    participant Opt as OR-Tools CP-SAT
    participant Val as Constraint Validator
    participant DB as SQLite (Digital Twin)

    User->>UI: Triggers "Train delayed 6 hours" (or asks AI)
    UI->>API: POST /trips/{id}/disruptions/recover
    API->>Orch: Run Disruption Recovery Workflow
    Orch->>DB: get_trip_state(trip_id)
    Orch->>Impact: analyze_disruption(state, delay=360m)
    Impact-->>Orch: Affected activities, locked bookings, arrival shift
    Orch->>Opt: solve_minimum_change(snapshot, fixed_items, candidates)
    Opt-->>Orch: Proposed schedule + change_score (or INFEASIBLE)
    Orch->>Val: validate_itinerary(proposed_state)
    Val-->>Orch: ValidationResult(is_valid=True, violations=[])
    Orch->>DB: Save DecisionRecord(status="pending_approval") + Proposal
    Orch-->>API: Return Diff, Budget Impact, Explanation, Proposal ID
    API-->>UI: Render Before/After Comparison & Approval Modal
    User->>UI: Clicks "Approve & Apply"
    UI->>API: POST /trips/{id}/proposals/{pid}/approve (base_version_id)
    API->>DB: Verify base_version_id == current, commit new ItineraryVersion
    API-->>UI: Updated Digital Twin + Health Score
```

### 3.2 What-If Simulation Isolation Flow
1. User configures a hypothetical change (e.g., *"Budget -₹5,000"* or *"Heavy Rain on Day 2"*) in the What-If Lab.
2. `SimulationEngine` deep-copies the active `TripDigitalTwin` into an in-memory `TripSnapshot` (zero DB writes to active version tables).
3. Runs `DisruptionAnalyzer` + `CPSATOptimizer` + `BudgetCalculator` + `ConstraintValidator` on the `TripSnapshot`.
4. Computes structured `ComparisonDiff` (original vs. simulated) and logs an optional `DecisionRecord` with `status = "simulated"`.
5. Active itinerary remains completely untouched unless the user explicitly clicks **Apply Simulation**.

---

## 4. Reliability & Safety Guardrails

- **LLM-to-Deterministic Separation:** The LLM never computes costs, travel times, or feasibility. It calls Python tools and narrates verified tool outputs.
- **Stale Approval Protection:** Every proposal carries `base_version_id`. Approving a proposal after the trip has been modified returns `409 Conflict` rather than silently overwriting newer changes.
- **Idempotency:** Proposal approval and disruption triggers check state transitions so duplicate clicks cannot create duplicate versions.
- **Graceful Degradation:**
  - Missing/failing LLM key → deterministic disruption recovery & simulation endpoints still work 100% via direct API; AI chat returns a clear configuration error without faking AI responses.
  - OSRM unreachable → falls back to Haversine distance × regional speed factor (`35 km/h` Kerala road average) tagged `estimated`.
  - Open-Meteo unreachable → uses seasonal baseline or user-triggered weather simulation tagged `simulated` / `estimated`.
