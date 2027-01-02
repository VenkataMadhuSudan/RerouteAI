"""Persistent Trip Digital Twin service with isolated snapshot deep-copy."""

from __future__ import annotations

import copy
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.budget import BudgetCalculator
from app.core.health_score import TripHealthService
from app.db.base import utc_now
from app.db.models import Activity, ItineraryVersion, Trip
from app.schemas.common import BookingType, DataProvenance
from app.schemas.digital_twin import (
    DecisionLogSchema,
    DisruptionSchema,
    RiskAssessmentSchema,
    TripDigitalTwinSnapshot,
)
from app.schemas.trip import BookingSchema, ExpenseSchema, TripPreferencesSchema, TripResponse
from app.services.versioning import VersioningService


class TripNotFoundError(Exception):
    """Raised when a requested trip does not exist."""


class DigitalTwinService:
    """Reconstructs and exposes the complete computational state of a Trip."""

    @staticmethod
    def get_data_availability_notice(db: Session, destination: str) -> str | None:
        """Return a transparent notice if the destination has no curated catalog entries."""
        count = db.execute(
            select(func.count(Activity.id)).where(
                func.lower(Activity.destination) == destination.strip().lower()
            )
        ).scalar_one()
        if count == 0:
            return (
                f"Destination '{destination}' currently has no curated activities in the local catalog. "
                "Use activity discovery (OpenStreetMap/Overpass) or add custom activities manually; "
                "Reroute AI will not fabricate activity details."
            )
        return None

    @staticmethod
    def build_trip_response(db: Session, trip: Trip) -> TripResponse:
        duration_days = (trip.end_date - trip.start_date).days + 1
        prefs = TripPreferencesSchema.model_validate(trip.preferences) if trip.preferences else None
        notice = DigitalTwinService.get_data_availability_notice(db, trip.destination)
        return TripResponse(
            id=trip.id,
            title=trip.title,
            origin=trip.origin,
            destination=trip.destination,
            start_date=trip.start_date,
            end_date=trip.end_date,
            duration_days=duration_days,
            num_travellers=trip.num_travellers,
            total_budget_minor=trip.total_budget_minor,
            currency=trip.currency,
            active_version_id=trip.active_version_id,
            is_demo=trip.is_demo,
            provenance=DataProvenance(trip.provenance),
            created_at=trip.created_at,
            updated_at=trip.updated_at,
            preferences=prefs,
            data_availability_notice=notice,
        )

    @staticmethod
    def get_snapshot(db: Session, trip_id: str) -> TripDigitalTwinSnapshot:
        """Reconstruct the complete Trip Digital Twin from SQLite."""
        trip = (
            db.execute(
                select(Trip)
                .where(Trip.id == trip_id)
                .options(
                    selectinload(Trip.preferences),
                    selectinload(Trip.bookings),
                    selectinload(Trip.expenses),
                    selectinload(Trip.disruptions),
                    selectinload(Trip.risk_assessments),
                    selectinload(Trip.decision_logs),
                )
            )
            .scalar_one_or_none()
        )
        if trip is None:
            raise TripNotFoundError(f"Trip '{trip_id}' not found.")

        trip_resp = DigitalTwinService.build_trip_response(db, trip)
        bookings = [BookingSchema.model_validate(b) for b in trip.bookings]
        transport_bookings = [b for b in bookings if b.booking_type == BookingType.TRANSPORT]
        accommodation_bookings = [b for b in bookings if b.booking_type == BookingType.ACCOMMODATION]
        activity_bookings = [b for b in bookings if b.booking_type == BookingType.ACTIVITY]

        all_expenses = [ExpenseSchema.model_validate(e) for e in trip.expenses]
        planned_expenses = [e for e in all_expenses if e.status.value in {"estimated", "committed"}]
        actual_expenses = [e for e in all_expenses if e.status.value == "paid"]

        active_version = None
        scheduled_activities = []
        if trip.active_version_id:
            ver = (
                db.execute(
                    select(ItineraryVersion)
                    .where(ItineraryVersion.id == trip.active_version_id)
                    .options(selectinload(ItineraryVersion.scheduled_activities))
                )
                .scalar_one_or_none()
            )
            if ver is not None:
                active_version = VersioningService._to_response(ver)
                scheduled_activities = active_version.scheduled_activities

        budget_summary = BudgetCalculator.calculate(
            trip_id=trip.id,
            currency=trip.currency,
            num_travellers=trip.num_travellers,
            total_budget_minor=trip.total_budget_minor,
            expenses=all_expenses,
        )

        backup_count = db.execute(
            select(func.count(Activity.id)).where(
                func.lower(Activity.destination) == trip.destination.strip().lower(),
                Activity.is_backup_candidate.is_(True),
            )
        ).scalar_one()

        active_disruptions = [d for d in trip.disruptions if d.status == "active"]
        high_risks = [r for r in trip.risk_assessments if r.severity == "high"]

        health_assessment = TripHealthService.evaluate(
            trip_id=trip.id,
            budget=budget_summary,
            scheduled_activities=scheduled_activities,
            bookings=bookings,
            active_disruptions_count=len(active_disruptions),
            high_severity_risks_count=len(high_risks),
            backup_candidates_count=backup_count,
            has_expenses=len(all_expenses) > 0,
        )

        provenance_set = {trip.provenance}
        provenance_set.update(b.provenance.value for b in bookings)
        provenance_set.update(e.provenance.value for e in all_expenses)
        provenance_set.update(a.provenance.value for a in scheduled_activities)

        return TripDigitalTwinSnapshot(
            trip=trip_resp,
            preferences=trip_resp.preferences,
            transportation_bookings=transport_bookings,
            accommodation_bookings=accommodation_bookings,
            activity_bookings=activity_bookings,
            active_version=active_version,
            scheduled_activities=scheduled_activities,
            planned_expenses=planned_expenses,
            actual_expenses=actual_expenses,
            all_expenses=all_expenses,
            budget_summary=budget_summary,
            health_assessment=health_assessment,
            disruptions=[DisruptionSchema.model_validate(d) for d in trip.disruptions],
            risks=[RiskAssessmentSchema.model_validate(r) for r in trip.risk_assessments],
            decision_history=[DecisionLogSchema.model_validate(dl) for dl in trip.decision_logs],
            provenance_summary=sorted(provenance_set),
            data_availability_notice=trip_resp.data_availability_notice,
            reconstructed_at=utc_now(),
        )

    @staticmethod
    def clone_snapshot(snapshot: TripDigitalTwinSnapshot) -> TripDigitalTwinSnapshot:
        """Return an isolated deep copy of a Digital Twin snapshot for safe simulation."""
        return copy.deepcopy(snapshot)
