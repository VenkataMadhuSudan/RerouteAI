# Demo & LinkedIn Strategy — Reroute AI

## 1. Three-Minute Product Demonstration Script

**Goal:** Prove Reroute AI is a mathematically grounded, agentic Trip Digital Twin—not a chatbot wrapper.

- **0:00 – 0:30 | Hook & Problem:**  
  *"Static itineraries break the moment real life happens."* Show the Landing Page (`Your plans change. Your trip adapts.`) and click **"Launch Kerala Demo (5 Days • 5 Travellers • ₹37,500)"**.
- **0:30 – 1:05 | Trip Digital Twin & Health Score:**  
  Tour the Main Dashboard: Day-by-Day Timeline (`v1`), Leaflet Map with routed pins, Recharts Budget Breakdown (`₹37,500`), and Trip Health Score (`88/100`). Point out the `DEMO DATA` and `CURATED` provenance badges.
- **1:05 – 1:55 | Flagship Scenario A — 6-Hour Train Delay (Minimum-Change Recovery):**  
  Open the AI Assistant / Disruption Centre and trigger *"Sabari Express delayed by 6 hours"*.  
  Highlight:
  1. The agent calls `analyze_disruption_impact` → `run_cp_sat_optimizer` → `validate_itinerary_constraints`.
  2. **Original vs. Revised Diff:** Only Day 1 morning shifts; Days 2–5 and locked houseboat stay untouched!
  3. Click **Approve & Commit** → Version bumps to `v2`, Decision History logs the full audit trail.
- **1:55 – 2:30 | Scenario B — Weather Disruption (Indoor Backup Swap):**  
  Trigger *"Simulated Heavy Rainfall on Day 3"*. Show outdoor trek automatically swapped for an indoor Kathakali/Spice Museum backup with zero budget overrun.
- **2:30 – 3:00 | Scenario C — What-If Lab (₹5,000 Budget Cut) & Closing:**  
  Open **What-If Simulation Lab**, apply `-₹5,000` budget cut. Show `SIMULATION MODE (Active Trip Unchanged)` banner, side-by-side cost/activity diff, and Health Score update. Close with tagline: *"Reroute AI: Your plans change. Your trip adapts."*

---

## 2. Judging Criteria Alignment

| Criterion (Weight) | How Reroute AI Maximizes Score |
| :--- | :--- |
| **Problem Understanding (15%)** | Models real multi-constraint travel coupling (train delays, weather, group budget, locked bookings). |
| **Prototype Quality & UX (20%)** | Mission-control dashboard (Timeline + Leaflet Map + Recharts + Diff + Health Score) with zero fake stats. |
| **AI Integration (25%)** | True tool-calling orchestrator with Pydantic validation, bounded loops, and human approval gate. |
| **Innovation & Creativity (15%)** | Trip Digital Twin + OR-Tools CP-SAT Minimum-Change Recovery + Isolated What-If Simulation Lab. |
| **LinkedIn Content & Engagement (25%)** | High-visual-impact 60-sec screen-recorded demo + architecture carousel + technical storytelling. |

---

## 3. LinkedIn Content Plan (25% of Evaluation!)

1. **Launch Post (Video/GIF Demo):** 60-second fast-cut video showing *"Train delayed 6 hours → Reroute AI repairs Day 1 in 400ms without breaking Days 2–5"*.
2. **Technical Deep-Dive Carousel:** *"Why we paired an LLM with Google OR-Tools CP-SAT instead of letting an LLM do scheduling math."* Include the Architecture Mermaid diagram and Minimum-Change Diff screenshot.
3. **Interactive Poll / Engagement Hook:** Ask network: *"What's the worst trip disruption you've had to replan mid-vacation?"*
