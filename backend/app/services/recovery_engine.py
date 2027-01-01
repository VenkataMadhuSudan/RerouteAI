"""Staged Local-First Minimum-Change Disruption Recovery Engine."""

from __future__ import annotations

import time
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.optimizer import CPSATItineraryOptimizer, OptimizerConfig
from app.core.validator import ConstraintValidator
from app.db.models import Proposal, Trip
from app.schemas.optimization import (
    OptimizationMode,
    OptimizationResult,
    ProposalResponse,
    ProposalStatus,
    RecoverRequest,
    RecoverResponse,
    SolverStatus,
)
from app.services.digital_twin import DigitalTwinService
from app.services.disruption_analyzer import DisruptionAnalyzer
from app.services.itinerary_comparison import ItineraryComparisonEngine
from app.services.problem_builder import ProblemBuilder


class MinimumChangeRecoveryEngine:
    """Executes staged local-first recovery with a shared total time budget."""

    @staticmethod
    def recover(db: Session, trip_id: str, req: RecoverRequest) -> RecoverResponse:
        deadline = time.perf_counter() + req.timeout_seconds

        # 1. Retrieve current Digital Twin & create isolated working snapshot
        snapshot = DigitalTwinService.get_snapshot(db, trip_id)
        working = DigitalTwinService.clone_snapshot(snapshot)

        # 2. Analyze disruption on working snapshot
        impact_report = DisruptionAnalyzer.analyze(working, req.event)

        # 3. Build optimization problem (preserving originals & mandatory items)
        base_problem = ProblemBuilder.build(
            db,
            working,
            candidate_limit=20,
            impact_report=impact_report,
            event=req.event,
        )

        # 4. Staged recovery: Stage 1 (local) -> Stage 2 (impacted days) -> Stage 3 (global min-change)
        unaffected_set = set(impact_report.unaffected_activity_ids)
        impacted_days = set(impact_report.impacted_day_indices)
        other_days_unaffected = {
            o.activity_id
            for o in base_problem.original_assignments
            if o.activity_id in unaffected_set and o.day_index not in impacted_days
        }

        stages: list[tuple[str, set[str]]] = [
            ("stage_1_local_repair", unaffected_set),
            ("stage_2_impacted_days_relaxed", other_days_unaffected),
            ("stage_3_global_minimum_change", set()),
        ]

        opt_result: OptimizationResult | None = None
        stage_used = "stage_3_global_minimum_change"

        for stage_name, pinned_ids in stages:
            remaining_sec = deadline - time.perf_counter()
            if remaining_sec <= 0.05:
                break

            base_problem.pinned_activity_ids = pinned_ids
            stage_timeout = min(remaining_sec, max(0.5, remaining_sec * 0.6)) if stage_name != "stage_3_global_minimum_change" else remaining_sec
            config = OptimizerConfig(
                mode=OptimizationMode.MINIMUM_CHANGE_RECOVERY,
                allow_expansion=req.allow_expansion,
                timeout_seconds=stage_timeout,
            )
            res = CPSATItineraryOptimizer(config).solve(base_problem)
            opt_result = res
            stage_used = stage_name

            if res.solver_status in {SolverStatus.OPTIMAL, SolverStatus.FEASIBLE} and res.validation_report.is_valid:
                break

        assert opt_result is not None

        # 5. If no valid/feasible schedule, preserve active state & return diagnostics
        if opt_result.solver_status not in {SolverStatus.OPTIMAL, SolverStatus.FEASIBLE} or not opt_result.validation_report.is_valid:
            return RecoverResponse(
                impact_report=impact_report,
                optimization_result=opt_result,
                proposal=None,
                recovery_stage_used=stage_used,
                active_state_modified=False,
            )

        # 6. Compare original vs proposed
        orig_val_ctx = ProblemBuilder.build(db, working)
        orig_conflicts = len(
            ConstraintValidator.validate(
                working.scheduled_activities,
                CPSATItineraryOptimizer._build_validation_context(orig_val_ctx),
            ).violations
        )
        comparison = ItineraryComparisonEngine.compare(
            original_activities=working.scheduled_activities,
            revised_activities=opt_result.scheduled_activities,
            original_budget_minor=working.trip.total_budget_minor,
            revised_budget_minor=base_problem.total_budget_minor,
            original_expenditure_minor=working.budget_summary.projected_total_expenditure_minor,
            revised_expenditure_minor=opt_result.projected_total_cost_minor,
            conflicts_before=orig_conflicts,
            conflicts_after=len(opt_result.validation_report.violations),
            fixed_bookings_preserved=impact_report.protected_booking_ids,
        )

        # 7. Persist PENDING proposal (active itinerary remains untouched)
        trip = db.execute(select(Trip).where(Trip.id == trip_id)).scalar_one()
        base_ver_id = trip.active_version_id or "initial"

        diff_payload = {
            "comparison": comparison.model_dump(mode="json"),
            "validation_report": opt_result.validation_report.model_dump(mode="json"),
            "solver_status": opt_result.solver_status.value,
            "recovery_stage_used": stage_used,
            "event": req.event.model_dump(mode="json"),
            "constraint_fingerprint": {
                "total_budget_minor": trip.total_budget_minor,
                "num_travellers": trip.num_travellers,
                "revised_budget_minor": base_problem.total_budget_minor,
            },
        }

        proposal_row = Proposal(
            trip_id=trip.id,
            base_version_id=base_ver_id,
            trigger_type=req.event.disruption_type.value,
            summary=f"{req.event.description} — {comparison.retention_percentage}% activities retained ({stage_used}).",
            proposed_items_json=[a.model_dump(mode="json") for a in opt_result.scheduled_activities],
            diff_json=diff_payload,
            status=ProposalStatus.PENDING.value,
        )
        db.add(proposal_row)
        db.commit()
        db.refresh(proposal_row)

        proposal_resp = ProposalResponse(
            id=proposal_row.id,
            trip_id=proposal_row.trip_id,
            base_version_id=proposal_row.base_version_id,
            trigger_type=proposal_row.trigger_type,
            summary=proposal_row.summary,
            status=ProposalStatus(proposal_row.status),
            proposed_activities=opt_result.scheduled_activities,
            comparison=comparison,
            validation_report=opt_result.validation_report,
            solver_status=opt_result.solver_status,
            created_at=proposal_row.created_at,
        )

        return RecoverResponse(
            impact_report=impact_report,
            optimization_result=opt_result,
            proposal=proposal_resp,
            recovery_stage_used=stage_used,
            active_state_modified=False,
        )
