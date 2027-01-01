# UI/UX Design Specification — Reroute AI

## 1. Design Philosophy & Aesthetic

- **Theme:** Clean, high-contrast "Mission Control for Travel" — crisp off-white canvas (`#F8FAFC`), deep slate ink (`#0F172A`), electric teal primary (`#0D9488`), amber warning (`#D97706`), emerald healthy (`#059669`), and coral disruption alert (`#E11D48`).
- **Typography:** `Inter` / `Plus Jakarta Sans` for UI, `JetBrains Mono` for times, INR currency, version numbers, and solver metrics.
- **Anti-Chatbot Principle:** The AI Assistant is a **docked co-pilot panel**, never the primary screen. The Trip Digital Twin (Timeline, Map, Budget, Health, Diff) is always front and center.
- **Data Provenance Badges:** Every metric or card shows a subtle pill (`LIVE`, `CACHED`, `ESTIMATED`, `SIMULATED`, `DEMO DATA`) so users always know data origin.

---

## 2. Information Architecture: 6 Consolidated Primary Screens

The 12 required UI capabilities are consolidated into **6 primary screens** using reusable components:

1. **Landing Page (`/`)**
   - Hero with tagline *"Your plans change. Your trip adapts."*
   - Two primary CTAs: **"Launch Kerala Demo (5 Days • ₹37,500)"** and **"Plan New Trip"**.
2. **Trip Creation Wizard (`/new`)**
   - 3-step progressive form: (1) Origin, Destination, Dates, Travellers; (2) Budget & Transport/Stay tier; (3) Interest sliders & preferences.
   - Displays transparent data-availability notice if destination is outside the curated catalog.
3. **Main Trip Workspace (`/trips/[id]`)**
   - Top Command Bar: Trip title, `DEMO DATA` badge (if demo), Version selector (`v1`, `v2`), and **Trip Health & Risk Card** pill.
   - Reusable split/tabbed panels: **Day-by-Day Timeline** (with backup recommendations), **Interactive Leaflet Map**, **Budget Analytics (Recharts)**, and docked **AI Travel Assistant** drawer.
4. **Disruption & What-If Simulation Lab (`/trips/[id]/simulate`)**
   - Combines **Disruption Management Centre**, **What-If Simulation Laboratory** (`SIMULATION MODE` isolated banner), and **Original vs. Revised Itinerary Comparison** diff modal with explicit Approve/Reject controls.
5. **Decision History & Audit Log (`/trips/[id]/decisions`)**
   - Chronological `DecisionRecord` cards showing trigger, tools executed, constraint validation pass/fail, cost delta, provenance, and approval status.
6. **Demo & Workspace Controls (`/settings`)**
   - Local/controlled demo mode notice (authentication deferred), demo dataset reset, and provenance legend (`CURATED`, `ESTIMATED`, `SIMULATED`, `CACHED`, `LIVE`).

---

## 3. Responsive & State Handling

- **Desktop (`>=1280px`):** Timeline + Map side-by-side; AI Assistant docked right.
- **Tablet/Mobile:** Stacked tabs; AI Assistant becomes a bottom sheet / modal.
- **States:** Skeleton loaders during CP-SAT solving, explicit empty states, and non-blocking error banners with retry/fallback notices.
