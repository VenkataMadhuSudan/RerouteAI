# Routing Methodology — Reroute AI

## 1. Travel-Time Matrix Hierarchy (`RoutingService.build_travel_matrix`)
1. **Explicit curated/trusted overrides**
2. **OSRM `/table/v1/driving` batch matrix** (cached or live, converting meters → km and seconds → conservative ceiling integer minutes; preserving `None` as unreachable rather than falling back to Haversine)
3. **Haversine × detour-factor fallback** (`1.35` regional road factor + `10 min` transition buffer, explicitly tagged `estimated`)
4. **Unavailable** (`available=False`) for missing coordinates or disconnected segments

## 2. Geographical Arrival & Departure Anchors
- **Day 0 Arrival:** `start_first >= arrival_time + 30m + travel_time(arrival_station, first_activity)`
- **Final Day Departure:** `end_last + travel_time(last_activity, departure_station) + 60m <= departure_time`
- Enforced consistently in `ProblemBuilder`, `CPSATItineraryOptimizer` (`AddCircuit` without positive wrap-around), and `ConstraintValidator`.
