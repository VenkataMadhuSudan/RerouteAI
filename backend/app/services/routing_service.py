"""Road-routing, batch matrix integration, and Leaflet route geometry service."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from sqlalchemy.orm import Session

from app.core.travel_matrix import GeoLocation, TravelMatrixConfig, TravelTimeMatrix, haversine_km
from app.providers.osrm import OSRMProvider
from app.providers.routing_base import (
    DayRoutePlan,
    RouteGeometryProvider,
    RouteGeometryResult,
    RouteSegmentType,
)
from app.schemas.common import DataProvenance
from app.schemas.versioning import ScheduledActivitySchema
from app.services.digital_twin import DigitalTwinService


class RoutingService:
    """Provides road-network durations, GeoJSON geometries, and Haversine fallback."""

    @staticmethod
    def build_travel_matrix(
        locations: list[GeoLocation],
        *,
        mode: str = "road_regional",
        explicit_durations: dict[tuple[str, str], int | None] | None = None,
        provider: RouteGeometryProvider | None = None,
        use_live_matrix: bool = True,
    ) -> TravelTimeMatrix:
        """Build a TravelTimeMatrix preferring explicit overrides -> OSRM batch table -> Haversine fallback."""
        merged_explicit = dict(explicit_durations or {})
        provider_meta: dict[tuple[str, str], tuple[float | None, DataProvenance, str]] = {}

        if use_live_matrix:
            mappable = [
                (loc.location_id, loc.lat, loc.lon)
                for loc in locations
                if loc.lat is not None and loc.lon is not None and (loc.lat != 0.0 or loc.lon != 0.0)
            ]
            if 2 <= len(mappable) <= 100:
                prov = provider or OSRMProvider()
                batch = prov.get_table_matrix(mappable, mode=mode)
                if batch is not None:
                    for (o_id, d_id), dur_min in batch.durations_min.items():
                        if o_id == d_id or (o_id, d_id) in merged_explicit:
                            continue
                        # Preserve explicit unreachable (None) from OSRM without replacing with Haversine!
                        merged_explicit[(o_id, d_id)] = dur_min
                        dist_km = batch.distances_km.get((o_id, d_id))
                        provider_meta[(o_id, d_id)] = (
                            dist_km,
                            batch.provenance,
                            "high" if dur_min is not None else "unavailable",
                        )

        matrix = TravelTimeMatrix(
            locations,
            config=TravelMatrixConfig(mode=mode),
            explicit_durations=merged_explicit,
        )
        # Annotate segments sourced from OSRM with road distance & live/cached provenance
        for key, (dist_km, prov_tag, conf) in provider_meta.items():
            seg = matrix.get_segment(key[0], key[1])
            matrix.override_segment_metadata(
                key[0],
                key[1],
                distance_km=dist_km if dist_km is not None else seg.distance_km,
                provenance=prov_tag,
                confidence=conf,
            )
        return matrix

    @staticmethod
    def get_day_route(
        db: Session,
        trip_id: str,
        day_index: int,
        *,
        provider: RouteGeometryProvider | None = None,
    ) -> DayRoutePlan:
        snap = DigitalTwinService.get_snapshot(db, trip_id)
        acts = sorted(
            [a for a in snap.scheduled_activities if a.day_index == day_index],
            key=lambda a: a.start_min,
        )
        return RoutingService.compute_day_route_from_activities(
            day_index=day_index,
            activities=acts,
            provider=provider,
        )

    @staticmethod
    def get_trip_routes(
        db: Session,
        trip_id: str,
        *,
        provider: RouteGeometryProvider | None = None,
    ) -> list[DayRoutePlan]:
        snap = DigitalTwinService.get_snapshot(db, trip_id)
        plans: list[DayRoutePlan] = []
        prov = provider or OSRMProvider()
        for d in range(snap.trip.duration_days):
            acts = sorted(
                [a for a in snap.scheduled_activities if a.day_index == d],
                key=lambda a: a.start_min,
            )
            plans.append(
                RoutingService.compute_day_route_from_activities(
                    day_index=d,
                    activities=acts,
                    provider=prov,
                )
            )
        return plans

    @staticmethod
    def compute_day_route_from_activities(
        *,
        day_index: int,
        activities: list[ScheduledActivitySchema],
        provider: RouteGeometryProvider | None = None,
    ) -> DayRoutePlan:
        if len(activities) < 2:
            return DayRoutePlan(day_index=day_index)

        prov = provider or OSRMProvider()
        segments: list[RouteGeometryResult] = []
        total_dist = 0.0
        total_min = 0
        has_road = False
        has_est = False
        now_utc = datetime.now(timezone.utc)

        for idx in range(len(activities) - 1):
            a = activities[idx]
            b = activities[idx + 1]
            o_id = a.activity_id or a.id or f"a_{idx}"
            d_id = b.activity_id or b.id or f"b_{idx + 1}"

            if (a.lat == 0.0 and a.lon == 0.0) or (b.lat == 0.0 and b.lon == 0.0):
                segments.append(
                    RouteGeometryResult(
                        origin_id=o_id,
                        dest_id=d_id,
                        origin_name=a.name,
                        dest_name=b.name,
                        route_type=RouteSegmentType.UNAVAILABLE,
                        provenance=DataProvenance.ESTIMATED,
                        confidence="unavailable",
                        retrieved_at=now_utc,
                        fallback_used=True,
                        limitations=["Missing geographical coordinates for one or both stops."],
                    )
                )
                continue

            geom = prov.get_route_geometry(
                origin_id=o_id,
                origin_name=a.name,
                origin_lat=a.lat,
                origin_lon=a.lon,
                dest_id=d_id,
                dest_name=b.name,
                dest_lat=b.lat,
                dest_lon=b.lon,
                mode="driving",
            )
            if geom is not None:
                has_road = True
                total_dist += geom.distance_km or 0.0
                total_min += geom.duration_min or 0
                segments.append(geom)
            else:
                has_est = True
                straight = haversine_km(a.lat, a.lon, b.lat, b.lon)
                road_km = round(straight * 1.35, 2)
                est_min = 0 if straight < 0.05 else int(math.ceil((road_km / 35.0) * 60.0)) + 10
                total_dist += road_km
                total_min += est_min
                segments.append(
                    RouteGeometryResult(
                        origin_id=o_id,
                        dest_id=d_id,
                        origin_name=a.name,
                        dest_name=b.name,
                        route_type=RouteSegmentType.ESTIMATED_CONNECTION,
                        distance_km=road_km,
                        duration_min=est_min,
                        geometry_coords=[(a.lat, a.lon), (b.lat, b.lon)],
                        mode="estimated_haversine",
                        provider="haversine_fallback",
                        provenance=DataProvenance.ESTIMATED,
                        confidence="low",
                        retrieved_at=now_utc,
                        fallback_used=True,
                        attribution="Estimated straight-line fallback (Haversine × 1.35)",
                        limitations=["Live road routing unavailable; straight-line estimate used."],
                    )
                )

        return DayRoutePlan(
            day_index=day_index,
            total_road_distance_km=round(total_dist, 2),
            total_travel_time_min=total_min,
            segments=segments,
            has_verified_road_geometry=has_road,
            has_estimated_fallback=has_est,
            limitations=(
                ["Some segments use estimated straight-line fallback."]
                if has_est
                else ["OSRM durations reflect road network speeds, not live traffic."]
            ),
        )
