"""Opt-in live external provider verification for Phase 5.1 (never run in unit tests)."""

from __future__ import annotations

import asyncio
from datetime import date, timedelta

from app.config import settings
from app.providers.open_meteo import OpenMeteoProvider
from app.providers.osrm import OSRMProvider


async def main() -> None:
    today = date.today()
    print("=== 1. LIVE OPEN-METEO NEAR-TERM FORECAST (KOCHI) ===")
    om = OpenMeteoProvider()
    near = om.get_forecast(
        lat=9.9312,
        lon=76.2673,
        location_name="Kochi, Kerala",
        start_date=today,
        end_date=today + timedelta(days=3),
        today_utc=today,
    )
    print("status:", near.horizon_status.value, "tz:", near.timezone, "days:", len(near.daily_forecasts))
    for d in near.daily_forecasts:
        print(" ", d.date, d.condition_label, f"{d.temp_max_c}C", f"rain={d.precipitation_prob_pct}%")

    print("\n=== 2. OPEN-METEO HORIZON GUARD (FEB 2027 DEMO DATES) ===")
    far = om.get_forecast(
        lat=9.9312,
        lon=76.2673,
        location_name="Kerala",
        start_date=date(2027, 2, 10),
        end_date=date(2027, 2, 14),
        today_utc=today,
    )
    print("status:", far.horizon_status.value, "msg:", far.horizon_message)

    print("\n=== 3. LIVE OSRM ROAD ROUTE & MATRIX ===")
    osrm = OSRMProvider()
    rt = osrm.get_route_geometry(
        origin_id="fort_kochi",
        origin_name="Fort Kochi",
        origin_lat=9.9658,
        origin_lon=76.2421,
        dest_id="munnar",
        dest_name="Munnar Tea Plantation",
        dest_lat=10.0889,
        dest_lon=77.0595,
    )
    if rt:
        print("route_type:", rt.route_type.value, "dist_km:", rt.distance_km, "dur_min:", rt.duration_min, "pts:", len(rt.geometry_coords))
    else:
        print("OSRM route unavailable")

    tbl = osrm.get_table_matrix([
        ("ernakulam_jn", 9.9816, 76.2999),
        ("fort_kochi", 9.9658, 76.2421),
        ("mattancherry", 9.9579, 76.2594),
    ])
    if tbl:
        print("matrix_durations:", tbl.durations_min)
    else:
        print("OSRM table unavailable")

    print("\nLIVE_PROVIDER_CONFIG:", settings.llm_provider, settings.llm_fallback_provider)


if __name__ == "__main__":
    asyncio.run(main())
