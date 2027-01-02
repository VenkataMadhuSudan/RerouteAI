"""Provider-agnostic RoutingProvider and RouteGeometryProvider models."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Protocol
from pydantic import BaseModel, Field

from app.schemas.common import DataProvenance


class RouteSegmentType(str, Enum):
    ROAD_ROUTE = "road_route"
    ESTIMATED_CONNECTION = "estimated_connection"
    FIXED_TRANSPORT = "fixed_transport"
    UNAVAILABLE = "unavailable"


class RouteGeometryResult(BaseModel):
    origin_id: str
    dest_id: str
    origin_name: str
    dest_name: str
    route_type: RouteSegmentType
    distance_km: float | None = None
    duration_min: int | None = None
    # Ordered [lat, lon] pairs for Leaflet rendering
    geometry_coords: list[tuple[float, float]] = Field(default_factory=list)
    mode: str = "driving"
    provider: str = "osrm"
    provenance: DataProvenance = DataProvenance.LIVE
    confidence: str = "high"
    retrieved_at: datetime
    expires_at: datetime | None = None
    cached: bool = False
    fallback_used: bool = False
    attribution: str = "Routing by OSRM / OpenStreetMap"
    limitations: list[str] = Field(default_factory=list)


class MatrixBatchResult(BaseModel):
    durations_min: dict[tuple[str, str], int | None] = Field(default_factory=dict)
    distances_km: dict[tuple[str, str], float | None] = Field(default_factory=dict)
    provider: str = "osrm"
    provenance: DataProvenance = DataProvenance.LIVE
    retrieved_at: datetime
    cached: bool = False
    fallback_used: bool = False
    attribution: str = "Routing by OSRM / OpenStreetMap"
    limitations: list[str] = Field(default_factory=list)


class DayRoutePlan(BaseModel):
    day_index: int
    total_road_distance_km: float = 0.0
    total_travel_time_min: int = 0
    segments: list[RouteGeometryResult] = Field(default_factory=list)
    has_verified_road_geometry: bool = False
    has_estimated_fallback: bool = False
    attribution: str = "Routing by OSRM / OpenStreetMap"
    limitations: list[str] = Field(default_factory=list)


class RouteGeometryProvider(Protocol):
    """Typed protocol for road route geometry & batch matrix providers."""

    @property
    def provider_name(self) -> str: ...

    def get_table_matrix(
        self,
        locations: list[tuple[str, float, float]],
        *,
        mode: str = "driving",
    ) -> MatrixBatchResult | None: ...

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
    ) -> RouteGeometryResult | None: ...
