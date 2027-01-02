"""OSRM road routing and table-matrix provider (free non-commercial demo server)."""

from __future__ import annotations

import logging
import math
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from app.config import settings
from app.providers.routing_base import (
    MatrixBatchResult,
    RouteGeometryResult,
    RouteSegmentType,
)
from app.schemas.common import DataProvenance
from app.services.provider_cache import routing_cache

logger = logging.getLogger("reroute_ai.providers.osrm")

SUPPORTED_OSRM_PROFILES = {
    "driving": "driving",
    "road_regional": "driving",
    "road_urban": "driving",
    "road_highway": "driving",
    "walking": "foot",
    "foot": "foot",
    "bike": "bike",
}


class OSRMProvider:
    """OSRM /table/v1 and /route/v1 client with 1 req/s pacing, caching, and cooldown."""

    _rate_lock = threading.Lock()
    _last_call_monotonic = 0.0

    def __init__(
        self,
        *,
        base_url: str | None = None,
        timeout_seconds: float | None = None,
        cooldown_seconds: float = 60.0,
    ) -> None:
        self._base_url = (base_url or settings.osrm_base_url).rstrip("/")
        self._timeout = timeout_seconds or settings.osrm_timeout_seconds
        self._cooldown_seconds = cooldown_seconds
        self._cooldown_until = 0.0
        self._last_status = "configured"

    @property
    def provider_name(self) -> str:
        return "osrm"

    def status_summary(self) -> dict[str, Any]:
        return {
            "provider": self.provider_name,
            "configured": True,
            "requires_api_key": False,
            "status": self._last_status,
            "in_cooldown": time.monotonic() < self._cooldown_until,
            "max_table_locations": 100,
            "attribution": "Routing by OSRM / OpenStreetMap",
        }

    def _pace_request(self) -> None:
        """Respect OSRM public demo policy (~1 request/second)."""
        with OSRMProvider._rate_lock:
            now = time.monotonic()
            elapsed = now - OSRMProvider._last_call_monotonic
            if elapsed < 1.05:
                time.sleep(1.05 - elapsed)
            OSRMProvider._last_call_monotonic = time.monotonic()

    @staticmethod
    def _profile(mode: str) -> str:
        return SUPPORTED_OSRM_PROFILES.get(mode, "driving")

    def get_table_matrix(
        self,
        locations: list[tuple[str, float, float]],
        *,
        mode: str = "driving",
    ) -> MatrixBatchResult | None:
        """Fetch pairwise road durations/distances in a single /table/v1 batch call."""
        if len(locations) < 2 or len(locations) > 100:
            return None

        profile = self._profile(mode)
        sig = "|".join(f"{lid}:{lat:.4f},{lon:.4f}" for lid, lat, lon in locations)
        cache_key = f"osrm_tbl:{profile}:{sig}"
        cached = routing_cache.get(cache_key)
        if isinstance(cached, MatrixBatchResult):
            return cached.model_copy(update={"cached": True, "provenance": DataProvenance.CACHED})

        if not settings.enable_live_external_providers or time.monotonic() < self._cooldown_until:
            return None

        # OSRM expects lon,lat order
        coords_param = ";".join(f"{lon:.6f},{lat:.6f}" for _, lat, lon in locations)
        url = f"{self._base_url}/table/v1/{profile}/{coords_param}"
        params = {"annotations": "duration,distance"}

        try:
            self._pace_request()
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.get(url, params=params)
            if resp.status_code == 429:
                self._last_status = "rate_limited"
                self._cooldown_until = time.monotonic() + self._cooldown_seconds
                return None
            resp.raise_for_status()
            data = resp.json()
            if data.get("code") != "Ok":
                return None
            self._last_status = "connectivity_verified"
        except Exception as exc:
            self._last_status = "unavailable"
            self._cooldown_until = time.monotonic() + self._cooldown_seconds
            logger.warning("OSRM table request failed: %s", type(exc).__name__)
            return None

        durations_raw = data.get("durations") or []
        distances_raw = data.get("distances") or []
        durations_min: dict[tuple[str, str], int | None] = {}
        distances_km: dict[tuple[str, str], float | None] = {}

        for i, (o_id, _, _) in enumerate(locations):
            for j, (d_id, _, _) in enumerate(locations):
                if i == j:
                    durations_min[(o_id, d_id)] = 0
                    distances_km[(o_id, d_id)] = 0.0
                    continue
                dur_s = durations_raw[i][j] if i < len(durations_raw) and j < len(durations_raw[i]) else None
                dist_m = distances_raw[i][j] if i < len(distances_raw) and j < len(distances_raw[i]) else None
                if dur_s is None:
                    durations_min[(o_id, d_id)] = None
                    distances_km[(o_id, d_id)] = None
                else:
                    durations_min[(o_id, d_id)] = max(1, int(math.ceil(float(dur_s) / 60.0)))
                    distances_km[(o_id, d_id)] = round(float(dist_m) / 1000.0, 2) if dist_m is not None else None

        res = MatrixBatchResult(
            durations_min=durations_min,
            distances_km=distances_km,
            provider=self.provider_name,
            provenance=DataProvenance.LIVE,
            retrieved_at=datetime.now(timezone.utc),
            cached=False,
            fallback_used=False,
            limitations=[
                "OSRM road durations reflect free-flow road network speeds, not live traffic.",
            ],
        )
        routing_cache.set(cache_key, res, ttl_seconds=settings.provider_cache_ttl_seconds)
        return res

    def get_route_geometry(
        self,
        *,
        origin_id: str,
        origin_name: str,
        origin_lat: float,
        origin_lon: float,
        dest_id: str,
        dest_name: str,
        dest_lat: float,
        dest_lon: float,
        mode: str = "driving",
    ) -> RouteGeometryResult | None:
        """Fetch GeoJSON road route geometry between two coordinates."""
        profile = self._profile(mode)
        cache_key = f"osrm_rt:{profile}:{origin_lat:.4f},{origin_lon:.4f}:{dest_lat:.4f},{dest_lon:.4f}"
        cached = routing_cache.get(cache_key)
        if isinstance(cached, RouteGeometryResult):
            return cached.model_copy(
                update={
                    "origin_id": origin_id,
                    "dest_id": dest_id,
                    "origin_name": origin_name,
                    "dest_name": dest_name,
                    "cached": True,
                    "provenance": DataProvenance.CACHED,
                }
            )

        if not settings.enable_live_external_providers or time.monotonic() < self._cooldown_until:
            return None

        url = f"{self._base_url}/route/v1/{profile}/{origin_lon:.6f},{origin_lat:.6f};{dest_lon:.6f},{dest_lat:.6f}"
        params = {"overview": "simplified", "geometries": "geojson"}

        try:
            self._pace_request()
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.get(url, params=params)
            if resp.status_code == 429:
                self._last_status = "rate_limited"
                self._cooldown_until = time.monotonic() + self._cooldown_seconds
                return None
            resp.raise_for_status()
            data = resp.json()
            if data.get("code") != "Ok" or not data.get("routes"):
                return None
            self._last_status = "connectivity_verified"
        except Exception as exc:
            self._last_status = "unavailable"
            self._cooldown_until = time.monotonic() + self._cooldown_seconds
            logger.warning("OSRM route request failed: %s", type(exc).__name__)
            return None

        route = data["routes"][0]
        raw_coords = (route.get("geometry") or {}).get("coordinates") or []
        # Convert GeoJSON [lon, lat] -> Leaflet [lat, lon]
        lat_lon_coords = [(float(pt[1]), float(pt[0])) for pt in raw_coords if len(pt) >= 2]
        dur_min = max(1, int(math.ceil(float(route.get("duration", 0)) / 60.0)))
        dist_km = round(float(route.get("distance", 0)) / 1000.0, 2)
        now_utc = datetime.now(timezone.utc)

        res = RouteGeometryResult(
            origin_id=origin_id,
            dest_id=dest_id,
            origin_name=origin_name,
            dest_name=dest_name,
            route_type=RouteSegmentType.ROAD_ROUTE,
            distance_km=dist_km,
            duration_min=dur_min,
            geometry_coords=lat_lon_coords,
            mode=profile,
            provider=self.provider_name,
            provenance=DataProvenance.LIVE,
            confidence="high",
            retrieved_at=now_utc,
            expires_at=now_utc + timedelta(seconds=settings.provider_cache_ttl_seconds),
            cached=False,
            fallback_used=False,
            limitations=["Road duration reflects OSRM road network speeds, not live traffic."],
        )
        routing_cache.set(cache_key, res, ttl_seconds=settings.provider_cache_ttl_seconds)
        return res
