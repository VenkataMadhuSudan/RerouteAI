"""Isolated What-If Simulation Engine.

Executes hypothetical disruptions on deep-copied Trip Digital Twin snapshots
without ever mutating active itinerary versions, bookings, expenses, or constraints.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.optimizer import CPSATItineraryOptimizer, OptimizerConfig
from app.db.models import SimulationResult
from app.schemas.common import DataProvenance
from app.schemas.optimization import (
    OptimizationMode,
    SimulateRequest,
    SimulateResponse,
)
from app.services.digital_twin import DigitalTwinService
from app.services.disruption_analyzer import DisruptionAnalyzer
from app.services.itinerary_comparison import ItineraryComparisonEngine
from app.services.problem_builder import ProblemBuilder


class WhatIfSimulationEngine:
    """Runs non-destructive What-If simulations on isolated snapshots."""

    @staticmethod
    def simulate(db: Session, trip_id: str, req: SimulateRequest) -> SimulateResponse:
        # 1. Reconstruct active Twin and clone into isolated snapshot
        snapshot = DigitalTwinService.get_snapshot(db, trip_id)
        isolated = DigitalTwinService.clone_snapshot(snapshot)

        # 2. Analyze hypothetical event on isolated copy
        impact_report = DisruptionAnalyzer.analyze(isolated, req.event)

        # 3. Solve on isolated problem
        problem = ProblemBuilder.build(
            db,
            isolated,
            candidate_limit=20,
            impact_report=impact_report,
            event=req.event,
        )
        config = OptimizerConfig(
            mode=OptimizationMode.MINIMUM_CHANGE_RECOVERY,
            allow_expansion=False,
            timeout_seconds=req.timeout_seconds,
        )
        opt_result = CPSATItineraryOptimizer(config).solve(problem)

        # 4. Compute before/after comparison
        comparison = ItineraryComparisonEngine.compare(
            original_activities=isolated.scheduled_activities,
            revised_activities=opt_result.scheduled_activities,
            original_budget_minor=isolated.trip.total_budget_minor,
            revised_budget_minor=problem.total_budget_minor,
            original_expenditure_minor=isolated.budget_summary.projected_total_expenditure_minor,
            revised_expenditure_minor=opt_result.projected_total_cost_minor,
            conflicts_before=0,
            conflicts_after=len(opt_result.validation_report.violations),
            fixed_bookings_preserved=impact_report.protected_booking_ids,
        )

        # 5. Persist simulation record separately (never touches active trip/version/expenses)
        sim_row = SimulationResult(
            trip_id=trip_id,
            base_version_id=isolated.trip.active_version_id,
            scenario_type=req.event.disruption_type.value,
            parameters=req.event.model_dump(mode="json"),
            comparison_diff=comparison.model_dump(mode="json"),
            provenance=DataProvenance.SIMULATED.value,
        )
        db.add(sim_row)
        db.commit()
        db.refresh(sim_row)

        return SimulateResponse(
            simulation_id=sim_row.id,
            base_version_id=sim_row.base_version_id,
            applied_event=req.event,
            impact_report=impact_report,
            solver_status=opt_result.solver_status,
            validation_report=opt_result.validation_report,
            comparison=comparison,
            active_state_modified=False,
            provenance=DataProvenance.SIMULATED,
        )
