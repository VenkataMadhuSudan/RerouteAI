# Dynamic Activity Discovery (`ActivityDiscoveryService`)

`ActivityDiscoveryService.discover()` (`backend/app/services/activity_discovery.py`) enables destination-independent attraction discovery without fabricating prices or opening hours:

1. **Curated Multi-Destination Catalogs:** `Kerala` (22 activities), `Goa` (8), `Jaipur` (7), and `Hyderabad` (6) are seeded idempotently per destination via `ensure_curated_destination_seeded()`.
2. **Bounded Overpass API (OpenStreetMap) POI Discovery:** For any destination with coordinates (from `DestinationResolver` or explicit `lat`/`lon`), `OverpassProvider.search_pois()` (`backend/app/providers/overpass.py`) executes a bounded radius query (`<= 20 km`, `timeout:15`, `out center`) for `tourism`, `historic`, `natural`, and `leisure` tags with 1.2s pacing, 1h caching, and `429` cooldown.
3. **Deduplication & Data Quality:**
   - Overlapping OSM nodes/ways with normalized identical names within 250 m are collapsed.
   - `cost_status` explicitly distinguishes `verified_free` (`fee=no`), `unknown_cost` (`fee=yes` without verified price), `curated`, and `estimated`.
   - `hours_status` distinguishes `provider_supplied`, `curated`, and `estimated`.
4. **Backup Recommendations:** `BackupRecommendationService.get_backups_for_trip()` (`backend/app/services/backup_service.py`) returns up to 3 compatible unscheduled alternatives per scheduled activity, prioritizing indoor options for outdoor stops and respecting remaining discretionary budget, with `requires_validation_before_apply=True`.
