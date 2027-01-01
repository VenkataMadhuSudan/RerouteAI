# Product Requirements Document (PRD) — Reroute AI

**Tagline:** *Your plans change. Your trip adapts.*  
**Problem Statement:** PS5 — TravelPilot: Intelligent Trip Planning & Disruption Management Agent  
**Target Event:** Product Space Agentic AI Hackathon (Submission Deadline: January 3, 2027, 11:59 PM IST)  
**Document Status:** Phase 0 Baseline  

---

## 1. Executive Summary & Problem Understanding

Traditional travel planners (spreadsheets, static itinerary generators, basic LLM wrappers) produce brittle, one-shot schedules. When real-world disruptions occur—such as a 6-hour train delay, sudden monsoon rainfall cancelling an outdoor trek, or a mid-trip budget cut—users are forced to manually recalculate transit times, check opening hours, track fixed vs. flexible bookings, and re-balance costs across days.

**Reroute AI** is an agentic travel intelligence platform built around a **Trip Digital Twin**, a **Google OR-Tools CP-SAT constraint optimizer**, and a **tool-calling AI orchestrator**. Rather than generating unverified text itineraries, Reroute AI treats a trip as a live computational state, detects cascading schedule and budget impacts, and computes **minimum-change, mathematically verified recovery plans** with human-in-the-loop approval.

---

## 2. Target Users & Personas

1. **Group Trip Organizer (Primary — Demo Persona):** Coordinating a 5-person, 5-day budget-constrained trip (e.g., Hyderabad → Kerala, INR 37,500 total) where train delays, weather, or per-person budget drops require fast, fair, conflict-free replanning.
2. **Adaptive Solo/Couple Traveller:** Needs a dynamic daily schedule that respects opening hours, travel durations, and personal interests, with instant "What-If" simulation before committing changes.

---

## 3. Priority Framework

- **P0 (Mandatory Core):** Required for a complete, reliable, end-to-end hackathon submission and live demo.
- **P1 (High-Impact Differentiators):** Elevates UX, live external data grounding, and judging score (AI integration, prototype quality, innovation).
- **P2 (Optional Enhancements):** Nice-to-have features; deferred if timeline pressure threatens P0/P1 quality.

---

## 4. Functional Requirements & Acceptance Criteria

### FR-01: Personalized Trip Creation (P0)
- **Description:** Users create a trip specifying origin, destination, start/end dates, number of travellers, total budget (INR), transport preference, accommodation tier, and interest tags (e.g., Nature, Beaches, Moderate Adventure).
- **User Story:** *As a trip organizer, I want to enter my group's constraints and preferences so the system builds a tailored trip baseline.*
- **Acceptance Criteria:**
  - Form validates dates (`end_date >= start_date`), positive traveller count (`>= 1`), and positive budget (`> 0`).
  - Persists a `Trip` and initial `TripDigitalTwin` state in SQLite.
  - Supports one-click loading of the **Hyderabad → Kerala (5 days, 5 travellers, INR 37,500)** demonstration dataset, clearly badged as `DEMO DATA`.

### FR-02: Day-by-Day Itinerary Generation (P0)
- **Description:** Generates a structured, multi-day schedule assigning activities, transport legs, and accommodation blocks across all trip days.
- **Acceptance Criteria:**
  - Every scheduled activity has `day_index`, `start_time`, `end_time`, `cost_total`, `travel_time_from_prev_min`, and `is_locked` flag.
  - No activities are scheduled outside trip dates or before arrival / after departure.

### FR-03: Constraint-Based Activity Scheduling & Route Optimization (P0)
- **Description:** Schedules activities using Google OR-Tools CP-SAT respecting opening hours, durations, sequence-dependent travel times, fixed bookings, and total budget.
- **Acceptance Criteria:**
  - Zero overlapping time intervals on any day.
  - All scheduled activities start and end within venue opening/closing hours.
  - Sequence-dependent travel time between consecutive activities `i -> j` is enforced (`end_i + travel(i, j) <= start_j`).
  - If constraints cannot be satisfied, the system explicitly reports `INFEASIBLE` with violated constraint diagnostics—never fabricating a schedule.

### FR-04: Transportation & Accommodation Management (P0)
- **Description:** Tracks inbound/outbound transport (e.g., Hyderabad → Ernakulam train), inter-city transfers, and accommodation check-in/check-out windows as fixed or flexible nodes.
- **Acceptance Criteria:**
  - Fixed bookings (`is_locked = true`) cannot be moved or removed by the optimizer unless explicitly unlocked or impacted by a direct transport disruption.
  - Transport arrival/departure times constrain Day 1 start and Final Day end times.

### FR-05: Deterministic Daily & Total Budget Management (P0)
- **Description:** Calculates exact daily spend, category breakdown (Transport, Stay, Activities, Food/Buffer), total committed cost, and remaining budget using deterministic Python arithmetic (never LLM math).
- **Acceptance Criteria:**
  - `total_cost = sum(transport) + sum(accommodation) + sum(scheduled_activities)`.
  - `remaining_budget = total_budget - total_cost >= 0` for any valid itinerary.
  - Budget updates deterministically within <50ms of any schedule change.

### FR-06: Dynamic Constraint Modification & Conflict Detection (P0)
- **Description:** Users can modify budget, dates, traveller count, or lock/unlock activities; an independent validator detects conflicts (time overlaps, closed venues, budget overruns, transit impossibilities).
- **Acceptance Criteria:**
  - Independent `ConstraintValidator` returns structured `ValidationResult(is_valid, violations[])` identifying exact activity IDs and constraint types.

### FR-07: Disruption Detection, Impact Analysis & Minimum-Change Recovery (P0)
- **Description:** Handles disruptions across 7 supported types:
  1. Transportation delay
  2. Activity cancellation
  3. Venue closure
  4. Weather disruption
  5. Budget reduction
  6. Activity duration overrun
  7. User preference changes
- **User Story:** *As a traveller whose train is delayed by 6 hours, I want Reroute AI to repair only the affected parts of my trip while keeping the rest intact.*
- **Acceptance Criteria:**
  - Identifies directly affected and downstream (indirectly) affected items.
  - Preserves unaffected locked bookings and maximizes retention of unaffected activities via minimum-change penalty in CP-SAT.
  - Discovers feasible alternatives from the activity catalog (including indoor/backup options).
  - Presents a before-vs-after diff, budget impact, and evidence-based explanation.
  - **Requires explicit user approval** before committing a new `ItineraryVersion`.

### FR-08: What-If Simulation Laboratory (P0)
- **Description:** Executes hypothetical disruptions or constraint changes on an isolated snapshot of the Trip Digital Twin without mutating the active itinerary.
- **Acceptance Criteria:**
  - Active `ItineraryVersion` ID and database state remain bit-for-bit unchanged during simulation.
  - Returns side-by-side comparison: total cost, remaining budget, activities preserved/removed/added, schedule changes, travel duration, constraint violations, and booking impact.
  - User can either **Discard** simulation or **Promote/Approve** it to become the active version.

### FR-09: Natural-Language AI Travel Assistant (P0)
- **Description:** Tool-calling LLM orchestrator that interprets natural-language requests (e.g., *"Our train is delayed 6 hours, what should we do?"* or *"Cut budget by ₹5,000"*), invokes deterministic tools, and proposes grounded actions.
- **Acceptance Criteria:**
  - Uses native structured tool calling with bounded iterations (`max_iterations = 8`).
  - Never fabricates bookings, availability, or math; cites tool outputs and data provenance (`live`, `estimated`, `cached`, `simulated`, `curated`).

### FR-10: Explainable Decision Intelligence & History (P0)
- **Description:** Every significant AI/optimization action persists a `DecisionRecord` containing trigger, input data, tools executed, affected activities, proposed changes, validation results, cost delta, provenance, approval status, and timestamp.
- **Acceptance Criteria:**
  - Decision History view renders chronological records with expandable evidence and approval status (`pending`, `approved`, `rejected`, `simulated`).

### FR-11: Trip Health Score (0–100) (P0)
- **Description:** Transparent heuristic score computed from 5 weighted components:
  - Schedule Feasibility (30 pts)
  - Budget Flexibility (25 pts)
  - Risk Exposure (20 pts)
  - Availability Confidence (15 pts)
  - Backup Coverage (10 pts)
- **Acceptance Criteria:**
  - Displays overall score (0–100), component breakdown, and explicit documentation of heuristic formula and limitations.

### FR-12: Interactive Trip Dashboard, Map & Analytics (P0)
- **Description:** Consolidated 6-screen web dashboard using reusable components: (1) Landing Page, (2) Trip Creation Wizard, (3) Main Trip Workspace (Dashboard, Day-by-Day Timeline, Interactive Leaflet Map, Budget Analytics, Health & Risk Card, and docked AI Travel Assistant), (4) Disruption & What-If Simulation Lab (with Original-vs-Revised Comparison Diff), (5) Decision History & Audit View, and (6) Demo & Settings Control View.
- **Acceptance Criteria:**
  - Responsive layout (desktop + mobile), meaningful loading/empty/error states, zero hardcoded fake stats.
  - Unsupported destinations produce transparent data-availability limitations rather than fabricated activity information.
  - Haversine-derived travel times are explicitly labelled `estimated` and never represented as verified road durations.
  - Deterministic fallback functionality is never presented as genuine LLM-generated intelligence.

### FR-13: Live External Weather & Routing Grounding (P1)
- **Description:** Fetches weather forecasts from Open-Meteo and road travel times from OSRM, with SQLite caching and graceful fallback to Haversine estimates when offline/rate-limited.
- **Acceptance Criteria:**
  - Every weather/routing metric displays its provenance badge (`live`, `cached`, `estimated`, `simulated`).

### FR-14: Backup Activity Recommendations (P1)
- **Description:** Pre-computes and surfaces 1–2 indoor/low-risk backup activities per day/location so users can swap quickly during weather or crowd disruptions.

### FR-15: Itinerary Export & Multi-Trip Auth (P2)
- **Description:** JSON/Markdown export of approved itinerary and optional user authentication. Deferred if P0/P1 schedule is tight.

---

## 5. Non-Functional Requirements

- **Reliability:** Atomic DB transactions; stale-approval protection via `base_version_id` optimistic concurrency check; graceful degradation when LLM or external APIs fail.
- **Performance:** CP-SAT solver timeout capped at `5.0s` (typical 5-day, ~25-activity instance solves in `<500ms`); UI interactions `<200ms` for local reads.
- **Environment:** Runs natively on Windows 11 with Python 3.11 + Node.js 24; zero Docker/WSL/Redis/Kafka dependencies.
- **Security & Auth Scope:** Authentication is deferred; the application is intended for local or controlled demonstration use and must not be represented as production-ready multi-user software. LLM API keys are stored exclusively in backend `.env`, never exposed to frontend.
