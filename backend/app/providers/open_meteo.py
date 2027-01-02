"""Open-Meteo weather forecast provider (free non-commercial API, CC BY 4.0)."""

from __future__ import annotations

import logging
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx

from app.config import settings
from app.providers.weather_base import (
    DailyWeatherForecast,
    WeatherForecastResult,
    WeatherHorizonStatus,
)
from app.services.provider_cache import weather_cache

logger = logging.getLogger("reroute_ai.providers.open_meteo")

WMO_CODES: dict[int, str] = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    71: "Slight snow",
    73: "Moderate snow",
    75: "Heavy snow",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}


class OpenMeteoProvider:
    """Open-Meteo Forecast API client with horizon guard, caching, retries, and cooldown."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        timeout_seconds: float | None = None,
        horizon_days: int | None = None,
        cooldown_seconds: float = 60.0,
    ) -> None:
        self._base_url = base_url or settings.open_meteo_base_url
        self._timeout = timeout_seconds or settings.open_meteo_timeout_seconds
        self._horizon_days = horizon_days or settings.open_meteo_forecast_horizon_days
        self._cooldown_seconds = cooldown_seconds
        self._cooldown_until = 0.0
        self._last_status = "configured"

    @property
    def provider_name(self) -> str:
        return "open_meteo"

    def status_summary(self) -> dict[str, Any]:
        return {
            "provider": self.provider_name,
            "configured": True,
            "requires_api_key": False,
            "status": self._last_status,
            "in_cooldown": time.monotonic() < self._cooldown_until,
            "forecast_horizon_days": self._horizon_days,
            "attribution": "Weather data by Open-Meteo.com (CC BY 4.0)",
        }

    def get_forecast(
        self,
        *,
        lat: float,
        lon: float,
        location_name: str,
        start_date: date,
        end_date: date,
        today_utc: date | None = None,
    ) -> WeatherForecastResult:
        if not (-90.0 <= lat <= 90.0) or not (-180.0 <= lon <= 180.0):
            raise ValueError(f"Invalid coordinates ({lat}, {lon}) for Open-Meteo.")

        now_utc = datetime.now(timezone.utc)
        ref_today = today_utc or now_utc.date()
        max_horizon_date = ref_today + timedelta(days=self._horizon_days - 1)

        if start_date > max_horizon_date:
            avail_from = start_date - timedelta(days=self._horizon_days - 1)
            return WeatherForecastResult(
                provider=self.provider_name,
                source_type="unavailable",
                horizon_status=WeatherHorizonStatus.OUTSIDE_FORECAST_HORIZON,
                location_name=location_name,
                lat=lat,
                lon=lon,
                retrieved_at=now_utc,
                limitations=[
                    f"Open-Meteo provides forecasts up to {self._horizon_days} days ahead (through {max_horizon_date.isoformat()}).",
                    "Current weather is intentionally not substituted for unsupported future dates.",
                ],
                horizon_message=(
                    f"Weather forecasts for this trip aren't available yet. "
                    f"Check again closer to your travel dates (available around {avail_from.strftime('%d %B %Y')})."
                ),
            )

        if end_date < ref_today:
            return WeatherForecastResult(
                provider=self.provider_name,
                source_type="unavailable",
                horizon_status=WeatherHorizonStatus.HISTORICAL,
                location_name=location_name,
                lat=lat,
                lon=lon,
                retrieved_at=now_utc,
                limitations=["Trip dates are in the past; live forecast endpoint covers upcoming dates only."],
                horizon_message="Trip dates are in the past; live weather forecast is not applicable.",
            )

        cache_key = f"om:{lat:.3f}:{lon:.3f}:{start_date.isoformat()}:{end_date.isoformat()}"
        cached_val = weather_cache.get(cache_key)
        if isinstance(cached_val, WeatherForecastResult):
            return cached_val.model_copy(update={"cached": True, "source_type": "cached"})

        if not settings.enable_live_external_providers or time.monotonic() < self._cooldown_until:
            return WeatherForecastResult(
                provider=self.provider_name,
                source_type="unavailable",
                horizon_status=WeatherHorizonStatus.UNAVAILABLE,
                location_name=location_name,
                lat=lat,
                lon=lon,
                retrieved_at=now_utc,
                fallback_used=True,
                limitations=["Live weather provider temporarily unavailable or in cooldown."],
                horizon_message="Live weather forecast is temporarily unavailable.",
            )

        params = {
            "latitude": round(lat, 4),
            "longitude": round(lon, 4),
            "daily": ",".join(
                [
                    "weather_code",
                    "temperature_2m_max",
                    "temperature_2m_min",
                    "apparent_temperature_max",
                    "precipitation_probability_max",
                    "precipitation_sum",
                    "wind_speed_10m_max",
                ]
            ),
            "timezone": "auto",
            "forecast_days": self._horizon_days,
        }

        raw: dict[str, Any] | None = None
        last_err: str | None = None
        for attempt in range(2):
            try:
                with httpx.Client(timeout=self._timeout) as client:
                    resp = client.get(self._base_url, params=params)
                if resp.status_code == 429:
                    self._last_status = "rate_limited"
                    self._cooldown_until = time.monotonic() + self._cooldown_seconds
                    last_err = "Open-Meteo rate limit exceeded (429)."
                    break
                resp.raise_for_status()
                raw = resp.json()
                self._last_status = "connectivity_verified"
                break
            except Exception as exc:
                last_err = f"{type(exc).__name__}: {exc}"
                logger.warning("Open-Meteo attempt %d failed: %s", attempt + 1, last_err)
                if attempt == 0:
                    time.sleep(0.3)

        if raw is None:
            self._last_status = "unavailable"
            self._cooldown_until = time.monotonic() + self._cooldown_seconds
            return WeatherForecastResult(
                provider=self.provider_name,
                source_type="unavailable",
                horizon_status=WeatherHorizonStatus.UNAVAILABLE,
                location_name=location_name,
                lat=lat,
                lon=lon,
                retrieved_at=now_utc,
                fallback_used=True,
                limitations=[last_err or "Open-Meteo request failed."],
                horizon_message="Live weather forecast could not be retrieved right now.",
            )

        daily_block = raw.get("daily") or {}
        dates = daily_block.get("time") or []
        codes = daily_block.get("weather_code") or []
        tmax = daily_block.get("temperature_2m_max") or []
        tmin = daily_block.get("temperature_2m_min") or []
        appmax = daily_block.get("apparent_temperature_max") or []
        pprob = daily_block.get("precipitation_probability_max") or []
        psum = daily_block.get("precipitation_sum") or []
        wind = daily_block.get("wind_speed_10m_max") or []

        forecasts: list[DailyWeatherForecast] = []
        for i, d_str in enumerate(dates):
            try:
                d_val = date.fromisoformat(str(d_str))
            except ValueError:
                continue
            if d_val < start_date or d_val > end_date:
                continue
            code = int(codes[i]) if i < len(codes) and codes[i] is not None else None
            prob = int(pprob[i]) if i < len(pprob) and pprob[i] is not None else None
            rain_mm = float(psum[i]) if i < len(psum) and psum[i] is not None else None
            severe = bool(
                (prob is not None and prob >= 70)
                or (rain_mm is not None and rain_mm >= 10.0)
                or (code is not None and code in {65, 81, 82, 95, 96, 99})
            )
            forecasts.append(
                DailyWeatherForecast(
                    date=d_val,
                    temp_max_c=float(tmax[i]) if i < len(tmax) and tmax[i] is not None else None,
                    temp_min_c=float(tmin[i]) if i < len(tmin) and tmin[i] is not None else None,
                    apparent_temp_max_c=float(appmax[i]) if i < len(appmax) and appmax[i] is not None else None,
                    precipitation_prob_pct=prob,
                    precipitation_mm=rain_mm,
                    wind_speed_max_kmh=float(wind[i]) if i < len(wind) and wind[i] is not None else None,
                    weather_code=code,
                    condition_label=WMO_CODES.get(code, "Forecast available") if code is not None else "Unknown",
                    is_severe_rain=severe,
                )
            )

        is_partial = end_date > max_horizon_date
        limitations = [
            "Forecasts are model-based estimates, not guaranteed local conditions.",
        ]
        if is_partial:
            limitations.append(
                f"Only dates through {max_horizon_date.isoformat()} fall within Open-Meteo's {self._horizon_days}-day forecast horizon."
            )

        result = WeatherForecastResult(
            provider=self.provider_name,
            source_type="live",
            horizon_status=WeatherHorizonStatus.AVAILABLE_FORECAST if forecasts else WeatherHorizonStatus.UNAVAILABLE,
            location_name=location_name,
            lat=lat,
            lon=lon,
            timezone=str(raw.get("timezone") or "UTC"),
            retrieved_at=now_utc,
            expires_at=now_utc + timedelta(seconds=settings.provider_cache_ttl_seconds),
            cached=False,
            fallback_used=False,
            limitations=limitations,
            horizon_message=(
                f"Forecast available through {max_horizon_date.strftime('%d %B %Y')}."
                if is_partial
                else None
            ),
            daily_forecasts=forecasts,
        )
        weather_cache.set(cache_key, result, ttl_seconds=settings.provider_cache_ttl_seconds)
        return result
