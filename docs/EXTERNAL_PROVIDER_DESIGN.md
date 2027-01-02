# External Provider Design — Reroute AI

## 1. Architecture Overview
External weather and routing providers are isolated behind typed protocols (`WeatherProvider` in `backend/app/providers/weather_base.py` and `RouteGeometryProvider` in `backend/app/providers/routing_base.py`) so domain services (`WeatherService`, `RoutingService`, `ProblemBuilder`) never depend on raw HTTP response shapes.

## 2. Resilience, Caching & Rate Limits
- **Thread-Safe TTL Cache (`backend/app/services/provider_cache.py`):** `weather_cache` (256 entries, 30 min TTL) and `routing_cache` (512 entries, 30 min TTL) key on rounded coordinates, dates, and travel mode.
- **No Open DB Transactions:** `WeatherService` and `RoutingService` load trip snapshots first and execute HTTP requests outside SQLAlchemy sessions.
- **Open-Meteo (`open_meteo.py`):** 8s timeout, 1 retry, 60s cooldown on `429`/error, 16-day forecast horizon guard.
- **OSRM (`osrm.py`):** Thread-safe 1.05s request pacing (`_pace_request`), 8s timeout, 60s cooldown on `429`/error, single-call `/table/v1/` matrix batching (<= 100 locations), and Haversine fallback when offline.
- **Security:** Provider URLs come strictly from typed backend `Settings` (`config.py`); users and the LLM cannot supply arbitrary external URLs.
