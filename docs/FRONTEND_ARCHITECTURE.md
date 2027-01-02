# Frontend Architecture — Reroute AI (Phase 4.3)

## 1. Stack & Versions
- **Framework:** Next.js `15.1.7` (App Router), React `19.0.0`, TypeScript `5.7.3` (`strict: true`)
- **Styling & Motion:** Tailwind CSS `4.0.8`, Framer Motion `12.4.7`, Lucide React `0.475.0`
- **Charts & Maps:** Recharts, Leaflet (`ssr: false` dynamic import) + OpenStreetMap tiles
- **Forms & Data:** React Hook Form `7.54.2`, Zod `3.24.2`, TanStack Query `5.66.0`
- **Testing:** Vitest `3.0.6`, React Testing Library `16.2.0`, jsdom `26.0.0`, Playwright Chromium E2E QA

## 2. Application Routes
- `/`: Editorial landing page (Hero, How It Works, Sample Recovery Preview, Capabilities, live My Trips section with destination cards, Final CTA, Footer).
- `/new`: 6-step Trip Creation Wizard (`Destination`, `Dates & Group`, `Budget`, `Interests`, `Preferences`, `Review`).
- `/trips/[id]`: Flagship Trip Workspace (`DestinationHeader`, `Overview`, `Itinerary & Map`, `Budget`, `Bookings`, `OptimizationPreviewPanel`, `TripReadinessCard`, and docked `AIAssistantDrawer` with `ProposalCard`).
- `/trips/[id]/simulate`: Interactive Disruption Centre & What-If Simulation Lab (3 one-click presets, 8 scenario controls, `ItineraryComparisonView`, `ComparisonMapView`, `InfeasibilityPanel`, safe `POST /recover` -> explicit `Approve` / `Reject`).
- `/trips/[id]/decisions`: Decision Timeline (with AI, Simulation, Approved, Rejected filters) & Immutable Version History with version-to-version comparison.

## 3. Typed Backend API Client (`frontend/src/lib/api.ts`)
- Reads `NEXT_PUBLIC_API_BASE_URL` (default `http://127.0.0.1:8000/api/v1`).
- Enforces `15s` request timeouts (`20s` for `/optimize`, `45s` for `/agent/chat`), `AbortSignal` cancellation, structured `ApiError` (`404`, `409`, `422`, `500`, `NETWORK_ERROR`), and zero auto-retries on `POST` mutations.
- `loadKeralaDemo()` calls `POST /demo/kerala` without `reset=true` and navigates dynamically to `/trips/{twin.trip.id}`.
- `optimizePreview(tripId, { createProposal: true })` returns a full `OptimizationResult` with server-persisted `proposal_id` for explicit approval via `approveProposal` / `rejectProposal`.
