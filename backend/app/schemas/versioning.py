"""Pydantic v2 schemas for immutable Itinerary Versions and Scheduled Activities."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.common import DataProvenance


class ScheduledActivitySchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str | None = None
    activity_id: str | None = None
    name: str = Field(..., min_length=1, max_length=200)
    category: str = Field(..., min_length=1, max_length=64)
    day_index: int = Field(..., ge=0)
    start_min: int = Field(..., ge=0, lt=1440)
    end_min: int = Field(..., gt=0, le=1440)
    duration_min: int = Field(..., gt=0, le=1440)
    travel_time_from_prev_min: int = Field(default=0, ge=0)
    cost_total_minor: int = Field(default=0, ge=0)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)
    is_locked: bool = False
    is_outdoor: bool = True
    status: str = "scheduled"
    provenance: DataProvenance = DataProvenance.CURATED

    @model_validator(mode="after")
    def validate_times(self) -> ScheduledActivitySchema:
        if self.end_min <= self.start_min:
            raise ValueError("end_min must be strictly greater than start_min.")
        return self


class ItineraryVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    trip_id: str
    parent_version_id: str | None = None
    version_number: int
    creation_reason: str
    scheduled_activities: list[ScheduledActivitySchema] = Field(default_factory=list)
    constraint_snapshot: dict[str, Any] = Field(default_factory=dict)
    validation_status: str
    provenance: DataProvenance
    is_active: bool
    created_at: datetime


class CreateVersionRequest(BaseModel):
    base_version_id: str | None = None
    creation_reason: str = Field(..., min_length=1, max_length=255)
    scheduled_activities: list[ScheduledActivitySchema] = Field(default_factory=list)
    constraint_snapshot: dict[str, Any] = Field(default_factory=dict)
    validation_status: str = Field(default="unvalidated", max_length=32)
    provenance: DataProvenance = DataProvenance.CURATED
