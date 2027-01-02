"""Phase 5.1 deterministic mocked tests for Weather, OSRM Routing, Geo Anchors, AI Tools, and REST APIs."""

from __future__ import annotations

from datetime import date, datetime, timezone
from unittest.mock import MagicMock, patch

from app.agent.tool_registry import (
    TOOL_REGISTRY,
    GetDayOptionalArgs,
    _tool_get_route_information,
    _tool_get_weather_forecast,
    _tool_get_weather_risks,
    get_llm_tool_declarations,
)
from app.core.optimizer import CPSATItineraryOptimizer
from app.core.travel_matrix import GeoLocation, TravelTimeMatrix
from app.core.validator import ConstraintValidator, ValidationContext
from app.db.seed_demo import seed_kerala_demo
from app.providers.gemini_provider import GeminiProvider
from app.providers.open_meteo import OpenMeteoProvider
from app.providers.osrm import OSRMProvider
from app.providers.routing_base import MatrixBatchResult, RouteGeometryResult, RouteSegmentType
from app.providers.weather_base import (
    DailyWeatherForecast,
    WeatherConcernLevel,
    WeatherHorizonStatus,
)
from app.schemas.common import DataProvenance
from app.schemas.versioning import ScheduledActivitySchema
from app.services.digital_twin import DigitalTwinService
from app.services.problem_builder import ProblemBuilder
from app.services.provider_cache import routing_cache, weather_cache
from app.services.routing_service import RoutingService
from app.services.weather_service import WeatherAdvisoryEngine, WeatherService


def test_open_meteo_horizon_guard_and_caching():
    weather_cache.clear()
    prov = OpenMeteoProvider(horizon_days=16)

    # 1. Distant future date (Feb 10-14, 2027 from Jan 2, 2027) -> outside_forecast_horizon
    res_future = prov.get_forecast(
        lat=9.9312,
        lon=76.2673,
        location_name="Kerala",
        start_date=date(2027, 2, 10),
        end_date=date(2027, 2, 14),
        today_utc=date(2027, 1, 2),
    )
    assert res_future.horizon_status == WeatherHorizonStatus.OUTSIDE_FORECAST_HORIZON
    assert res_future.daily_forecasts == []
    assert "closer to your travel dates" in (res_future.horizon_message or "")

    # 2. Past date -> historical
    res_past = prov.get_forecast(
        lat=9.9312,
        lon=76.2673,
        location_name="Kerala",
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 5),
        today_utc=date(2027, 1, 2),
    )
    assert res_past.horizon_status == WeatherHorizonStatus.HISTORICAL

    # 3. Near-term date with mocked Open-Meteo response + cache hit on second call
    fake_json = {
        "timezone": "Asia/Kolkata",
        "daily": {
            "time": ["2027-01-03", "2027-01-04"],
            "weather_code": [65, 1],
            "temperature_2m_max": [29.5, 31.0],
            "temperature_2m_min": [23.0, 24.0],
            "apparent_temperature_max": [33.0, 34.0],
            "precipitation_probability_max": [85, 10],
            "precipitation_sum": [18.4, 0.0],
            "wind_speed_10m_max": [22.0, 12.0],
        },
    }
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = fake_json

    from app.config import settings
    prev_live = settings.enable_live_external_providers
    settings.enable_live_external_providers = True
    try:
        with patch("app.providers.open_meteo.httpx.Client") as mock_client_cls:
            mock_client_cls.return_value.__enter__.return_value.get.return_value = mock_resp
            r1 = prov.get_forecast(
                lat=9.9312,
                lon=76.2673,
                location_name="Kochi",
                start_date=date(2027, 1, 3),
                end_date=date(2027, 1, 4),
                today_utc=date(2027, 1, 2),
            )
            assert r1.horizon_status == WeatherHorizonStatus.AVAILABLE_FORECAST
            assert r1.cached is False
            assert len(r1.daily_forecasts) == 2
            assert r1.daily_forecasts[0].is_severe_rain is True
            assert r1.daily_forecasts[0].condition_label == "Heavy rain"

            # Second call hits cache without HTTP request
            r2 = prov.get_forecast(
                lat=9.9312,
                lon=76.2673,
                location_name="Kochi",
                start_date=date(2027, 1, 3),
                end_date=date(2027, 1, 4),
                today_utc=date(2027, 1, 2),
            )
            assert r2.cached is True
            assert mock_client_cls.call_count == 1
    finally:
        settings.enable_live_external_providers = prev_live


def test_weather_advisory_engine_levels():
    act_out = ScheduledActivitySchema(
        activity_id="a1", name="Outdoor Trek", category="nature",
        day_index=0, start_min=540, end_min=720, duration_min=180, is_outdoor=True, lat=10.08, lon=77.05,
    )
    act_in = ScheduledActivitySchema(
        activity_id="a2", name="Tea Museum", category="culture",
        day_index=0, start_min=540, end_min=630, duration_min=90, is_outdoor=False, lat=10.09, lon=77.06,
    )
    severe_fc = DailyWeatherForecast(
        date=date(2027, 1, 3), precipitation_prob_pct=85, precipitation_mm=18.0,
        condition_label="Heavy rain", is_severe_rain=True,
    )

    adv_high = WeatherAdvisoryEngine.assess_activity(
        act_out, date(2027, 1, 3), severe_fc, WeatherHorizonStatus.AVAILABLE_FORECAST
    )
    assert adv_high.concern_level == WeatherConcernLevel.HIGH
    assert "not confirmed" in adv_high.advisory_summary.lower()

    adv_in = WeatherAdvisoryEngine.assess_activity(
        act_in, date(2027, 1, 3), severe_fc, WeatherHorizonStatus.AVAILABLE_FORECAST
    )
    assert adv_in.concern_level == WeatherConcernLevel.LOW

    adv_insuff = WeatherAdvisoryEngine.assess_activity(
        act_out, date(2027, 2, 10), None, WeatherHorizonStatus.OUTSIDE_FORECAST_HORIZON
    )
    assert adv_insuff.concern_level == WeatherConcernLevel.INSUFFICIENT


def test_osrm_coordinate_order_and_unreachable_preservation():
    routing_cache.clear()
    prov = OSRMProvider()
    fake_table = {
        "code": "Ok",
        "durations": [[0, 1250.0], [None, 0]],  # 1250s -> 21 min; reverse is unreachable (None)
        "distances": [[0, 14500.0], [None, 0]],
    }
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = fake_table

    from app.config import settings
    prev_live = settings.enable_live_external_providers
    settings.enable_live_external_providers = True
    try:
        with patch("app.providers.osrm.httpx.Client") as mock_client_cls:
            mock_client_cls.return_value.__enter__.return_value.get.return_value = mock_resp
            # Reset pacing lock for fast unit test
            OSRMProvider._last_call_monotonic = 0.0
            batch = prov.get_table_matrix([("locA", 9.93, 76.26), ("locB", 10.08, 77.05)])
            assert batch is not None
            assert batch.durations_min[("locA", "locB")] == 21
            assert batch.distances_km[("locA", "locB")] == 14.5
            assert batch.durations_min[("locB", "locA")] is None

            # Verify lon,lat order was sent to OSRM
            called_url = mock_client_cls.return_value.__enter__.return_value.get.call_args[0][0]
            assert "76.260000,9.930000;77.050000,10.080000" in called_url
    finally:
        settings.enable_live_external_providers = prev_live

    # Build matrix with fake batch provider and verify unreachable (None) is NOT replaced by Haversine
    fake_prov = MagicMock()
    fake_prov.get_table_matrix.return_value = batch
    matrix = RoutingService.build_travel_matrix(
        [
            GeoLocation("locA", "A", 9.93, 76.26),
            GeoLocation("locB", "B", 10.08, 77.05),
            GeoLocation("locMissing", "Missing", None, None),
        ],
        provider=fake_prov,
        use_live_matrix=True,
    )
    assert matrix.get_duration_min("locA", "locB") == 21
    assert matrix.get_segment("locA", "locB").provenance == DataProvenance.LIVE
    assert matrix.is_reachable("locB", "locA") is False
    assert matrix.is_reachable("locA", "locMissing") is False


def test_arrival_and_departure_geographical_anchors_and_kerala_baseline(db_session):
    trip = seed_kerala_demo(db_session)
    snap = DigitalTwinService.get_snapshot(db_session, trip.id)
    with patch("app.services.routing_service.OSRMProvider.get_table_matrix", return_value=None):
        problem = ProblemBuilder.build(db_session, snap)
    ctx = CPSATItineraryOptimizer._build_validation_context(problem)
    report = ConstraintValidator.validate(snap.scheduled_activities, ctx)
    assert report.is_valid is True, report.violations

    # Now test validator catching arrival->first_activity violation
    bad_first = snap.scheduled_activities[0].model_copy(update={"start_min": 545, "end_min": 665})
    bad_report = ConstraintValidator.validate([bad_first], ctx)
    assert bad_report.is_valid is False
    assert any(v.rule == "arrival_departure_restrictions" for v in bad_report.violations)


def test_ai_weather_and_routing_tools_and_rest_endpoints(client, db_session):
    # Verify all 15 tools sanitize cleanly for Gemini
    decls = get_llm_tool_declarations()
    assert len(decls) == 15
    for d in decls:
        sanitized = GeminiProvider._sanitize_schema(d.parameters_schema)
        assert "$defs" not in str(sanitized)

    assert "get_weather_forecast" in TOOL_REGISTRY
    assert "get_weather_risks" in TOOL_REGISTRY
    assert "get_route_information" in TOOL_REGISTRY

    trip = seed_kerala_demo(db_session)
    with patch("app.services.routing_service.OSRMProvider.get_route_geometry", return_value=None):
        w_out = _tool_get_weather_forecast(db_session, trip.id, GetDayOptionalArgs(day_index=0))
        assert w_out["horizon_status"] == "outside_forecast_horizon"
        r_out = _tool_get_weather_risks(db_session, trip.id, GetDayOptionalArgs(day_index=0))
        assert len(r_out["advisories"]) > 0
        rt_out = _tool_get_route_information(db_session, trip.id, GetDayOptionalArgs(day_index=0))
        assert len(rt_out["days"]) == 1

        # REST endpoints
        assert client.get(f"/api/v1/trips/{trip.id}/weather").status_code == 200
        assert client.get(f"/api/v1/trips/{trip.id}/weather/risks").status_code == 200
        assert client.get(f"/api/v1/trips/{trip.id}/routes").status_code == 200
        assert client.get(f"/api/v1/trips/{trip.id}/routes/day/0").status_code == 200
        prov_res = client.get("/api/v1/providers/status")
        assert prov_res.status_code == 200
        assert prov_res.json()["weather"]["provider"] == "open_meteo"
        assert prov_res.json()["routing"]["provider"] == "osrm"
