# Destination Intelligence (`DestinationResolver`)

Reroute AI resolves arbitrary destinations (cities, tourist hubs, regions, and states) using a two-tier architecture:

1. **Curated Metadata First:** Known demonstration and fallback destinations (`Kerala`, `Goa`, `Jaipur`, `Hyderabad`) resolve deterministically from `CURATED_DESTINATION_META` (`backend/app/db/curated_catalogs.py`) with canonical coordinates, region/country metadata, and broad-region sub-destination hints.
2. **Nominatim (OpenStreetMap) Geocoding:** When `ENABLE_LIVE_EXTERNAL_PROVIDERS=true`, `DestinationResolver.resolve()` (`backend/app/services/destination_resolver.py`) queries Nominatim with:
   - **No keystroke autocomplete:** Geocoding is triggered only on explicit user click (`Verify` button in `/new` or `resolve_destination` AI tool), honoring Nominatim usage policies.
   - **App-wide pacing & caching:** Enforces >= 1.1s between outbound requests and caches results in `nominatim_cache` (24h TTL).
   - **Custom User-Agent:** Configured via `NOMINATIM_USER_AGENT`.
   - **Ambiguity handling:** When multiple distinct candidates are returned (e.g., `Springfield`), `status` is `"ambiguous"` so the user explicitly selects the intended match instead of silently picking an unrelated location.
   - **Honest attribution:** Returns `© OpenStreetMap contributors (Nominatim)`.
