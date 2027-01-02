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
    DisruptionType,
    OptimizationMode,
    SimulateRequest,
    SimulateResponse,
    SolverStatus,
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

        # 6. Compute budget diagnostics dynamically for budget/infeasibility transparency
        budget_diag = None
        if req.event.disruption_type == DisruptionType.BUDGET_REDUCTION or opt_result.solver_status in {
            SolverStatus.INFEASIBLE,
            SolverStatus.UNKNOWN,
        }:
            req_budget = problem.total_budget_minor
            orig_proj = isolated.budget_summary.projected_total_expenditure_minor
            locked_orig_ids = {oa.activity_id for oa in problem.original_assignments if oa.is_locked}
            mandatory_act_cost = sum(
                c.cost_total_minor
                for c in problem.candidates
                if c.is_mandatory or c.activity_id in problem.pinned_activity_ids or c.activity_id in locked_orig_ids
            )
            fixed_commitments = problem.fixed_non_activity_cost_minor + mandatory_act_cost
            reserve = problem.emergency_reserve_minor
            min_protected_funding = fixed_commitments + reserve
            budget_diag = {
                "requested_budget_minor": req_budget,
                "current_projected_expenditure_minor": orig_proj,
                "projected_shortfall_minor": max(0, orig_proj - req_budget),
                "fixed_commitments_minor": fixed_commitments,
                "protected_emergency_reserve_minor": reserve,
                "minimum_protected_funding_minor": min_protected_funding,
                "minimum_funding_shortfall_minor": max(0, min_protected_funding - req_budget),
                "is_proven_minimum": False,
                "currency": isolated.trip.currency,
            }

        return SimulateResponse(
            simulation_id=sim_row.id,
            base_version_id=sim_row.base_version_id,
            applied_event=req.event,
            impact_report=impact_report,
            solver_status=opt_result.solver_status,
            validation_report=opt_result.validation_report,
            comparison=comparison,
            scheduled_activities=opt_result.scheduled_activities,
            solver_runtime_ms=opt_result.solver_runtime_ms,
            infeasibility_diagnostics=opt_result.infeasibility_diagnostics,
            suggested_relaxations=opt_result.suggested_relaxations,
            budget_diagnostics=budget_diag,
            active_state_modified=False,
            provenance=DataProvenance.SIMULATED,
        )
