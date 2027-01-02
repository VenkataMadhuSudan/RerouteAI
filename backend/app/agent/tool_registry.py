"""Strict allowlist registry of 12 typed Pydantic AI tools.

Trusted `trip_id` is injected by the application context and is never
accepted as a model-controlled argument.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.optimizer import CPSATItineraryOptimizer, OptimizerConfig
from app.core.validator import ConstraintValidator
from app.db.models import Activity, DecisionLog, Proposal
from app.providers.llm_base import LLMToolDeclaration
from app.schemas.common import DataProvenance
from app.schemas.optimization import (
    DisruptionEventRequest,
    DisruptionType,
    OptimizationMode,
    RecoverRequest,
    SimulateRequest,
)
from app.services.digital_twin import DigitalTwinService
from app.services.disruption_analyzer import DisruptionAnalyzer
from app.services.itinerary_comparison import ItineraryComparisonEngine
from app.services.problem_builder import ProblemBuilder
from app.services.proposal_service import ProposalService
from app.services.recovery_engine import MinimumChangeRecoveryEngine
from app.services.simulation_engine import WhatIfSimulationEngine


class ToolSideEffectClass(str, Enum):
    READ_ONLY = "read_only"
    COMPUTE_ONLY = "compute_only"
    CREATES_SIMULATION = "creates_simulation"
    CREATES_PENDING_PROPOSAL = "creates_pending_proposal"


# --- Tool Argument Schemas (never include trip_id) ---


class EmptyArgs(BaseModel):
    pass


class GetDayScheduleArgs(BaseModel):
    day_index: int = Field(..., ge=0, le=60, description="0-based day index (e.g., Day 1 = 0, Day 2 = 1).")


class DiscoverActivitiesArgs(BaseModel):
    category: str | None = Field(default=None, max_length=64)
    indoor_only: bool = False
    max_cost_per_person_minor: int | None = Field(default=None, ge=0)
    limit: int = Field(default=10, ge=1, le=25)


class OptimizeItineraryArgs(BaseModel):
    mode: OptimizationMode = OptimizationMode.INITIAL
    pace: str = Field(default="moderate", pattern="^(relaxed|moderate|packed)$")


class DisruptionArgs(BaseModel):
    disruption_type: DisruptionType
    description: str = Field(..., min_length=1, max_length=500)
    target_id: str | None = None
    delay_minutes: int | None = Field(default=None, ge=0, le=2880)
    new_budget_minor: int | None = Field(default=None, ge=0)
    budget_reduction_minor: int | None = Field(default=None, ge=0)
    affected_day_index: int | None = Field(default=None, ge=0)
    extra_duration_min: int | None = Field(default=None, ge=0, le=720)
    new_interests: list[str] | None = None
    confirmed_closure: bool = True


class CompareItinerariesArgs(BaseModel):
    proposal_id: str = Field(..., min_length=1, max_length=64)


class GetDecisionHistoryArgs(BaseModel):
    limit: int = Field(default=10, ge=1, le=30)


class GetDayOptionalArgs(BaseModel):
    day_index: int | None = Field(default=None, ge=0, description="Optional 0-indexed trip day")


class ResolveDestinationArgs(BaseModel):
    query: str = Field(..., min_length=2, max_length=120, description="Destination name, city, or region to resolve.")
    limit: int = Field(default=5, ge=1, le=10)


class GetActivityAlternativesArgs(BaseModel):
    activity_id: str | None = Field(default=None, max_length=64, description="Optional specific scheduled activity ID to find backups for.")


@dataclass(frozen=True)
class RegisteredTool:
    name: str
    description: str
    args_model: type[BaseModel]
    side_effect: ToolSideEffectClass
    handler: Callable[[Session, str, BaseModel], dict[str, Any]]


# --- Tool Implementations ---


def _tool_get_trip_state(db: Session, trip_id: str, _args: BaseModel) -> dict[str, Any]:
    snap = DigitalTwinService.get_snapshot(db, trip_id)
    return {
        "trip": {
            "id": snap.trip.id,
            "title": snap.trip.title,
            "origin": snap.trip.origin,
            "destination": snap.trip.destination,
            "start_date": snap.trip.start_date.isoformat(),
            "end_date": snap.trip.end_date.isoformat(),
            "duration_days": snap.trip.duration_days,
            "num_travellers": snap.trip.num_travellers,
            "currency": snap.trip.currency,
            "total_budget_minor": snap.trip.total_budget_minor,
            "active_version_id": snap.trip.active_version_id,
            "is_demo": snap.trip.is_demo,
        },
        "bookings_count": len(snap.transportation_bookings) + len(snap.accommodation_bookings),
        "scheduled_activities_count": len(snap.scheduled_activities),
        "provenance": snap.provenance_summary,
        "data_availability_notice": snap.data_availability_notice,
    }


def _tool_get_budget(db: Session, trip_id: str, _args: BaseModel) -> dict[str, Any]:
    snap = DigitalTwinService.get_snapshot(db, trip_id)
    b = snap.budget_summary
    cur = b.currency
    return {
        **b.model_dump(mode="json"),
        "display_note": f"All *_minor fields are in minor units (1 {cur} = 100 minor units). Use *_display fields when quoting amounts to the user.",
        "total_budget_display": f"{b.total_budget_minor / 100:,.2f} {cur}",
        "projected_total_expenditure_display": f"{b.projected_total_expenditure_minor / 100:,.2f} {cur}",
        "remaining_budget_display": f"{b.remaining_budget_minor / 100:,.2f} {cur}",
        "protected_emergency_reserve_display": f"{b.protected_emergency_reserve_minor / 100:,.2f} {cur}",
        "discretionary_remaining_display": f"{b.discretionary_remaining_minor / 100:,.2f} {cur}",
        "provenance": [DataProvenance.ESTIMATED.value, DataProvenance.CURATED.value],
    }


def _tool_get_trip_health(db: Session, trip_id: str, _args: BaseModel) -> dict[str, Any]:
    snap = DigitalTwinService.get_snapshot(db, trip_id)
    return {
        **snap.health_assessment.model_dump(mode="json"),
        "provenance": [DataProvenance.ESTIMATED.value],
    }


def _tool_get_day_schedule(db: Session, trip_id: str, args: BaseModel) -> dict[str, Any]:
    assert isinstance(args, GetDayScheduleArgs)
    snap = DigitalTwinService.get_snapshot(db, trip_id)
    if args.day_index >= snap.trip.duration_days:
        return {
            "day_index": args.day_index,
            "within_trip_dates": False,
            "trip_duration_days": snap.trip.duration_days,
            "activities": [],
            "message": f"Day index {args.day_index} is outside trip duration ({snap.trip.duration_days} days).",
            "provenance": [DataProvenance.CURATED.value],
        }
    day_acts = [a for a in snap.scheduled_activities if a.day_index == args.day_index]
    day_acts.sort(key=lambda a: a.start_min)
    return {
        "day_index": args.day_index,
        "within_trip_dates": True,
        "activities": [
            {
                "order": idx + 1,
                "activity_id": a.activity_id or a.id,
                "name": a.name,
                "category": a.category,
                "start_min": a.start_min,
                "end_min": a.end_min,
                "duration_min": a.duration_min,
                "cost_total_minor": a.cost_total_minor,
                "cost_display": f"{a.cost_total_minor / 100:,.2f} {a.currency}",
                "is_outdoor": a.is_outdoor,
                "is_locked": a.is_locked,
                "provenance": a.provenance.value,
            }
            for idx, a in enumerate(day_acts)
        ],
        "provenance": sorted({a.provenance.value for a in day_acts}) or [DataProvenance.CURATED.value],
    }


def _tool_discover_activities(db: Session, trip_id: str, args: BaseModel) -> dict[str, Any]:
    assert isinstance(args, DiscoverActivitiesArgs)
    from app.services.activity_discovery import ActivityDiscoveryService

    snap = DigitalTwinService.get_snapshot(db, trip_id)
    interests = (snap.preferences.interests if snap.preferences else []) or []
    discovery = ActivityDiscoveryService.discover(
        db,
        destination=snap.trip.destination,
        interests=interests,
        budget_per_person_minor=args.max_cost_per_person_minor,
        limit=args.limit,
    )
    items = discovery.activities
    if args.category:
        cat_l = args.category.strip().lower()
        items = [a for a in items if a.category.lower() == cat_l]
    if args.indoor_only:
        items = [a for a in items if not a.is_outdoor]
    return {
        "destination": snap.trip.destination,
        "count": len(items),
        "data_source": discovery.data_source,
        "limitations": discovery.limitations,
        "activities": [
            {
                "activity_id": a.activity_id,
                "name": a.name,
                "category": a.category,
                "area": a.area,
                "duration_min": a.duration_min,
                "cost_per_person_minor": a.cost_per_person_minor,
                "cost_group_minor": a.cost_per_person_minor * snap.trip.num_travellers,
                "cost_status": a.cost_status,
                "is_outdoor": a.is_outdoor,
                "is_backup_candidate": a.is_backup_candidate,
                "provenance": a.provenance,
            }
            for a in items
        ],
        "provenance": sorted({a.provenance for a in items}) or [DataProvenance.CURATED.value],
    }


def _tool_resolve_destination(_db: Session, _trip_id: str, args: BaseModel) -> dict[str, Any]:
    assert isinstance(args, ResolveDestinationArgs)
    from app.services.destination_resolver import DestinationResolver

    res = DestinationResolver.resolve(args.query, limit=args.limit)
    return res.model_dump(mode="json")


def _tool_get_activity_alternatives(db: Session, trip_id: str, args: BaseModel) -> dict[str, Any]:
    assert isinstance(args, GetActivityAlternativesArgs)
    from app.services.backup_service import BackupRecommendationService

    groups = BackupRecommendationService.get_backups_for_trip(db, trip_id, activity_id=args.activity_id)
    return {
        "groups": [g.model_dump(mode="json") for g in groups],
        "note": "Backup alternatives are suggestions only and require validation before applying.",
    }


def _tool_get_booking_summary(db: Session, trip_id: str, _args: BaseModel) -> dict[str, Any]:
    snap = DigitalTwinService.get_snapshot(db, trip_id)
    return {
        "trip_id": trip_id,
        "currency": snap.trip.currency,
        "transportation_bookings": [b.model_dump(mode="json") for b in snap.transportation_bookings],
        "accommodation_bookings": [b.model_dump(mode="json") for b in snap.accommodation_bookings],
        "custom_activity_bookings": [b.model_dump(mode="json") for b in snap.activity_bookings],
        "provenance": snap.provenance_summary,
    }


def _tool_optimize_itinerary(db: Session, trip_id: str, args: BaseModel) -> dict[str, Any]:
    assert isinstance(args, OptimizeItineraryArgs)
    snap = DigitalTwinService.get_snapshot(db, trip_id)
    problem = ProblemBuilder.build(db, snap)
    res = CPSATItineraryOptimizer(OptimizerConfig(mode=args.mode, pace=args.pace)).solve(problem)
    return {
        "solver_status": res.solver_status.value,
        "scheduled_count": len(res.scheduled_activities),
        "projected_total_cost_minor": res.projected_total_cost_minor,
        "validation_is_valid": res.validation_report.is_valid,
        "infeasibility_diagnostics": res.infeasibility_diagnostics,
        "suggested_relaxations": res.suggested_relaxations,
        "provenance": [res.provenance.value],
    }


def _tool_validate_itinerary(db: Session, trip_id: str, _args: BaseModel) -> dict[str, Any]:
    snap = DigitalTwinService.get_snapshot(db, trip_id)
    problem = ProblemBuilder.build(db, snap)
    report = ConstraintValidator.validate(
        snap.scheduled_activities,
        CPSATItineraryOptimizer._build_validation_context(problem),
    )
    return {**report.model_dump(mode="json"), "provenance": [DataProvenance.CURATED.value]}


def _to_event(args: DisruptionArgs) -> DisruptionEventRequest:
    return DisruptionEventRequest(
        disruption_type=args.disruption_type,
        description=args.description,
        target_id=args.target_id,
        delay_minutes=args.delay_minutes,
        new_budget_minor=args.new_budget_minor,
        budget_reduction_minor=args.budget_reduction_minor,
        affected_day_index=args.affected_day_index,
        extra_duration_min=args.extra_duration_min,
        new_interests=args.new_interests,
        confirmed_closure=args.confirmed_closure,
        provenance=DataProvenance.SIMULATED,
    )


def _tool_analyze_disruption(db: Session, trip_id: str, args: BaseModel) -> dict[str, Any]:
    assert isinstance(args, DisruptionArgs)
    snap = DigitalTwinService.get_snapshot(db, trip_id)
    report = DisruptionAnalyzer.analyze(DigitalTwinService.clone_snapshot(snap), _to_event(args))
    return report.model_dump(mode="json")


def _tool_recover_itinerary(db: Session, trip_id: str, args: BaseModel) -> dict[str, Any]:
    assert isinstance(args, DisruptionArgs)
    resp = MinimumChangeRecoveryEngine.recover(db, trip_id, RecoverRequest(event=_to_event(args)))
    return {
        "impact_summary": resp.impact_report.summary,
        "solver_status": resp.optimization_result.solver_status.value,
        "validation_is_valid": resp.optimization_result.validation_report.is_valid,
        "recovery_stage_used": resp.recovery_stage_used,
        "active_state_modified": resp.active_state_modified,
        "proposal_id": resp.proposal.id if resp.proposal else None,
        "proposal_status": resp.proposal.status.value if resp.proposal else None,
        "comparison": resp.proposal.comparison.model_dump(mode="json") if resp.proposal and resp.proposal.comparison else None,
        "infeasibility_diagnostics": resp.optimization_result.infeasibility_diagnostics,
        "suggested_relaxations": resp.optimization_result.suggested_relaxations,
        "requires_user_approval": resp.proposal is not None,
        "provenance": [DataProvenance.SIMULATED.value, DataProvenance.ESTIMATED.value],
    }


def _tool_simulate_scenario(db: Session, trip_id: str, args: BaseModel) -> dict[str, Any]:
    assert isinstance(args, DisruptionArgs)
    sim = WhatIfSimulationEngine.simulate(db, trip_id, SimulateRequest(event=_to_event(args)))
    return {
        "simulation_id": sim.simulation_id,
        "solver_status": sim.solver_status.value,
        "validation_is_valid": sim.validation_report.is_valid,
        "active_state_modified": sim.active_state_modified,
        "impact_summary": sim.impact_report.summary,
        "comparison": sim.comparison.model_dump(mode="json"),
        "infeasibility_diagnostics": sim.infeasibility_diagnostics,
        "suggested_relaxations": sim.suggested_relaxations,
        "budget_diagnostics": sim.budget_diagnostics,
        "provenance": [sim.provenance.value],
    }


def _tool_compare_itineraries(db: Session, trip_id: str, args: BaseModel) -> dict[str, Any]:
    assert isinstance(args, CompareItinerariesArgs)
    prop = ProposalService.get_proposal(db, trip_id, args.proposal_id)
    if prop.comparison is not None:
        return {**prop.comparison.model_dump(mode="json"), "provenance": [DataProvenance.ESTIMATED.value]}
    snap = DigitalTwinService.get_snapshot(db, trip_id)
    diff = ItineraryComparisonEngine.compare(
        original_activities=snap.scheduled_activities,
        revised_activities=prop.proposed_activities,
        original_budget_minor=snap.trip.total_budget_minor,
        revised_budget_minor=snap.trip.total_budget_minor,
        original_expenditure_minor=snap.budget_summary.projected_total_expenditure_minor,
        revised_expenditure_minor=snap.budget_summary.projected_total_expenditure_minor,
    )
    return {**diff.model_dump(mode="json"), "provenance": [DataProvenance.ESTIMATED.value]}


def _tool_get_decision_history(db: Session, trip_id: str, args: BaseModel) -> dict[str, Any]:
    assert isinstance(args, GetDecisionHistoryArgs)
    logs = (
        db.execute(
            select(DecisionLog)
            .where(DecisionLog.trip_id == trip_id)
            .order_by(DecisionLog.created_at.desc())
            .limit(args.limit)
        )
        .scalars()
        .all()
    )
    props = (
        db.execute(
            select(Proposal)
            .where(Proposal.trip_id == trip_id)
            .order_by(Proposal.created_at.desc())
            .limit(args.limit)
        )
        .scalars()
        .all()
    )
    return {
        "decision_logs": [
            {
                "id": d.id,
                "trigger": d.trigger,
                "approval_status": d.approval_status,
                "cost_delta_minor": d.cost_delta_minor,
                "affected_activities": d.affected_activities,
                "proposed_changes": d.proposed_changes,
                "created_at": d.created_at.isoformat(),
            }
            for d in logs
        ],
        "proposals": [
            {
                "id": p.id,
                "trigger_type": p.trigger_type,
                "summary": p.summary,
                "status": p.status,
                "created_at": p.created_at.isoformat(),
            }
            for p in props
        ],
        "provenance": [DataProvenance.CURATED.value],
    }


def _tool_get_weather_forecast(db: Session, trip_id: str, args: BaseModel) -> dict[str, Any]:
    assert isinstance(args, GetDayOptionalArgs)
    from app.services.weather_service import WeatherService

    report = WeatherService.get_trip_weather(db, trip_id)
    data = report.model_dump(mode="json")
    if args.day_index is not None:
        snap = DigitalTwinService.get_snapshot(db, trip_id)
        from datetime import timedelta

        target_date = (snap.trip.start_date + timedelta(days=args.day_index)).isoformat()
        data["daily_forecasts"] = [f for f in data["daily_forecasts"] if f["date"] == target_date]
        data["advisories"] = [a for a in data["advisories"] if a["day_index"] == args.day_index]
    return data


def _tool_get_weather_risks(db: Session, trip_id: str, args: BaseModel) -> dict[str, Any]:
    assert isinstance(args, GetDayOptionalArgs)
    from app.services.weather_service import WeatherService

    report = WeatherService.get_trip_weather(db, trip_id)
    advisories = report.advisories
    if args.day_index is not None:
        advisories = [a for a in advisories if a.day_index == args.day_index]
    return {
        "trip_id": trip_id,
        "horizon_status": report.horizon_status.value,
        "horizon_message": report.horizon_message,
        "advisories": [a.model_dump(mode="json") for a in advisories],
        "attribution": report.attribution,
        "provenance": [report.horizon_status.value],
    }


def _tool_get_route_information(db: Session, trip_id: str, args: BaseModel) -> dict[str, Any]:
    assert isinstance(args, GetDayOptionalArgs)
    from app.services.routing_service import RoutingService

    if args.day_index is not None:
        plans = [RoutingService.get_day_route(db, trip_id, args.day_index)]
    else:
        plans = RoutingService.get_trip_routes(db, trip_id)
    # Strip heavy polyline coordinates for concise LLM context
    summarized = []
    for p in plans:
        summarized.append(
            {
                "day_index": p.day_index,
                "total_road_distance_km": p.total_road_distance_km,
                "total_travel_time_min": p.total_travel_time_min,
                "has_verified_road_geometry": p.has_verified_road_geometry,
                "has_estimated_fallback": p.has_estimated_fallback,
                "segments": [
                    {
                        "origin_name": s.origin_name,
                        "dest_name": s.dest_name,
                        "route_type": s.route_type.value,
                        "distance_km": s.distance_km,
                        "duration_min": s.duration_min,
                        "provider": s.provider,
                        "provenance": s.provenance.value,
                    }
                    for s in p.segments
                ],
                "attribution": p.attribution,
            }
        )
    return {
        "trip_id": trip_id,
        "days": summarized,
        "provenance": ["live" if any(d["has_verified_road_geometry"] for d in summarized) else "estimated"],
    }


TOOL_REGISTRY: dict[str, RegisteredTool] = {
    "get_trip_state": RegisteredTool(
        name="get_trip_state",
        description="Retrieve the current trip metadata, dates, traveller count, active version, and data availability notice.",
        args_model=EmptyArgs,
        side_effect=ToolSideEffectClass.READ_ONLY,
        handler=_tool_get_trip_state,
    ),
    "get_budget": RegisteredTool(
        name="get_budget",
        description="Retrieve exact deterministic budget breakdown including total budget, projected expenditure, protected emergency reserve, and discretionary remaining balance.",
        args_model=EmptyArgs,
        side_effect=ToolSideEffectClass.READ_ONLY,
        handler=_tool_get_budget,
    ),
    "get_trip_health": RegisteredTool(
        name="get_trip_health",
        description="Retrieve the transparent heuristic Trip Health Score (0-100) and component observations.",
        args_model=EmptyArgs,
        side_effect=ToolSideEffectClass.READ_ONLY,
        handler=_tool_get_trip_health,
    ),
    "get_day_schedule": RegisteredTool(
        name="get_day_schedule",
        description="Retrieve the ordered scheduled activities for a 0-based day_index (Day 1 = 0, Day 2 = 1, etc.).",
        args_model=GetDayScheduleArgs,
        side_effect=ToolSideEffectClass.READ_ONLY,
        handler=_tool_get_day_schedule,
    ),
    "discover_activities": RegisteredTool(
        name="discover_activities",
        description="Search the curated activity catalog for the trip destination by category, indoor_only flag, and max cost.",
        args_model=DiscoverActivitiesArgs,
        side_effect=ToolSideEffectClass.READ_ONLY,
        handler=_tool_discover_activities,
    ),
    "optimize_itinerary": RegisteredTool(
        name="optimize_itinerary",
        description="Run OR-Tools CP-SAT optimization on the current trip constraints without mutating active state.",
        args_model=OptimizeItineraryArgs,
        side_effect=ToolSideEffectClass.COMPUTE_ONLY,
        handler=_tool_optimize_itinerary,
    ),
    "validate_itinerary": RegisteredTool(
        name="validate_itinerary",
        description="Independently validate the active itinerary against all 12 hard scheduling and budget constraints.",
        args_model=EmptyArgs,
        side_effect=ToolSideEffectClass.READ_ONLY,
        handler=_tool_validate_itinerary,
    ),
    "analyze_disruption": RegisteredTool(
        name="analyze_disruption",
        description="Inspect which bookings or activities are directly/indirectly affected by a disruption without running optimization or modifying trip state. Use simulate_scenario instead when asked 'What happens if...' or 'Can we reduce budget...'.",
        args_model=DisruptionArgs,
        side_effect=ToolSideEffectClass.READ_ONLY,
        handler=_tool_analyze_disruption,
    ),
    "recover_itinerary": RegisteredTool(
        name="recover_itinerary",
        description="Compute a minimum-change recovery plan to fix a disruption and create a PENDING proposal requiring explicit user approval.",
        args_model=DisruptionArgs,
        side_effect=ToolSideEffectClass.CREATES_PENDING_PROPOSAL,
        handler=_tool_recover_itinerary,
    ),
    "simulate_scenario": RegisteredTool(
        name="simulate_scenario",
        description="Run an isolated What-If simulation using CP-SAT to test hypothetical outcomes or feasibility (e.g., 'What happens if an activity is cancelled?', 'Can we reduce our budget to X?', 'What if it rains on Day 2?') without modifying active trip state.",
        args_model=DisruptionArgs,
        side_effect=ToolSideEffectClass.CREATES_SIMULATION,
        handler=_tool_simulate_scenario,
    ),
    "compare_itineraries": RegisteredTool(
        name="compare_itineraries",
        description="Retrieve the detailed before-and-after diff for a specific proposal_id.",
        args_model=CompareItinerariesArgs,
        side_effect=ToolSideEffectClass.READ_ONLY,
        handler=_tool_compare_itineraries,
    ),
    "get_decision_history": RegisteredTool(
        name="get_decision_history",
        description="Retrieve recent decision logs and recovery proposals explaining past itinerary changes.",
        args_model=GetDecisionHistoryArgs,
        side_effect=ToolSideEffectClass.READ_ONLY,
        handler=_tool_get_decision_history,
    ),
    "get_weather_forecast": RegisteredTool(
        name="get_weather_forecast",
        description="Retrieve live Open-Meteo weather forecast for trip dates and destination, or explain forecast horizon limits for distant future trips.",
        args_model=GetDayOptionalArgs,
        side_effect=ToolSideEffectClass.READ_ONLY,
        handler=_tool_get_weather_forecast,
    ),
    "get_weather_risks": RegisteredTool(
        name="get_weather_risks",
        description="Assess weather concern levels (low, moderate, high, insufficient_information) for scheduled outdoor and indoor activities.",
        args_model=GetDayOptionalArgs,
        side_effect=ToolSideEffectClass.READ_ONLY,
        handler=_tool_get_weather_risks,
    ),
    "get_route_information": RegisteredTool(
        name="get_route_information",
        description="Retrieve road distances, travel durations, and routing provenance (OSRM road_route vs Haversine estimated_connection) between scheduled activities.",
        args_model=GetDayOptionalArgs,
        side_effect=ToolSideEffectClass.READ_ONLY,
        handler=_tool_get_route_information,
    ),
    "resolve_destination": RegisteredTool(
        name="resolve_destination",
        description="Resolve a destination query into canonical coordinates, region, country, and ambiguity candidates.",
        args_model=ResolveDestinationArgs,
        side_effect=ToolSideEffectClass.READ_ONLY,
        handler=_tool_resolve_destination,
    ),
    "get_activity_alternatives": RegisteredTool(
        name="get_activity_alternatives",
        description="Retrieve up to 3 compatible backup activity alternatives for scheduled trip activities (suggestions only, not auto-applied).",
        args_model=GetActivityAlternativesArgs,
        side_effect=ToolSideEffectClass.READ_ONLY,
        handler=_tool_get_activity_alternatives,
    ),
    "get_booking_summary": RegisteredTool(
        name="get_booking_summary",
        description="Retrieve all user-entered transportation, accommodation, and custom activity bookings for the active trip.",
        args_model=EmptyArgs,
        side_effect=ToolSideEffectClass.READ_ONLY,
        handler=_tool_get_booking_summary,
    ),
}


def get_llm_tool_declarations() -> list[LLMToolDeclaration]:
    """Export all 12 allowlisted tools as provider-agnostic declarations."""
    return [
        LLMToolDeclaration(
            name=tool.name,
            description=tool.description,
            parameters_schema=tool.args_model.model_json_schema(),
        )
        for tool in TOOL_REGISTRY.values()
    ]
