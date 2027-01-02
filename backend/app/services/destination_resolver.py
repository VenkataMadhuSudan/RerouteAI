"""Destination resolution service using Nominatim (OSM) + curated metadata + caching."""

from __future__ import annotations

import logging
import threading
import time
from typing import Any
from pydantic import BaseModel, Field

import httpx

from app.config import settings
from app.db.curated_catalogs import CURATED_DESTINATION_META
from app.services.provider_cache import ProviderCache

logger = logging.getLogger("reroute_ai.services.destination_resolver")
destination_cache = ProviderCache(max_entries=256, default_ttl_seconds=86400)


class DestinationCandidate(BaseModel):
    canonical_name: str
    display_name: str
    country: str = ""
    state: str = ""
    lat: float
    lon: float
    bounding_box: list[float] | None = None  # [south, north, west, east]
    timezone: str | None = None
    provider: str
    external_id: str | None = None
    provenance: str = "live"  # curated, live, cached
    is_curated: bool = False
    clusters: list[str] = Field(default_factory=list)


class DestinationResolutionResult(BaseModel):
    query: str
    status: str  # resolved, ambiguous, not_found, provider_unavailable
    candidates: list[DestinationCandidate] = Field(default_factory=list)
    message: str | None = None
    attribution: str = "© OpenStreetMap contributors (Nominatim)"


class DestinationResolver:
    """Explicit destination search & disambiguation (no keystroke autocomplete)."""

    _lock = threading.Lock()
    _last_call = 0.0

    @staticmethod
    def _pace() -> None:
        with DestinationResolver._lock:
            now = time.monotonic()
            if now - DestinationResolver._last_call < 1.1:
                time.sleep(1.1 - (now - DestinationResolver._last_call))
            DestinationResolver._last_call = time.monotonic()

    @classmethod
    def resolve(cls, query: str, *, limit: int = 5) -> DestinationResolutionResult:
        cleaned = " ".join(query.strip().split())
        if len(cleaned) < 2:
            return DestinationResolutionResult(
                query=query,
                status="not_found",
                message="Enter at least 2 characters to search for a destination.",
            )

        norm_key = cleaned.lower()
        curated_matches: list[DestinationCandidate] = []
        if norm_key in CURATED_DESTINATION_META:
            meta = CURATED_DESTINATION_META[norm_key]
            curated_matches.append(
                DestinationCandidate(
                    canonical_name=meta["canonical_name"],
                    display_name=f"{meta['canonical_name']}, {meta['state']}, {meta['country']}",
                    country=meta["country"],
                    state=meta["state"],
                    lat=meta["lat"],
                    lon=meta["lon"],
                    timezone=meta["timezone"],
                    provider="reroute_curated",
                    external_id=f"curated_{norm_key}",
                    provenance="curated",
                    is_curated=True,
                    clusters=list(meta.get("clusters", [])),
                )
            )

        cache_key = f"nom:{norm_key}:{limit}"
        cached = destination_cache.get(cache_key)
        if isinstance(cached, list):
            merged = curated_matches + [
                c.model_copy(update={"provenance": "cached"})
                for c in cached
                if not (curated_matches and c.canonical_name.lower() == norm_key)
            ]
            return DestinationResolutionResult(
                query=cleaned,
                status="resolved" if len(merged) == 1 else "ambiguous",
                candidates=merged[:limit],
            )

        if not settings.enable_live_external_providers:
            if curated_matches:
                return DestinationResolutionResult(
                    query=cleaned,
                    status="resolved",
                    candidates=curated_matches,
                )
            return DestinationResolutionResult(
                query=cleaned,
                status="provider_unavailable",
                message="External destination search is currently disabled; you can still create this trip manually.",
            )

        try:
            cls._pace()
            with httpx.Client(
                timeout=8.0,
                headers={"User-Agent": settings.nominatim_user_agent},
            ) as client:
                resp = client.get(
                    settings.nominatim_base_url,
                    params={
                        "q": cleaned,
                        "format": "jsonv2",
                        "addressdetails": 1,
                        "limit": min(8, limit),
                    },
                )
            resp.raise_for_status()
            rows: list[dict[str, Any]] = resp.json()
        except Exception as exc:
            logger.warning("Nominatim lookup failed: %s", type(exc).__name__)
            if curated_matches:
                return DestinationResolutionResult(
                    query=cleaned,
                    status="resolved",
                    candidates=curated_matches,
                )
            return DestinationResolutionResult(
                query=cleaned,
                status="provider_unavailable",
                message="Destination lookup is temporarily unavailable; you can still enter this destination manually.",
            )

        live_candidates: list[DestinationCandidate] = []
        for r in rows:
            try:
                lat = float(r["lat"])
                lon = float(r["lon"])
            except (KeyError, TypeError, ValueError):
                continue
            addr = r.get("address") or {}
            canonical = (
                addr.get("city")
                or addr.get("town")
                or addr.get("state_district")
                or addr.get("state")
                or str(r.get("name") or cleaned)
            )
            bbox_raw = r.get("boundingbox")
            bbox = [float(x) for x in bbox_raw] if isinstance(bbox_raw, list) and len(bbox_raw) == 4 else None
            live_candidates.append(
                DestinationCandidate(
                    canonical_name=canonical,
                    display_name=str(r.get("display_name") or canonical),
                    country=str(addr.get("country") or ""),
                    state=str(addr.get("state") or ""),
                    lat=lat,
                    lon=lon,
                    bounding_box=bbox,
                    provider="nominatim_osm",
                    external_id=str(r.get("place_id") or ""),
                    provenance="live",
                    is_curated=canonical.lower() in CURATED_DESTINATION_META,
                )
            )

        if live_candidates:
            destination_cache.set(cache_key, live_candidates, ttl_seconds=86400)

        # Combine curated match first, then unique live matches
        combined = list(curated_matches)
        for lc in live_candidates:
            if any(c.display_name == lc.display_name for c in combined):
                continue
            if curated_matches and lc.canonical_name.lower() == curated_matches[0].canonical_name.lower():
                continue
            combined.append(lc)

        if not combined:
            return DestinationResolutionResult(
                query=cleaned,
                status="not_found",
                message=f"No matching destinations found for '{cleaned}'. Check spelling or add activities manually.",
            )

        status = "resolved" if len(combined) == 1 else "ambiguous"
        return DestinationResolutionResult(
            query=cleaned,
            status=status,
            candidates=combined[:limit],
        )
