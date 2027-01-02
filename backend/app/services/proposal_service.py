"""Proposal Approval and Rejection Service with atomic transactions and optimistic locking."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.validator import ConstraintValidator
from app.db.models import DecisionLog, ItineraryVersion, Proposal, ScheduledActivity, Trip
from app.schemas.common import DataProvenance
from app.schemas.optimization import (
    ItineraryComparisonDiff,
    ProposalResponse,
    ProposalStatus,
    SolverStatus,
    ValidationReport,
)
from app.schemas.versioning import ItineraryVersionResponse, ScheduledActivitySchema
from app.services.digital_twin import DigitalTwinService, TripNotFoundError
from app.services.problem_builder import ProblemBuilder
from app.services.versioning import VersionConflictError, VersioningService


class ProposalNotFoundError(Exception):
    """Raised when a proposal does not exist for the given trip."""


class ProposalService:
    """Manages proposal retrieval, atomic approval, stale detection, and rejection."""

    @staticmethod
    def list_proposals(db: Session, trip_id: str) -> list[ProposalResponse]:
        rows = (
            db.execute(
                select(Proposal)
                .where(Proposal.trip_id == trip_id)
                .order_by(Proposal.created_at.desc())
            )
            .scalars()
            .all()
        )
        return [ProposalService._to_response(r) for r in rows]

    @staticmethod
    def get_proposal(db: Session, trip_id: str, proposal_id: str) -> ProposalResponse:
        row = db.execute(
            select(Proposal).where(Proposal.trip_id == trip_id, Proposal.id == proposal_id)
        ).scalar_one_or_none()
        if row is None:
            raise ProposalNotFoundError(f"Proposal '{proposal_id}' not found for trip '{trip_id}'.")
        return ProposalService._to_response(row)

    @staticmethod
    def approve_proposal(db: Session, trip_id: str, proposal_id: str) -> ItineraryVersionResponse:
        """Atomically validate, activate new version, apply approved constraint changes, and log decision."""
        is_pg = db.bind is not None and db.bind.dialect.name == "postgresql"
        trip_stmt = select(Trip).where(Trip.id == trip_id)
        prop_stmt = select(Proposal).where(Proposal.trip_id == trip_id, Proposal.id == proposal_id)
        if is_pg:
            trip_stmt = trip_stmt.with_for_update()
            prop_stmt = prop_stmt.with_for_update()

        trip = db.execute(trip_stmt).scalar_one_or_none()
        if trip is None:
            raise TripNotFoundError(f"Trip '{trip_id}' not found.")

        proposal = db.execute(prop_stmt).scalar_one_or_none()
        if proposal is None:
            raise ProposalNotFoundError(f"Proposal '{proposal_id}' not found for trip '{trip_id}'.")

        if proposal.status != ProposalStatus.PENDING.value:
            raise VersionConflictError(
                f"Proposal '{proposal_id}' is already '{proposal.status}' and cannot be approved."
            )

        current_active = trip.active_version_id or "initial"
        if proposal.base_version_id != current_active:
            proposal.status = ProposalStatus.STALE.value
            db.commit()
            raise VersionConflictError(
                f"Proposal '{proposal_id}' is stale: base_version_id='{proposal.base_version_id}' "
                f"does not match active_version_id='{current_active}'."
            )

        # Verify trip financial/traveller constraints have not drifted since proposal creation
        fp = (proposal.diff_json or {}).get("constraint_fingerprint", {})
        if fp:
            if fp.get("total_budget_minor") != trip.total_budget_minor or fp.get("num_travellers") != trip.num_travellers:
                proposal.status = ProposalStatus.STALE.value
                db.commit()
                raise VersionConflictError(
                    "Trip constraints or budget changed after proposal creation; proposal marked STALE."
                )

        proposed_acts = [ScheduledActivitySchema.model_validate(item) for item in proposal.proposed_items_json]

        # Revalidate before committing
        snapshot = DigitalTwinService.get_snapshot(db, trip_id)
        from app.core.optimizer import CPSATItineraryOptimizer
        from app.schemas.optimization import DisruptionEventRequest

        raw_event = (proposal.diff_json or {}).get("event")
        event_obj = DisruptionEventRequest.model_validate(raw_event) if raw_event else None
        problem = ProblemBuilder.build(db, snapshot, event=event_obj)
        val_report = ConstraintValidator.validate(
            proposed_acts, CPSATItineraryOptimizer._build_validation_context(problem)
        )
        if not val_report.is_valid:
            raise VersionConflictError(f"Proposed itinerary failed revalidation: {val_report.summary}")

        # Atomic transaction: apply approved budget change (if any), create immutable version, log decision
        revised_budget = fp.get("revised_budget_minor")
        if revised_budget is not None and revised_budget != trip.total_budget_minor:
            trip.total_budget_minor = revised_budget

        existing_versions = (
            db.execute(
                select(ItineraryVersion)
                .where(ItineraryVersion.trip_id == trip.id)
                .order_by(ItineraryVersion.version_number.desc())
            )
            .scalars()
            .all()
        )
        next_num = (existing_versions[0].version_number + 1) if existing_versions else 1
        for v in existing_versions:
            if v.is_active:
                v.is_active = False

        new_ver = ItineraryVersion(
            trip_id=trip.id,
            parent_version_id=trip.active_version_id,
            version_number=next_num,
            creation_reason=f"Approved recovery proposal: {proposal.trigger_type}",
            scheduled_activity_snapshot=[a.model_dump(mode="json") for a in proposed_acts],
            constraint_snapshot={"total_budget_minor": trip.total_budget_minor, "num_travellers": trip.num_travellers},
            validation_status="valid",
            provenance=DataProvenance.ESTIMATED.value,
            is_active=True,
        )
        db.add(new_ver)
        db.flush()

        from app.db.models import Activity

        candidate_aids = {act.activity_id for act in proposed_acts if act.activity_id}
        valid_aids = (
            set(db.execute(select(Activity.id).where(Activity.id.in_(candidate_aids))).scalars().all())
            if candidate_aids
            else set()
        )

        for act in proposed_acts:
            db.add(
                ScheduledActivity(
                    version_id=new_ver.id,
                    activity_id=act.activity_id if act.activity_id in valid_aids else None,
                    name=act.name,
                    category=act.category,
                    day_index=act.day_index,
                    start_min=act.start_min,
                    end_min=act.end_min,
                    duration_min=act.duration_min,
                    travel_time_from_prev_min=act.travel_time_from_prev_min,
                    cost_total_minor=act.cost_total_minor,
                    currency=act.currency,
                    lat=act.lat,
                    lon=act.lon,
                    is_locked=act.is_locked,
                    is_outdoor=act.is_outdoor,
                    status=act.status,
                    provenance=act.provenance.value,
                )
            )

        trip.active_version_id = new_ver.id
        proposal.status = ProposalStatus.APPROVED.value

        comp = (proposal.diff_json or {}).get("comparison", {})
        db.add(
            DecisionLog(
                trip_id=trip.id,
                proposal_id=proposal.id,
                trigger=proposal.trigger_type,
                input_data=raw_event or {},
                tools_executed=["DisruptionAnalyzer", "CPSATItineraryOptimizer", "ConstraintValidator"],
                affected_activities=comp.get("activities_removed", []) + comp.get("activities_added", []),
                proposed_changes=comp,
                constraint_validation=val_report.model_dump(mode="json"),
                cost_delta_minor=comp.get("expenditure_difference_minor", 0),
                source_provenance=[DataProvenance.CURATED.value, DataProvenance.ESTIMATED.value],
                approval_status="approved",
            )
        )
        db.commit()

        return VersioningService.get_version(db, trip.id, new_ver.id)

    @staticmethod
    def reject_proposal(db: Session, trip_id: str, proposal_id: str) -> ProposalResponse:
        proposal = db.execute(
            select(Proposal).where(Proposal.trip_id == trip_id, Proposal.id == proposal_id)
        ).scalar_one_or_none()
        if proposal is None:
            raise ProposalNotFoundError(f"Proposal '{proposal_id}' not found for trip '{trip_id}'.")
        if proposal.status != ProposalStatus.PENDING.value:
            raise VersionConflictError(f"Proposal '{proposal_id}' is already '{proposal.status}'.")

        proposal.status = ProposalStatus.REJECTED.value
        db.add(
            DecisionLog(
                trip_id=trip_id,
                proposal_id=proposal.id,
                trigger=proposal.trigger_type,
                input_data=(proposal.diff_json or {}).get("event", {}),
                tools_executed=["ProposalService.reject_proposal"],
                approval_status="rejected",
            )
        )
        db.commit()
        db.refresh(proposal)
        return ProposalService._to_response(proposal)

    @staticmethod
    def _to_response(row: Proposal) -> ProposalResponse:
        diff = row.diff_json or {}
        acts = [ScheduledActivitySchema.model_validate(a) for a in (row.proposed_items_json or [])]
        comp = ItineraryComparisonDiff.model_validate(diff["comparison"]) if "comparison" in diff else None
        val = ValidationReport.model_validate(diff["validation_report"]) if "validation_report" in diff else None
        solver_st = SolverStatus(diff["solver_status"]) if "solver_status" in diff else None
        return ProposalResponse(
            id=row.id,
            trip_id=row.trip_id,
            base_version_id=row.base_version_id,
            trigger_type=row.trigger_type,
            summary=row.summary,
            status=ProposalStatus(row.status),
            proposed_activities=acts,
            comparison=comp,
            validation_report=val,
            solver_status=solver_st,
            created_at=row.created_at,
        )
