"""Dynamic destination activity discovery, deduplication, data-quality, and preference ranking."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.travel_matrix import haversine_km
from app.db.curated_catalogs import CURATED_DESTINATION_META, ensure_curated_destination_seeded
from app.db.models import Activity
from app.providers.overpass import OverpassProvider
from app.services.destination_resolver import DestinationResolver

CATEGORY_DURATION_DEFAULTS: dict[str, int] = {
    "beaches": 150,
    "nature": 120,
    "history": 90,
    "culture": 90,
    "adventure": 120,
    "relaxation": 90,
    "food": 75,
    "shopping": 90,
}


class DiscoveredActivityItem(BaseModel):
    activity_id: str
    external_id: str | None = None
    name: str
    destination: str
    area: str
    category: str
    description: str
    lat: float
    lon: float
    open_min: int
    close_min: int
    duration_min: int
    cost_per_person_minor: int
    currency: str = "INR"
    cost_status: str = "curated"  # verified_free, curated, estimated, unknown_cost, user_provided
    hours_status: str = "estimated"  # provider_supplied, curated, estimated
    is_outdoor: bool
    weather_sensitive: bool
    is_backup_candidate: bool
    source: str
    source_url: str | None = None
    provenance: str
    preference_score: int = 50
    relevance_reasons: list[str] = Field(default_factory=list)


class ActivityDiscoveryResponse(BaseModel):
    destination: str
    resolved_lat: float | None = None
    resolved_lon: float | None = None
    data_source: str  # curated_plus_live, curated_fallback, live_osm, unavailable
    limitations: list[str] = Field(default_factory=list)
    retrieved_at: datetime
    activities: list[DiscoveredActivityItem] = Field(default_factory=list)


def _normalize_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()


def _classify_osm_tags(tags: dict[str, Any]) -> tuple[str, bool, bool]:
    """Return (category, is_outdoor, is_backup_candidate)."""
    tourism = str(tags.get("tourism") or "").lower()
    historic = str(tags.get("historic") or "").lower()
    natural = str(tags.get("natural") or "").lower()
    leisure = str(tags.get("leisure") or "").lower()
    indoor = str(tags.get("indoor") or "").lower() == "yes"

    if tourism in {"museum", "gallery"} or indoor:
        return "culture", False, True
    if natural == "beach":
        return "beaches", True, False
    if natural in {"waterfall", "peak"} or leisure in {"park", "garden", "nature_reserve"}:
        return "nature", True, False
    if historic in {"fort", "palace", "castle", "monument", "memorial", "ruins"}:
        return "history", True, False
    if tourism == "viewpoint":
        return "nature", True, False
    if tourism == "theme_park":
        return "adventure", True, False
    return "culture", not indoor, indoor


class ActivityDiscoveryService:
    """Discovers, deduplicates, persists, and ranks destination activities."""

    @staticmethod
    def discover(
        db: Session,
        *,
        destination: str,
        lat: float | None = None,
        lon: float | None = None,
        interests: list[str] | None = None,
        budget_per_person_minor: int | None = None,
        limit: int = 25,
        overpass_provider: OverpassProvider | None = None,
    ) -> ActivityDiscoveryResponse:
        now_utc = datetime.now(timezone.utc)
        dest_clean = " ".join(destination.strip().split())
        dest_lower = dest_clean.lower()

        # 1. Ensure curated fallback catalog is seeded if destination is curated (never substitutes Kerala!)
        ensure_curated_destination_seeded(db, dest_clean)

        # 2. Determine search coordinates if not provided
        search_lat, search_lon = lat, lon
        if (search_lat is None or search_lon is None) and dest_lower in CURATED_DESTINATION_META:
            meta = CURATED_DESTINATION_META[dest_lower]
            search_lat, search_lon = float(meta["lat"]), float(meta["lon"])
        elif search_lat is None or search_lon is None:
            resolved = DestinationResolver.resolve(dest_clean, limit=1)
            if resolved.candidates:
                search_lat = resolved.candidates[0].lat
                search_lon = resolved.candidates[0].lon

        # 3. Query bounded Overpass POIs when coordinates exist
        live_added = 0
        overpass_err: str | None = None
        ext_meta_by_slug: dict[str, dict[str, Any]] = {}
        if search_lat is not None and search_lon is not None:
            ovp = overpass_provider or OverpassProvider()
            elements, _cached, overpass_err = ovp.search_pois(
                lat=search_lat, lon=search_lon, radius_meters=15000, limit=limit
            )
            existing_rows = (
                db.execute(select(Activity).where(func.lower(Activity.destination) == dest_lower))
                .scalars()
                .all()
            )
            existing_slugs = {r.slug for r in existing_rows}
            dedup_pool: list[tuple[str, float, float]] = [
                (_normalize_name(r.name), r.lat, r.lon) for r in existing_rows
            ]

            for el in elements:
                tags = el.get("tags") or {}
                name = str(tags.get("name") or "").strip()
                if len(name) < 3:
                    continue
                el_lat = el.get("lat") or (el.get("center") or {}).get("lat")
                el_lon = el.get("lon") or (el.get("center") or {}).get("lon")
                if el_lat is None or el_lon is None:
                    continue
                el_lat, el_lon = float(el_lat), float(el_lon)

                norm_name = _normalize_name(name)
                if any(
                    (n == norm_name or haversine_km(el_lat, el_lon, plat, plon) < 0.15)
                    and n == norm_name
                    for n, plat, plon in dedup_pool
                ):
                    continue

                osm_id = f"{el.get('type', 'node')}_{el.get('id')}"
                slug = f"osm_{dest_lower.replace(' ', '_')}_{osm_id}"[:95]
                if slug in existing_slugs:
                    continue

                cat, is_outdoor, is_backup = _classify_osm_tags(tags)
                fee_tag = str(tags.get("fee") or "").lower()
                is_free = fee_tag == "no"
                cost_status = "verified_free" if is_free else "unknown_cost"
                hours_raw = tags.get("opening_hours")
                hours_status = "provider_supplied" if hours_raw else "estimated"

                ext_meta_by_slug[slug] = {
                    "external_id": osm_id,
                    "cost_status": cost_status,
                    "hours_status": hours_status,
                    "source_url": f"https://www.openstreetmap.org/{el.get('type', 'node')}/{el.get('id')}",
                }

                db.add(
                    Activity(
                        slug=slug,
                        name=name[:200],
                        destination=dest_clean[:120],
                        area=str(tags.get("addr:suburb") or tags.get("addr:city") or dest_clean)[:120],
                        category=cat,
                        description=str(tags.get("description") or f"Discovered {cat} attraction in {dest_clean}.")[:400],
                        lat=el_lat,
                        lon=el_lon,
                        open_min=540,
                        close_min=1080,
                        duration_min=CATEGORY_DURATION_DEFAULTS.get(cat, 90),
                        cost_per_person_minor=0,
                        currency="INR",
                        is_outdoor=is_outdoor,
                        weather_sensitive=is_outdoor,
                        is_backup_candidate=is_backup,
                        provenance="live" if is_free else "estimated",
                    )
                )
                existing_slugs.add(slug)
                dedup_pool.append((norm_name, el_lat, el_lon))
                live_added += 1
                if live_added >= 15:
                    break

            if live_added > 0:
                db.commit()

        # 4. Load destination catalog & score deterministically
        rows = (
            db.execute(select(Activity).where(func.lower(Activity.destination) == dest_lower))
            .scalars()
            .all()
        )
        interest_set = {i.strip().lower() for i in (interests or []) if i.strip()}

        items: list[DiscoveredActivityItem] = []
        for r in rows:
            score = 50
            reasons: list[str] = []
            if r.category.lower() in interest_set:
                score += 30
                reasons.append(f"Matches {r.category} interest")
            if r.is_backup_candidate or not r.is_outdoor:
                score += 10
                reasons.append("Indoor / weather-resilient option")
            if r.cost_per_person_minor == 0:
                score += 5
            if budget_per_person_minor is not None and r.cost_per_person_minor > budget_per_person_minor:
                score -= 20
                reasons.append("Exceeds per-person budget target")

            meta = ext_meta_by_slug.get(r.slug, {})
            cost_status = meta.get(
                "cost_status",
                "verified_free" if r.cost_per_person_minor == 0 and r.provenance == "curated" else r.provenance,
            )
            items.append(
                DiscoveredActivityItem(
                    activity_id=r.id,
                    external_id=meta.get("external_id"),
                    name=r.name,
                    destination=r.destination,
                    area=r.area,
                    category=r.category,
                    description=r.description,
                    lat=r.lat,
                    lon=r.lon,
                    open_min=r.open_min,
                    close_min=r.close_min,
                    duration_min=r.duration_min,
                    cost_per_person_minor=r.cost_per_person_minor,
                    currency=r.currency,
                    cost_status=cost_status,
                    hours_status=meta.get("hours_status", "curated" if r.provenance == "curated" else "estimated"),
                    is_outdoor=r.is_outdoor,
                    weather_sensitive=r.weather_sensitive,
                    is_backup_candidate=r.is_backup_candidate,
                    source="OpenStreetMap (Overpass)" if r.slug.startswith("osm_") else "Reroute Curated Catalog",
                    source_url=meta.get("source_url"),
                    provenance=r.provenance,
                    preference_score=max(0, min(100, score)),
                    relevance_reasons=reasons or ["Destination highlight"],
                )
            )

        items.sort(key=lambda x: x.preference_score, reverse=True)

        limitations: list[str] = []
        if not items:
            data_source = "unavailable"
            limitations.append(
                f"No catalog or OpenStreetMap attractions were found for '{dest_clean}'. You can add custom activities and bookings manually."
            )
        elif live_added > 0 and any(not i.source.startswith("OpenStreetMap") for i in items):
            data_source = "curated_plus_live"
        elif any(i.source.startswith("OpenStreetMap") for i in items):
            data_source = "live_osm"
            limitations.append(
                "OpenStreetMap attractions may lack verified opening hours or ticket prices; unknown costs are marked explicitly."
            )
        else:
            data_source = "curated_fallback"
            if overpass_err:
                limitations.append(f"{overpass_err} Showing curated destination activities.")

        return ActivityDiscoveryResponse(
            destination=dest_clean,
            resolved_lat=search_lat,
            resolved_lon=search_lon,
            data_source=data_source,
            limitations=limitations,
            retrieved_at=now_utc,
            activities=items[:limit],
        )
