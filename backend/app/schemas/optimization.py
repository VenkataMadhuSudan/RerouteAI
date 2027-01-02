"""Pydantic v2 schemas for Optimization, Validation, Disruption, Comparison, Simulation, and Proposals."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any
from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import DataProvenance
from app.schemas.versioning import ScheduledActivitySchema


class SolverStatus(str, Enum):
    OPTIMAL = "OPTIMAL"
    FEASIBLE = "FEASIBLE"
    INFEASIBLE = "INFEASIBLE"
    UNKNOWN = "UNKNOWN"
    MODEL_INVALID = "MODEL_INVALID"


class OptimizationMode(str, Enum):
    INITIAL = "initial"
    REOPTIMIZE = "reoptimize"
    MINIMUM_CHANGE_RECOVERY = "minimum_change_recovery"


class ValidationViolation(BaseModel):
    rule: str
    severity: str = Field(..., pattern="^(error|warning)$")
    message: str
    affected_activity_ids: list[str] = Field(default_factory=list)
    expected: str | None = None
    actual: str | None = None
    suggested_action: str | None = None


class ValidationReport(BaseModel):
    is_valid: bool
    checks_run: list[str] = Field(default_factory=list)
    violations: list[ValidationViolation] = Field(default_factory=list)
    summary: str


class OptimizationRequest(BaseModel):
    mode: OptimizationMode = OptimizationMode.INITIAL
    pace: str = Field(default="moderate", pattern="^(relaxed|moderate|packed)$")
    timeout_seconds: float = Field(default=5.0, gt=0.1, le=30.0)
    candidate_limit: int = Field(default=20, ge=1, le=100)
    preserve_existing: bool = True
    allow_expansion: bool = False
    emergency_reserve_minor: int = Field(default=0, ge=0)
    create_proposal: bool = False


class OptimizationResult(BaseModel):
    solver_status: SolverStatus
    scheduled_activities: list[ScheduledActivitySchema] = Field(default_factory=list)
    total_travel_time_min: int = 0
    estimated_activity_cost_minor: int = 0
    projected_total_cost_minor: int = 0
    objective_value: float | None = None
    best_objective_bound: float | None = None
    solver_runtime_ms: float = 0.0
    model_build_ms: float = 0.0
    validation_report: ValidationReport
    warnings: list[str] = Field(default_factory=list)
    infeasibility_diagnostics: list[str] = Field(default_factory=list)
    suggested_relaxations: list[str] = Field(default_factory=list)
    proposal_id: str | None = None
    provenance: DataProvenance = DataProvenance.ESTIMATED


class DisruptionType(str, Enum):
    TRANSPORT_DELAY = "transport_delay"
    TRANSPORT_CANCELLATION = "transport_cancellation"
    ACTIVITY_CANCELLATION = "activity_cancellation"
    VENUE_CLOSURE = "venue_closure"
    WEATHER_DISRUPTION = "weather_disruption"
    BUDGET_REDUCTION = "budget_reduction"
    ACTIVITY_OVERRUN = "activity_overrun"
    PREFERENCE_CHANGE = "preference_change"


class DisruptionEventRequest(BaseModel):
    disruption_type: DisruptionType
    description: str = Field(..., min_length=1, max_length=500)
    target_id: str | None = None
    delay_minutes: int | None = Field(default=None, ge=0, le=2880)
    budget_reduction_minor: int | None = Field(default=None, ge=0)
    new_budget_minor: int | None = Field(default=None, ge=0)
    affected_day_index: int | None = Field(default=None, ge=0)
    extra_duration_min: int | None = Field(default=None, ge=0, le=720)
    new_interests: list[str] | None = None
    confirmed_closure: bool = True
    provenance: DataProvenance = DataProvenance.SIMULATED


class DisruptionImpactReport(BaseModel):
    disruption_type: DisruptionType
    directly_affected_entity: str | None = None
    impacted_day_indices: list[int] = Field(default_factory=list)
    updated_arrival_min_day0: int | None = None
    updated_departure_min_last_day: int | None = None
    affected_activity_ids: list[str] = Field(default_factory=list)
    unaffected_activity_ids: list[str] = Field(default_factory=list)
    protected_booking_ids: list[str] = Field(default_factory=list)
    estimated_financial_impact_minor: int = 0
    is_advisory_only: bool = False
    summary: str
    warnings: list[str] = Field(default_factory=list)
    provenance: DataProvenance = DataProvenance.SIMULATED


class ItineraryComparisonDiff(BaseModel):
    original_count: int = 0
    revised_count: int = 0
    activities_preserved: list[str] = Field(default_factory=list)
    activities_rescheduled: list[dict[str, Any]] = Field(default_factory=list)
    activities_removed: list[str] = Field(default_factory=list)
    activities_added: list[str] = Field(default_factory=list)
    activities_replaced: list[dict[str, Any]] = Field(default_factory=list)
    original_budget_minor: int
    revised_budget_minor: int
    original_expenditure_minor: int
    revised_expenditure_minor: int
    expenditure_difference_minor: int
    original_travel_duration_min: int
    revised_travel_duration_min: int
    fixed_bookings_preserved: list[str] = Field(default_factory=list)
    conflicts_before: int = 0
    conflicts_after: int = 0
    retention_percentage: float = 0.0
    explanation: list[str] = Field(default_factory=list)


class ProposalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    STALE = "stale"


class ProposalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    trip_id: str
    base_version_id: str
    trigger_type: str
    summary: str
    status: ProposalStatus
    proposed_activities: list[ScheduledActivitySchema] = Field(default_factory=list)
    comparison: ItineraryComparisonDiff | None = None
    validation_report: ValidationReport | None = None
    solver_status: SolverStatus | None = None
    infeasibility_diagnostics: list[str] = Field(default_factory=list)
    suggested_relaxations: list[str] = Field(default_factory=list)
    created_at: datetime


class RecoverRequest(BaseModel):
    event: DisruptionEventRequest
    timeout_seconds: float = Field(default=5.0, gt=0.1, le=30.0)
    allow_expansion: bool = False


class RecoverResponse(BaseModel):
    impact_report: DisruptionImpactReport
    optimization_result: OptimizationResult
    proposal: ProposalResponse | None = None
    recovery_stage_used: str | None = None
    active_state_modified: bool = False


class SimulateRequest(BaseModel):
    event: DisruptionEventRequest
    timeout_seconds: float = Field(default=5.0, gt=0.1, le=30.0)


class SimulateResponse(BaseModel):
    simulation_id: str
    base_version_id: str | None = None
    applied_event: DisruptionEventRequest
    impact_report: DisruptionImpactReport
    solver_status: SolverStatus
    validation_report: ValidationReport
    comparison: ItineraryComparisonDiff
    scheduled_activities: list[ScheduledActivitySchema] = Field(default_factory=list)
    solver_runtime_ms: float = 0.0
    infeasibility_diagnostics: list[str] = Field(default_factory=list)
    suggested_relaxations: list[str] = Field(default_factory=list)
    budget_diagnostics: dict[str, Any] | None = None
    active_state_modified: bool = False
    provenance: DataProvenance = DataProvenance.SIMULATED
