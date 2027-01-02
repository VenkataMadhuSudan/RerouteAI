"""Weather intelligence and transparent activity weather advisory service."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.core.travel_matrix import haversine_km
from app.providers.open_meteo import OpenMeteoProvider
from app.providers.weather_base import (
    ActivityWeatherAdvisory,
    DailyWeatherForecast,
    TripWeatherReport,
    WeatherConcernLevel,
    WeatherForecastResult,
    WeatherHorizonStatus,
    WeatherProvider,
)
from app.schemas.versioning import ScheduledActivitySchema
from app.services.digital_twin import DigitalTwinService


DESTINATION_DEFAULT_COORDS: dict[str, tuple[float, float]] = {
    "kerala": (9.9312, 76.2673),
}


class WeatherAdvisoryEngine:
    """Transparent heuristic advisory engine separating observations from interpretations."""

    @staticmethod
    def assess_activity(
        act: ScheduledActivitySchema,
        act_date: date,
        forecast: DailyWeatherForecast | None,
        horizon_status: WeatherHorizonStatus,
    ) -> ActivityWeatherAdvisory:
        if not act.is_outdoor:
            return ActivityWeatherAdvisory(
                activity_id=act.activity_id,
                activity_name=act.name,
                day_index=act.day_index,
                date=act_date,
                is_outdoor=False,
                weather_sensitive=False,
                concern_level=WeatherConcernLevel.LOW,
                advisory_summary="Indoor activity — low exposure to rain or wind.",
                observation=forecast,
                horizon_status=horizon_status,
                provenance="curated" if forecast is None else "live",
            )

        if forecast is None or horizon_status in {
            WeatherHorizonStatus.OUTSIDE_FORECAST_HORIZON,
            WeatherHorizonStatus.UNAVAILABLE,
            WeatherHorizonStatus.HISTORICAL,
        }:
            return ActivityWeatherAdvisory(
                activity_id=act.activity_id,
                activity_name=act.name,
                day_index=act.day_index,
                date=act_date,
                is_outdoor=True,
                weather_sensitive=True,
                concern_level=WeatherConcernLevel.INSUFFICIENT,
                advisory_summary=(
                    "Weather forecast is not available for this date yet. "
                    "Use the What-if Lab to simulate a hypothetical rain disruption."
                ),
                recommended_action="Run a simulated weather scenario in the What-if Lab if you want to test backup plans.",
                observation=None,
                horizon_status=horizon_status,
                provenance="unavailable",
            )

        prob = forecast.precipitation_prob_pct or 0
        rain_mm = forecast.precipitation_mm or 0.0
        wind = forecast.wind_speed_max_kmh or 0.0

        if forecast.is_severe_rain or prob >= 70 or rain_mm >= 10.0 or wind >= 45.0:
            return ActivityWeatherAdvisory(
                activity_id=act.activity_id,
                activity_name=act.name,
                day_index=act.day_index,
                date=act_date,
                is_outdoor=True,
                weather_sensitive=True,
                concern_level=WeatherConcernLevel.HIGH,
                advisory_summary=(
                    f"High weather concern ({forecast.condition_label}, {prob}% rain probability, "
                    f"{rain_mm:.1f} mm expected). Outdoor sightseeing may be disrupted; venue closure is not confirmed."
                ),
                recommended_action="Consider an indoor backup or simulate a weather disruption before making changes.",
                observation=forecast,
                horizon_status=horizon_status,
                provenance="live",
            )

        if prob >= 40 or rain_mm >= 2.0 or wind >= 30.0:
            return ActivityWeatherAdvisory(
                activity_id=act.activity_id,
                activity_name=act.name,
                day_index=act.day_index,
                date=act_date,
                is_outdoor=True,
                weather_sensitive=True,
                concern_level=WeatherConcernLevel.MODERATE,
                advisory_summary=(
                    f"Moderate weather concern ({forecast.condition_label}, {prob}% rain probability). "
                    "Carry rain protection and keep an indoor backup handy."
                ),
                recommended_action="Review indoor alternatives in the catalog or keep schedule flexible.",
                observation=forecast,
                horizon_status=horizon_status,
                provenance="live",
            )

        return ActivityWeatherAdvisory(
            activity_id=act.activity_id,
            activity_name=act.name,
            day_index=act.day_index,
            date=act_date,
            is_outdoor=True,
            weather_sensitive=True,
            concern_level=WeatherConcernLevel.LOW,
            advisory_summary=f"Low weather concern ({forecast.condition_label}, {prob}% rain probability).",
            observation=forecast,
            horizon_status=horizon_status,
            provenance="live",
        )


class WeatherService:
    """Coordinates destination clustering, Open-Meteo forecasts, and activity risk advisories."""

    @staticmethod
    def _cluster_coords(
        activities: list[ScheduledActivitySchema],
        destination: str,
    ) -> list[tuple[str, float, float]]:
        clusters: list[tuple[str, float, float]] = []
        for act in activities:
            if act.lat == 0.0 and act.lon == 0.0:
                continue
            if not any(haversine_km(act.lat, act.lon, clat, clon) < 15.0 for _, clat, clon in clusters):
                clusters.append((act.name, act.lat, act.lon))
        if not clusters:
            default_pt = DESTINATION_DEFAULT_COORDS.get(destination.strip().lower())
            if default_pt:
                clusters.append((destination, default_pt[0], default_pt[1]))
        return clusters

    @staticmethod
    def get_trip_weather(
        db: Session,
        trip_id: str,
        *,
        provider: WeatherProvider | None = None,
        today_utc: date | None = None,
    ) -> TripWeatherReport:
        # Load snapshot synchronously, then perform external calls outside DB transaction
        snap = DigitalTwinService.get_snapshot(db, trip_id)
        trip = snap.trip
        activities = snap.scheduled_activities

        clusters = WeatherService._cluster_coords(activities, trip.destination)
        if not clusters:
            return TripWeatherReport(
                trip_id=trip.id,
                destination=trip.destination,
                horizon_status=WeatherHorizonStatus.UNAVAILABLE,
                horizon_message="No geographical coordinates are available for this destination yet.",
                provider="open_meteo",
                retrieved_at=datetime.now(timezone.utc),
                attribution="Weather data by Open-Meteo.com (CC BY 4.0)",
                limitations=["Missing destination coordinates."],
            )

        prov = provider or OpenMeteoProvider()
        # Fetch primary cluster and up to 3 distinct regional clusters
        cluster_results: list[tuple[float, float, WeatherForecastResult]] = []
        for loc_name, lat, lon in clusters[:3]:
            if isinstance(prov, OpenMeteoProvider):
                res = prov.get_forecast(
                    lat=lat,
                    lon=lon,
                    location_name=loc_name,
                    start_date=trip.start_date,
                    end_date=trip.end_date,
                    today_utc=today_utc,
                )
            else:
                res = prov.get_forecast(
                    lat=lat,
                    lon=lon,
                    location_name=loc_name,
                    start_date=trip.start_date,
                    end_date=trip.end_date,
                )
            cluster_results.append((lat, lon, res))

        primary_res = cluster_results[0][2]

        # Match each scheduled activity to its nearest cluster forecast on its scheduled date
        advisories: list[ActivityWeatherAdvisory] = []
        for act in activities:
            act_date = trip.start_date + timedelta(days=act.day_index)
            matched_res = primary_res
            if act.lat != 0.0 or act.lon != 0.0:
                matched_res = min(
                    cluster_results,
                    key=lambda c: haversine_km(act.lat, act.lon, c[0], c[1]),
                )[2]
            day_fc = next((f for f in matched_res.daily_forecasts if f.date == act_date), None)
            advisories.append(
                WeatherAdvisoryEngine.assess_activity(
                    act, act_date, day_fc, matched_res.horizon_status
                )
            )

        return TripWeatherReport(
            trip_id=trip.id,
            destination=trip.destination,
            horizon_status=primary_res.horizon_status,
            horizon_message=primary_res.horizon_message,
            provider=primary_res.provider,
            retrieved_at=primary_res.retrieved_at,
            cached=primary_res.cached,
            fallback_used=primary_res.fallback_used,
            attribution=primary_res.attribution,
            limitations=primary_res.limitations,
            daily_forecasts=primary_res.daily_forecasts,
            advisories=advisories,
        )
