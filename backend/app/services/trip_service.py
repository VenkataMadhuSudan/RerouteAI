"""Trip management service for creating, listing, retrieving, and updating trips."""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.db.models import IdempotencyRecord, Trip, TripPreferences
from app.schemas.common import DataProvenance
from app.schemas.trip import TripCreateRequest, TripResponse, TripSummaryResponse, TripUpdateRequest
from app.services.digital_twin import DigitalTwinService, TripNotFoundError
from app.services.versioning import VersionConflictError


class TripService:
    """Handles Trip CRUD operations."""

    @staticmethod
    def create_trip(db: Session, req: TripCreateRequest) -> TripResponse:
        title = req.title.strip() if req.title else f"{req.origin} to {req.destination}"
        trip = Trip(
            title=title,
            origin=req.origin,
            destination=req.destination,
            start_date=req.start_date,
            end_date=req.end_date,
            num_travellers=req.num_travellers,
            total_budget_minor=req.total_budget_minor,
            currency=req.currency,
            is_demo=False,
            provenance=DataProvenance.CURATED.value,
        )
        db.add(trip)
        db.flush()

        prefs = TripPreferences(
            trip_id=trip.id,
            transport_preference=req.preferences.transport_preference,
            accommodation_tier=req.preferences.accommodation_tier,
            interests=req.preferences.interests,
            pace=req.preferences.pace,
            dietary_notes=req.preferences.dietary_notes,
            accessibility_notes=req.preferences.accessibility_notes,
        )
        db.add(prefs)
        db.commit()
        db.refresh(trip)

        return DigitalTwinService.build_trip_response(db, trip)

    @staticmethod
    def list_trips(db: Session) -> list[TripSummaryResponse]:
        trips = db.execute(select(Trip).order_by(Trip.created_at.desc())).scalars().all()
        return [
            TripSummaryResponse(
                id=t.id,
                title=t.title,
                origin=t.origin,
                destination=t.destination,
                start_date=t.start_date,
                end_date=t.end_date,
                duration_days=(t.end_date - t.start_date).days + 1,
                num_travellers=t.num_travellers,
                total_budget_minor=t.total_budget_minor,
                currency=t.currency,
                active_version_id=t.active_version_id,
                is_demo=t.is_demo,
                provenance=DataProvenance(t.provenance),
                created_at=t.created_at,
            )
            for t in trips
        ]

    @staticmethod
    def get_trip(db: Session, trip_id: str) -> TripResponse:
        trip = (
            db.execute(select(Trip).where(Trip.id == trip_id).options(selectinload(Trip.preferences)))
            .scalar_one_or_none()
        )
        if trip is None:
            raise TripNotFoundError(f"Trip '{trip_id}' not found.")
        return DigitalTwinService.build_trip_response(db, trip)

    @staticmethod
    def update_trip(db: Session, trip_id: str, req: TripUpdateRequest) -> TripResponse:
        trip = (
            db.execute(select(Trip).where(Trip.id == trip_id).options(selectinload(Trip.preferences)))
            .scalar_one_or_none()
        )
        if trip is None:
            raise TripNotFoundError(f"Trip '{trip_id}' not found.")

        if req.title is not None:
            trip.title = req.title.strip()
        if req.num_travellers is not None:
            trip.num_travellers = req.num_travellers
        if req.total_budget_minor is not None:
            trip.total_budget_minor = req.total_budget_minor
        if req.preferences is not None:
            if trip.preferences is None:
                trip.preferences = TripPreferences(trip_id=trip.id)
            trip.preferences.transport_preference = req.preferences.transport_preference
            trip.preferences.accommodation_tier = req.preferences.accommodation_tier
            trip.preferences.interests = req.preferences.interests
            trip.preferences.pace = req.preferences.pace
            trip.preferences.dietary_notes = req.preferences.dietary_notes
            trip.preferences.accessibility_notes = req.preferences.accessibility_notes

        db.commit()
        db.refresh(trip)
        return DigitalTwinService.build_trip_response(db, trip)

    @staticmethod
    def delete_trip(db: Session, trip_id: str) -> None:
        """Delete a non-demo trip and its dependent records inside a transaction."""
        trip = db.execute(select(Trip).where(Trip.id == trip_id)).scalar_one_or_none()
        if trip is None:
            raise TripNotFoundError(f"Trip '{trip_id}' not found.")
        if trip.is_demo:
            raise VersionConflictError("The canonical demonstration trip cannot be deleted.")

        db.execute(delete(IdempotencyRecord).where(IdempotencyRecord.trip_id == trip_id))
        db.delete(trip)
        db.commit()
