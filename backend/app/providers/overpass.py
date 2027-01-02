"""Overpass API (OpenStreetMap) bounded POI discovery provider."""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone
from typing import Any

import httpx

from app.config import settings
from app.services.provider_cache import ProviderCache

logger = logging.getLogger("reroute_ai.providers.overpass")
overpass_cache = ProviderCache(max_entries=128, default_ttl_seconds=3600)


class OverpassProvider:
    """Bounded Overpass QL POI fetcher with rate-limit cooldown and caching."""

    _lock = threading.Lock()
    _last_call = 0.0

    def __init__(
        self,
        *,
        base_url: str | None = None,
        timeout_seconds: float | None = None,
        cooldown_seconds: float = 60.0,
    ) -> None:
        self._base_url = base_url or settings.overpass_base_url
        self._timeout = timeout_seconds or settings.overpass_timeout_seconds
        self._cooldown_seconds = cooldown_seconds
        self._cooldown_until = 0.0

    @property
    def provider_name(self) -> str:
        return "overpass_osm"

    def _pace(self) -> None:
        with OverpassProvider._lock:
            now = time.monotonic()
            if now - OverpassProvider._last_call < 1.2:
                time.sleep(1.2 - (now - OverpassProvider._last_call))
            OverpassProvider._last_call = time.monotonic()

    def search_pois(
        self,
        *,
        lat: float,
        lon: float,
        radius_meters: int = 15000,
        limit: int = 30,
    ) -> tuple[list[dict[str, Any]], bool, str | None]:
        """Return (elements, from_cache, error_message)."""
        radius = max(1000, min(20000, radius_meters))
        cache_key = f"ovp:{lat:.3f}:{lon:.3f}:{radius}:{limit}"
        cached = overpass_cache.get(cache_key)
        if isinstance(cached, list):
            return cached, True, None

        if not settings.enable_live_external_providers or time.monotonic() < self._cooldown_until:
            return [], False, "External Overpass POI discovery is disabled or in cooldown."

        query = (
            f"[out:json][timeout:15];"
            f"("
            f'node["tourism"~"^(attraction|museum|viewpoint|gallery|theme_park)$"](around:{radius},{lat},{lon});'
            f'way["tourism"~"^(attraction|museum|viewpoint|gallery|theme_park)$"](around:{radius},{lat},{lon});'
            f'node["historic"~"^(monument|fort|palace|castle|memorial|ruins)$"](around:{radius},{lat},{lon});'
            f'way["historic"~"^(monument|fort|palace|castle|memorial|ruins)$"](around:{radius},{lat},{lon});'
            f'node["natural"~"^(beach|waterfall|peak)$"](around:{radius},{lat},{lon});'
            f'way["leisure"~"^(park|garden|nature_reserve)$"](around:{radius},{lat},{lon});'
            f");"
            f"out center {min(50, limit * 2)};"
        )

        try:
            self._pace()
            with httpx.Client(
                timeout=self._timeout,
                headers={"User-Agent": settings.nominatim_user_agent},
            ) as client:
                resp = client.post(self._base_url, data={"data": query})
            if resp.status_code == 429:
                self._cooldown_until = time.monotonic() + self._cooldown_seconds
                return [], False, "Overpass API rate limit reached (429)."
            resp.raise_for_status()
            data = resp.json()
            elements = data.get("elements") or []
            overpass_cache.set(cache_key, elements, ttl_seconds=3600)
            return elements, False, None
        except Exception as exc:
            self._cooldown_until = time.monotonic() + self._cooldown_seconds
            logger.warning("Overpass discovery failed: %s", type(exc).__name__)
            return [], False, f"Overpass API unavailable ({type(exc).__name__})."
