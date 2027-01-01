# AI Agent Design — Reroute AI

## 1. Agentic Philosophy

Reroute AI implements a **genuine, bounded tool-calling orchestrator**—not a prompt-only chatbot. The LLM acts as the **semantic planner and coordinator**: it interprets user intent, inspects the Trip Digital Twin, selects and executes typed Python tools, observes deterministic results (including `INFEASIBLE` solver outputs), and formulates evidence-grounded proposals.

**Core Rule:** *The LLM proposes; deterministic engines verify; the user approves consequential changes.*

---

## 2. Provider-Agnostic LLM Interface

```python
class LLMProvider(Protocol):
    async def generate_with_tools(
        self,
        messages: list[ChatMessage],
        tools: list[ToolDefinition],
        temperature: float = 0.1,
    ) -> LLMResponse: ...
```

- **Primary Provider:** Google Gemini (`gemini-2.5-flash` or `gemini-2.5-pro` via `google-genai` SDK) with native function calling.
- **Fallback/Swappable Provider:** OpenAI-compatible tool-calling adapter (configurable via `LLM_PROVIDER` env var).
- **Missing Key Handling:** If `GEMINI_API_KEY` is absent or invalid, the orchestrator raises a structured `LLMUnavailableError` surfaced cleanly to the UI; deterministic workflows (Wizard, CP-SAT Optimization, Disruption Centre, What-If Lab) remain 100% operational.

---

## 3. Specialized Workflows

Rather than separate microservices, the lightweight orchestrator routes requests into 5 specialized workflow modes (via system context + workflow-specific tool subsets):

1. **Trip Planning Workflow:** Gathers preferences, queries curated/external activity catalog, runs CP-SAT initial scheduler, validates constraints, computes initial Health Score.
2. **Activity Discovery Workflow:** Filters candidate activities by location, category, weather suitability (indoor/outdoor), opening hours, and remaining budget.
3. **Budget Management Workflow:** Audits spend by category/day, detects overruns, simulates budget cuts, and identifies lowest-utility items to trim.
4. **Disruption Recovery Workflow (Flagship):** Parses disruption event → runs `analyze_disruption_impact` → fetches backup candidates → runs `reoptimize_minimum_change` → runs `validate_itinerary` → generates `Proposal` + `DecisionRecord` for user approval.
5. **Risk Assessment Workflow:** Evaluates weather forecasts, tight transit buffers (`< 30 min`), budget headroom (`< 10%`), and missing backup activities to compute the Trip Health Score and actionable mitigations.

---

## 4. Tool Contracts

All tools use strict Pydantic input/output schemas and return JSON-serializable results with `provenance` metadata.

| Tool Name | Purpose | Mutates Active State? |
| :--- | :--- | :--- |
| `get_trip_state(trip_id)` | Retrieves current Trip Digital Twin summary, active version, activities, transport, stays, and health score. | No |
| `get_weather_forecast(lat, lon, dates)` | Fetches Open-Meteo forecast (or cached/simulated weather) with precipitation & risk flags. | No |
| `search_candidate_activities(destination, categories, max_cost, indoor_only)` | Queries curated activity catalog for feasible replacements or additions. | No |
| `compute_budget_breakdown(trip_id, proposed_activity_ids)` | Deterministic calculation of total cost, daily spend, and remaining budget. | No |
| `analyze_disruption_impact(trip_id, disruption_type, payload)` | Identifies directly & indirectly affected activities, locked bookings, and time/budget deltas. | No |
| `run_cp_sat_optimizer(trip_id, mode, locked_ids, excluded_ids, new_budget, arrival_shift_min)` | Runs Google OR-Tools CP-SAT (`initial` or `minimum_change` mode). Returns optimal schedule or `INFEASIBLE` diagnostics. | No |
| `validate_itinerary_constraints(trip_id, candidate_schedule)` | Independent validator checking all 9 hard constraints. | No |
| `run_what_if_simulation(trip_id, scenario_type, parameters)` | Runs isolated snapshot simulation and returns `ComparisonDiff`. | No |
| `create_change_proposal(trip_id, trigger, summary, proposed_schedule, decision_evidence)` | Persists a pending `Proposal` and `DecisionRecord` for user approval. | Creates pending proposal only |

---

## 5. Tool-Calling Lifecycle & Bounded Execution

```mermaid
stateDiagram-v2
    [*] --> InterpretIntent: User Message / Disruption Event
    InterpretIntent --> SelectTool: LLM chooses tool + args
    SelectTool --> ValidateArgs: Pydantic schema check
    ValidateArgs --> ExecuteTool: Valid args
    ValidateArgs --> ToolError: Invalid args (return error to LLM)
    ExecuteTool --> ObserveResult: Tool returns structured JSON
    ToolError --> ObserveResult
    ObserveResult --> CheckBudget: iteration < MAX_ITERATIONS (8)?
    CheckBudget --> SelectTool: Needs more info / re-solve
    CheckBudget --> SynthesizeResponse: Done or max iterations reached
    SynthesizeResponse --> VerifyGrounding: Ensure no fabricated numbers/bookings
    VerifyGrounding --> [*]: Return response + pending Proposal (if any)
```

- **Bounded Iterations:** Hard cap of `MAX_TOOL_ITERATIONS = 8` per turn to prevent infinite loops and control latency/cost.
- **Schema Validation:** Every LLM tool-call argument dict is validated against its Pydantic model. Validation errors are fed back to the LLM as a tool error so it can self-correct.
- **Infeasibility Handling:** If `run_cp_sat_optimizer` returns `INFEASIBLE`, the orchestrator does **not** invent a schedule. It inspects `violated_constraints` and explains the exact trade-off to the user (e.g., *"With a ₹5,000 budget cut, keeping all 5 paid activities is infeasible; removing X or switching Y to a free beach option restores feasibility."*).

---

## 6. Structured Trip Memory

Instead of a vector database, Reroute AI maintains **Structured Trip Memory** directly inside the Digital Twin:
- **Short-term Working Memory:** Current conversation turns (last 10 messages) + active tool results in the current run.
- **Long-term Persistent Memory:**
  - `TripConstraints` & `Preferences`
  - `DecisionRecord` log (past approvals/rejections so the agent knows what the user previously rejected)
  - Active `Disruption` records

---

## 7. Approval Boundaries & Failure Handling

- **Read-Only vs. Consequential Actions:**
  - Reading state, checking weather, running simulations, and proposing plans are **autonomous**.
  - Committing a modified itinerary, removing a booked activity, or changing trip budget requires **explicit user approval** (`POST /proposals/{id}/approve`).
- **Failure Handling:**
  - LLM timeout (`20s`) or API error → 1 retry with exponential backoff (`1s`), then return structured error prompting user to use deterministic Disruption/What-If controls.
  - Tool execution exception → caught, logged to `DecisionRecord`, and returned cleanly to the orchestrator without corrupting DB state.
