# Phase 4.2 Implementation Report — Reroute AI

**Date:** January 1, 2027  
**Scope:** Flagship Trip Workspace (`/trips/[id]`), End-to-End Itinerary Generation & Approval, Interactive Timeline & Leaflet Map, Recharts Budget Analytics, Persistent AI Assistant Drawer, and Phase 4.1 UX Refinements.

---

## 1. Phase 4.1 UX & Copy Refinements
- **Bottom Navy CTA Contrast (`Buttons.tsx`, `page.tsx`):** Added `DarkOutlineButton` (`border-slate-400 bg-transparent text-white hover:border-white hover:bg-slate-800`) so the secondary `"Explore Kerala demo"` button on the `#102A43` navy CTA banner has accessible contrast across default, hover, and focus states.
- **Consumer-Friendly Language:** Removed internal phase/engineering jargon (`Phase 4.1`, `Phase 4.2`, `FEASIBLE`, `Heuristic`, `Projected Expenditure`, `Discretionary Remaining`) from consumer-facing copy and replaced with natural travel phrasing (`"Your suggested itinerary"`, `"Schedule ready"`, `"Itinerary pending"`, `"Trip readiness"`, `"Generate itinerary"`, `"Available to spend"`, `"Estimated expenses"`, `"Arrival updated"`, `"You're in control of every change"`). Technical solver metadata remains available inside expandable detail panels.
- **Landing Copy & Spacing (`page.tsx`):** Updated headings to `"Plan your trip in three simple steps"` and `"Your train is six hours late. What happens next?"` and tightened vertical padding (`py-12 sm:py-16`).
- **Destination Photography on `TripCard` (`TripComponents.tsx`):** Added local Kerala destination imagery (`/images/kerala-hero.jpg` / `/images/kerala-munnar.jpg`) with readable dates, duration, traveller count, and `"Itinerary ready"` / `"Itinerary pending"` status badges.

---

## 2. End-to-End Itinerary Generation & Activation
- **Backend Extension (`backend/app/schemas/optimization.py`, `backend/app/api/v1/router.py`):**
  - Extended `OptimizationRequest` with `create_proposal: bool = False` and `OptimizationResult` with `proposal_id: str | None = None`.
  - When `create_proposal=True` and the CP-SAT solver returns `OPTIMAL` or `FEASIBLE` with `constraint_validation.is_valid == True`, `POST /api/v1/trips/{trip_id}/optimize` persists a `PENDING` `Proposal` record (including `constraint_fingerprint`) and returns its `proposal_id`.
- **Frontend Preview & Approval (`OptimizationPreviewPanel.tsx`, `trips/[id]/page.tsx`):**
  - Clicking **Generate itinerary** calls `optimizePreview(tripId, { createProposal: true })` without mutating the active itinerary.
  - Renders all proposed activities grouped by day alongside estimated cost, estimated travel duration, synchronized Leaflet route pins, validation status, and budget impact.
  - Provides explicit **Use this itinerary** (calls `POST /trips/{trip_id}/proposals/{proposal_id}/approve` with `base_version_id`), **Regenerate**, and **Discard preview** actions.
  - Explicitly distinguishes `OPTIMAL`, `FEASIBLE`, `INFEASIBLE`, `UNKNOWN`, and `MODEL_INVALID` solver statuses—never presenting `UNKNOWN` as impossible.

---

## 3. Flagship Workspace (`/trips/[id]`)
- **`DestinationHeader.tsx`:** Compact cover header with destination photography, origin → destination, formatted dates, duration, traveller count, itinerary status/version badge, inline travel-pace editor (`PATCH /trips/{trip_id}`), and **AI Assistant** toggle.
- **`BudgetAnalytics.tsx`:** 4-card financial summary (`Total group budget`, `Estimated expenses`, `Emergency reserve`, `Available to spend`), Recharts category donut chart, daily spend bar chart, utilization progress bar, per-person breakdown, expense ledger, protected reserve separation notice, and incomplete-estimate warning when transport/accommodation records are absent.
- **`TripReadinessCard.tsx`:** Transparent `Trip readiness` score (`0–100`), expandable 5-component breakdown, missing-information callouts, and non-predictive disclaimer.
- **`ItineraryTimeline.tsx`:** `All days` + per-day tabs (`Day 1..N`), vertical timeline with category icons, indoor/outdoor and fixed/flexible badges, estimated transit connectors, expandable details, and click synchronization with the map.
- **`InteractiveMap.tsx`:** Dynamic client-side Leaflet map (`ssr: false`) with OpenStreetMap tiles, numbered day-colored activity markers, stay markers, dashed approximate straight-line route polylines (explicitly labelled `"Approx. straight-line path"`), `Recenter` control, and tile-error fallback.
- **`BookingsPanel.tsx`:** Displays transportation legs and accommodation stays with explicit demo/curated provenance labels.
- **`AIAssistantDrawer.tsx`:** Fixed right-hand desktop drawer / full-height mobile drawer with `localStorage` (`reroute_conv_${tripId}`) conversation persistence, `New conversation` reset, 5 suggested prompts, collapsible `"How I checked this"` plain-English tool labels + execution durations, and inline `ProposalCard` (`Review changes`, `Approve update` with confirmation dialog, `Dismiss`, and `409 Conflict` stale-proposal handling).

---

## 4. Verification Results
- **Backend (`pytest -v`):** `44 passed, 1 skipped` (`test_postgresql_integration.py` skipped when `TEST_DATABASE_URL` is unset).
- **Frontend (`npm run typecheck; npm run lint; npm test`):** `0` TypeScript errors, `0` ESLint errors, `4` Vitest files / `10` tests passed (`currency.test.ts`, `wizard.test.tsx`, `landing_and_trips.test.tsx`, `workspace_phase4_2.test.tsx`).
- **Production Build (`npm run build`):** Compiled cleanly (`/`, `/new`, `/trips/[id]`).
- **Live Playwright Chromium QA (`frontend/scripts/visual_qa.mjs`):**
  - Zero horizontal overflow (`overflow=false`) across `360x800`, `390x844`, `768x1024`, `1366x768`, `1920x1080`, and mobile workspace `390x844`.
  - `ERRORS_COUNT=0` (no uncaught console or page errors).
  - Screenshots saved and visually inspected in `docs/screenshots/phase_4_2/`.
