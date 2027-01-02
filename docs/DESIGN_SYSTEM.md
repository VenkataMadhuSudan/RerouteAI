# Design System — Reroute AI

## 1. Brand & Colour Tokens (`frontend/src/styles/tokens.ts`)
- **Primary Navy:** `#102A43`
- **Primary Teal:** `#087F8C` (Hover: `#066670`, Soft tint: `#E6F4F5`)
- **Success Emerald:** `#10B981` (Soft tint: `#ECFDF5`)
- **Page Background:** `#F8FAF9`
- **Surface:** `#FFFFFF`
- **Secondary Text:** `#64748B`
- **Warning / Danger:** `#F59E0B` / `#EF4444`

## 2. Typography & Accessibility
- **Display / Headings:** `Manrope` (weights 500–800)
- **Body:** `Inter` (weights 400–700)
- **Accessibility:** Visible `#087F8C` focus rings (`:focus-visible`), semantic landmarks (`header`, `nav`, `main`, `aside`, `footer`), `DarkOutlineButton` for accessible contrast on `#102A43` dark surfaces, `prefers-reduced-motion` support, and `overflow-x: hidden` mobile safety.

## 3. Data Visualization & Map Tokens (Phase 4.2)
- **Recharts Budget Palette:** `#087F8C` (Teal), `#102A43` (Navy), `#10B981` (Emerald), `#F59E0B` (Amber), `#64748B` (Slate), `#0EA5E9` (Sky).
- **Leaflet Map Markers:** Day-indexed numbered circular pins with high-contrast white numerals and dashed approximate straight-line route polylines (`Approx. straight-line path`).
