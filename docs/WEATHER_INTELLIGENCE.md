# Weather Intelligence — Reroute AI

## 1. Forecast Horizon Semantics
`WeatherHorizonStatus` distinguishes:
- `available_forecast`: Dates within Open-Meteo's 16-day horizon (`today .. today + 15 days`).
- `outside_forecast_horizon`: Future dates beyond 16 days (e.g., Feb 10–14, 2027 demo from Jan 2, 2027). Current weather is **never** substituted.
- `historical`: Past trip dates.
- `simulated`: User-triggered hypothetical weather in What-if Lab.
- `unavailable`: Missing coordinates or provider outage.

## 2. Weather Advisory Engine (`WeatherAdvisoryEngine`)
- Evaluates `is_outdoor`, `weather_sensitive`, `precipitation_prob_pct`, `precipitation_mm`, `wind_speed_max_kmh`, and `is_severe_rain`.
- Outputs `low_concern`, `moderate_concern`, `high_concern`, or `insufficient_information`.
- **Non-destructive:** Advisories never mark venues as closed or mutate the active itinerary; users can inspect backups or run a simulated weather scenario in `/trips/[id]/simulate`.
