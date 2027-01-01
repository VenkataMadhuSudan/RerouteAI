"""Pydantic v2 schemas for Trips, Preferences, Activities, Bookings, and Expenses.

Assumptions:
- Trip dates (start_date, end_date) are inclusive calendar dates.
- All timestamps are stored and returned in UTC.
- All monetary values are represented in integer minor units (e.g., INR paise: 1 INR = 100 paise)
  to guarantee exact arithmetic without binary floating-point rounding.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.common import (
    BookingStatus,
    BookingType,
    DataProvenance,
    ExpenseCategory,
    ExpenseStatus,
)


class TripPreferencesSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    transport_preference: str = Field(default="any", min_length=1, max_length=50)
    accommodation_tier: str = Field(default="budget", min_length=1, max_length=50)
    interests: list[str] = Field(default_factory=list)
    pace: str = Field(default="moderate", pattern="^(relaxed|moderate|packed)$")
    dietary_notes: str | None = Field(default=None, max_length=255)
    accessibility_notes: str | None = Field(default=None, max_length=255)


class TripCreateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    origin: str = Field(..., min_length=1, max_length=120)
    destination: str = Field(..., min_length=1, max_length=120)
    start_date: date
    end_date: date
    num_travellers: int = Field(..., ge=1, le=50)
    total_budget_minor: int = Field(..., ge=0)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    preferences: TripPreferencesSchema = Field(default_factory=TripPreferencesSchema)

    @field_validator("origin", "destination")
    @classmethod
    def strip_non_empty(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Field must not be empty or whitespace.")
        return cleaned

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, v: str) -> str:
        return v.strip().upper()

    @model_validator(mode="after")
    def validate_dates(self) -> TripCreateRequest:
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date.")
        return self


class TripUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    num_travellers: int | None = Field(default=None, ge=1, le=50)
    total_budget_minor: int | None = Field(default=None, ge=0)
    preferences: TripPreferencesSchema | None = None


class TripSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    origin: str
    destination: str
    start_date: date
    end_date: date
    duration_days: int
    num_travellers: int
    total_budget_minor: int
    currency: str
    active_version_id: str | None
    is_demo: bool
    provenance: DataProvenance
    created_at: datetime


class TripResponse(TripSummaryResponse):
    preferences: TripPreferencesSchema | None = None
    data_availability_notice: str | None = None
    updated_at: datetime


class ActivitySchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    slug: str
    name: str = Field(..., min_length=1, max_length=200)
    destination: str
    area: str
    category: str
    description: str
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)
    open_min: int = Field(..., ge=0, lt=1440)
    close_min: int = Field(..., gt=0, le=1440)
    duration_min: int = Field(..., gt=0, le=1440)
    cost_per_person_minor: int = Field(..., ge=0)
    currency: str
    is_outdoor: bool
    weather_sensitive: bool
    is_backup_candidate: bool
    provenance: DataProvenance

    @model_validator(mode="after")
    def validate_hours(self) -> ActivitySchema:
        if self.close_min <= self.open_min:
            raise ValueError("close_min must be strictly greater than open_min.")
        return self


class BookingSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    trip_id: str
    booking_type: BookingType
    title: str
    provider_ref: str | None = None
    origin: str | None = None
    destination: str | None = None
    start_at: datetime
    end_at: datetime
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lon: float | None = Field(default=None, ge=-180.0, le=180.0)
    cost_minor: int = Field(..., ge=0)
    currency: str
    is_locked: bool
    is_refundable: bool
    status: BookingStatus
    delay_minutes: int = Field(..., ge=0)
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    provenance: DataProvenance

    @model_validator(mode="after")
    def validate_interval(self) -> BookingSchema:
        if self.end_at < self.start_at:
            raise ValueError("Booking end_at must be >= start_at.")
        return self


class ExpenseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    trip_id: str
    booking_id: str | None = None
    category: ExpenseCategory
    description: str
    day_index: int | None = Field(default=None, ge=0)
    amount_minor: int = Field(..., ge=0)
    refunded_minor: int = Field(..., ge=0)
    currency: str
    status: ExpenseStatus
    is_non_refundable: bool
    is_per_person: bool
    provenance: DataProvenance
    created_at: datetime
