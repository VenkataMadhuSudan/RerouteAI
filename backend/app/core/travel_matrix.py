"""Travel-time and distance matrix service with Haversine fallback.

Haversine-derived travel times are explicitly tagged as 'estimated' and
must never be represented as verified live road durations.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Protocol

from app.schemas.common import DataProvenance

EARTH_RADIUS_KM = 6371.0088


@dataclass(frozen=True)
class GeoLocation:
    """Validated geographical point for travel-time matrix computation."""

    location_id: str
    name: str
    lat: float | None
    lon: float | None


@dataclass(frozen=True)
class TravelSegment:
    """Pairwise travel estimate or explicit duration between two locations."""

    origin_id: str
    dest_id: str
    duration_min: int | None
    distance_km: float | None
    available: bool
    provenance: DataProvenance
    confidence: str  # high, medium, low, unavailable


class RoutingProvider(Protocol):
    """Protocol for future live routing providers (e.g., OSRM)."""

    def get_duration_min(self, origin: GeoLocation, dest: GeoLocation, mode: str) -> TravelSegment | None: ...


@dataclass
class TravelMatrixConfig:
    """Configurable assumptions for Haversine-to-road estimation."""

    mode: str = "road_regional"
    # Average speeds in km/h by mode
    speed_kmh_by_mode: dict[str, float] = field(
        default_factory=lambda: {
            "road_regional": 35.0,
            "road_urban": 24.0,
            "road_highway": 50.0,
            "walking": 4.5,
        }
    )
    # Road detour multiplier over straight-line Haversine distance
    detour_factor_by_mode: dict[str, float] = field(
        default_factory=lambda: {
            "road_regional": 1.35,
            "road_urban": 1.30,
            "road_highway": 1.25,
            "walking": 1.20,
        }
    )
    # Fixed boarding/parking/traffic buffer in minutes for non-zero trips
    transition_buffer_min: int = 10


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometers."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lam = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return EARTH_RADIUS_KM * c


class TravelTimeMatrix:
    """Reusable, asymmetric pairwise travel-time matrix for optimizer and validator."""

    def __init__(
        self,
        locations: list[GeoLocation],
        *,
        config: TravelMatrixConfig | None = None,
        explicit_durations: dict[tuple[str, str], int | None] | None = None,
        provider: RoutingProvider | None = None,
    ) -> None:
        self.config = config or TravelMatrixConfig()
        self.provider = provider
        self._locations_by_id: dict[str, GeoLocation] = {}
        self._ordered_ids: list[str] = []

        for loc in locations:
            if loc.location_id in self._locations_by_id:
                raise ValueError(f"Duplicate location_id '{loc.location_id}' in TravelTimeMatrix.")
            if loc.lat is not None and not (-90.0 <= loc.lat <= 90.0):
                raise ValueError(f"Invalid latitude {loc.lat} for '{loc.location_id}'.")
            if loc.lon is not None and not (-180.0 <= loc.lon <= 180.0):
                raise ValueError(f"Invalid longitude {loc.lon} for '{loc.location_id}'.")
            self._locations_by_id[loc.location_id] = loc
            self._ordered_ids.append(loc.location_id)

        self._explicit: dict[tuple[str, str], int | None] = {}
        if explicit_durations:
            for (o_id, d_id), dur in explicit_durations.items():
                if dur is not None and dur < 0:
                    raise ValueError(f"Negative travel duration ({dur}) for ({o_id} -> {d_id}).")
                self._explicit[(o_id, d_id)] = dur

        self._segments: dict[tuple[str, str], TravelSegment] = {}
        self._build_matrix()

    @property
    def location_ids(self) -> list[str]:
        return list(self._ordered_ids)

    def _build_matrix(self) -> None:
        speed = self.config.speed_kmh_by_mode.get(self.config.mode, 35.0)
        detour = self.config.detour_factor_by_mode.get(self.config.mode, 1.35)

        for o_id in self._ordered_ids:
            for d_id in self._ordered_ids:
                if o_id == d_id:
                    self._segments[(o_id, d_id)] = TravelSegment(
                        origin_id=o_id,
                        dest_id=d_id,
                        duration_min=0,
                        distance_km=0.0,
                        available=True,
                        provenance=DataProvenance.ESTIMATED,
                        confidence="high",
                    )
                    continue

                if (o_id, d_id) in self._explicit:
                    exp_dur = self._explicit[(o_id, d_id)]
                    if exp_dur is None:
                        self._segments[(o_id, d_id)] = TravelSegment(
                            origin_id=o_id,
                            dest_id=d_id,
                            duration_min=None,
                            distance_km=None,
                            available=False,
                            provenance=DataProvenance.CURATED,
                            confidence="unavailable",
                        )
                    else:
                        self._segments[(o_id, d_id)] = TravelSegment(
                            origin_id=o_id,
                            dest_id=d_id,
                            duration_min=exp_dur,
                            distance_km=None,
                            available=True,
                            provenance=DataProvenance.CURATED,
                            confidence="high",
                        )
                    continue

                o_loc = self._locations_by_id[o_id]
                d_loc = self._locations_by_id[d_id]

                if self.provider is not None:
                    live_seg = self.provider.get_duration_min(o_loc, d_loc, self.config.mode)
                    if live_seg is not None:
                        self._segments[(o_id, d_id)] = live_seg
                        continue

                if o_loc.lat is None or o_loc.lon is None or d_loc.lat is None or d_loc.lon is None:
                    # Missing coordinates must NOT silently become 0-minute travel
                    self._segments[(o_id, d_id)] = TravelSegment(
                        origin_id=o_id,
                        dest_id=d_id,
                        duration_min=None,
                        distance_km=None,
                        available=False,
                        provenance=DataProvenance.ESTIMATED,
                        confidence="unavailable",
                    )
                    continue

                straight_km = haversine_km(o_loc.lat, o_loc.lon, d_loc.lat, d_loc.lon)
                if straight_km < 0.05:
                    # Identical or <50m coordinates -> 0 min travel
                    self._segments[(o_id, d_id)] = TravelSegment(
                        origin_id=o_id,
                        dest_id=d_id,
                        duration_min=0,
                        distance_km=0.0,
                        available=True,
                        provenance=DataProvenance.ESTIMATED,
                        confidence="medium",
                    )
                    continue

                road_km = straight_km * detour
                # Conservative ceiling rounding + transition buffer
                est_min = int(math.ceil((road_km / speed) * 60.0)) + self.config.transition_buffer_min
                self._segments[(o_id, d_id)] = TravelSegment(
                    origin_id=o_id,
                    dest_id=d_id,
                    duration_min=est_min,
                    distance_km=round(road_km, 2),
                    available=True,
                    provenance=DataProvenance.ESTIMATED,
                    confidence="low",
                )

    def get_segment(self, origin_id: str, dest_id: str) -> TravelSegment:
        if (origin_id, dest_id) not in self._segments:
            raise KeyError(f"Unknown location pair ({origin_id} -> {dest_id}) in TravelTimeMatrix.")
        return self._segments[(origin_id, dest_id)]

    def get_duration_min(self, origin_id: str, dest_id: str) -> int | None:
        return self.get_segment(origin_id, dest_id).duration_min

    def is_reachable(self, origin_id: str, dest_id: str) -> bool:
        return self.get_segment(origin_id, dest_id).available

    def override_segment_metadata(
        self,
        origin_id: str,
        dest_id: str,
        *,
        distance_km: float | None,
        provenance: DataProvenance,
        confidence: str,
    ) -> None:
        seg = self.get_segment(origin_id, dest_id)
        self._segments[(origin_id, dest_id)] = TravelSegment(
            origin_id=seg.origin_id,
            dest_id=seg.dest_id,
            duration_min=seg.duration_min,
            distance_km=distance_km,
            available=seg.available,
            provenance=provenance,
            confidence=confidence,
        )
