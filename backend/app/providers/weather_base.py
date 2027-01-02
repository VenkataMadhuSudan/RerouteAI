"""Provider-agnostic WeatherProvider interface and typed Pydantic v2 models."""

from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Protocol
from pydantic import BaseModel, Field


class WeatherHorizonStatus(str, Enum):
    CURRENT_WEATHER = "current_weather"
    AVAILABLE_FORECAST = "available_forecast"
    OUTSIDE_FORECAST_HORIZON = "outside_forecast_horizon"
    HISTORICAL = "historical"
    SIMULATED = "simulated"
    UNAVAILABLE = "unavailable"


class WeatherConcernLevel(str, Enum):
    LOW = "low_concern"
    MODERATE = "moderate_concern"
    HIGH = "high_concern"
    INSUFFICIENT = "insufficient_information"


class DailyWeatherForecast(BaseModel):
    date: date
    temp_max_c: float | None = None
    temp_min_c: float | None = None
    apparent_temp_max_c: float | None = None
    precipitation_prob_pct: int | None = None
    precipitation_mm: float | None = None
    wind_speed_max_kmh: float | None = None
    weather_code: int | None = None
    condition_label: str = "Unknown"
    is_severe_rain: bool = False


class WeatherForecastResult(BaseModel):
    provider: str
    source_type: str = "live"  # live, cached, simulated, unavailable
    horizon_status: WeatherHorizonStatus
    location_name: str
    lat: float
    lon: float
    timezone: str = "UTC"
    retrieved_at: datetime
    expires_at: datetime | None = None
    cached: bool = False
    fallback_used: bool = False
    attribution: str = "Weather data by Open-Meteo.com (CC BY 4.0)"
    limitations: list[str] = Field(default_factory=list)
    horizon_message: str | None = None
    daily_forecasts: list[DailyWeatherForecast] = Field(default_factory=list)


class ActivityWeatherAdvisory(BaseModel):
    activity_id: str | None = None
    activity_name: str
    day_index: int
    date: date
    is_outdoor: bool
    weather_sensitive: bool
    concern_level: WeatherConcernLevel
    advisory_summary: str
    recommended_action: str | None = None
    observation: DailyWeatherForecast | None = None
    horizon_status: WeatherHorizonStatus
    provenance: str = "live"


class TripWeatherReport(BaseModel):
    trip_id: str
    destination: str
    horizon_status: WeatherHorizonStatus
    horizon_message: str | None = None
    provider: str
    retrieved_at: datetime
    cached: bool = False
    fallback_used: bool = False
    attribution: str
    limitations: list[str] = Field(default_factory=list)
    daily_forecasts: list[DailyWeatherForecast] = Field(default_factory=list)
    advisories: list[ActivityWeatherAdvisory] = Field(default_factory=list)


class WeatherProvider(Protocol):
    """Typed protocol for external weather forecast providers."""

    @property
    def provider_name(self) -> str: ...

    def get_forecast(
        self,
        *,
        lat: float,
        lon: float,
        location_name: str,
        start_date: date,
        end_date: date,
    ) -> WeatherForecastResult: ...
