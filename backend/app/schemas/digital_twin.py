"""Pydantic v2 schemas for the complete Trip Digital Twin snapshot."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from pydantic import BaseModel, ConfigDict, Field

from app.schemas.budget import BudgetSummaryResponse
from app.schemas.common import DataProvenance
from app.schemas.health import TripHealthResponse
from app.schemas.trip import BookingSchema, ExpenseSchema, TripPreferencesSchema, TripResponse
from app.schemas.versioning import ItineraryVersionResponse, ScheduledActivitySchema


class DisruptionSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    trip_id: str
    disruption_type: str
    severity: str
    description: str
    payload: dict[str, Any] = Field(default_factory=dict)
    status: str
    provenance: DataProvenance
    detected_at: datetime


class RiskAssessmentSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    trip_id: str
    risk_type: str
    severity: str
    description: str
    mitigation: str | None = None
    provenance: DataProvenance
    created_at: datetime


class DecisionLogSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    trip_id: str
    proposal_id: str | None = None
    trigger: str
    input_data: dict[str, Any] = Field(default_factory=dict)
    tools_executed: list[str] = Field(default_factory=list)
    affected_activities: list[str] = Field(default_factory=list)
    proposed_changes: dict[str, Any] = Field(default_factory=dict)
    constraint_validation: dict[str, Any] = Field(default_factory=dict)
    cost_delta_minor: int = 0
    source_provenance: list[str] = Field(default_factory=list)
    approval_status: str
    created_at: datetime


class TripDigitalTwinSnapshot(BaseModel):
    """Complete, self-contained Digital Twin snapshot supporting isolated deep-copy."""

    trip: TripResponse
    preferences: TripPreferencesSchema | None = None
    transportation_bookings: list[BookingSchema] = Field(default_factory=list)
    accommodation_bookings: list[BookingSchema] = Field(default_factory=list)
    activity_bookings: list[BookingSchema] = Field(default_factory=list)
    active_version: ItineraryVersionResponse | None = None
    scheduled_activities: list[ScheduledActivitySchema] = Field(default_factory=list)
    planned_expenses: list[ExpenseSchema] = Field(default_factory=list)
    actual_expenses: list[ExpenseSchema] = Field(default_factory=list)
    all_expenses: list[ExpenseSchema] = Field(default_factory=list)
    budget_summary: BudgetSummaryResponse
    health_assessment: TripHealthResponse
    disruptions: list[DisruptionSchema] = Field(default_factory=list)
    risks: list[RiskAssessmentSchema] = Field(default_factory=list)
    decision_history: list[DecisionLogSchema] = Field(default_factory=list)
    provenance_summary: list[str] = Field(default_factory=list)
    data_availability_notice: str | None = None
    reconstructed_at: datetime
