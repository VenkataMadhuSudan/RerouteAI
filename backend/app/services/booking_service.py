"""Manual booking and custom user-provided activity management with non-duplicating expense sync."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.optimizer import CPSATItineraryOptimizer
from app.core.validator import ConstraintValidator
from app.db.models import Booking, Expense, Trip
from app.schemas.common import BookingType, DataProvenance, ExpenseCategory, ExpenseStatus
from app.schemas.digital_twin import BookingSchema
from app.schemas.optimization import ValidationReport
from app.services.digital_twin import DigitalTwinService, TripNotFoundError
from app.services.problem_builder import ProblemBuilder


class BookingCreateRequest(BaseModel):
    booking_type: BookingType
    title: str = Field(..., min_length=2, max_length=200)
    transport_subtype: str | None = Field(default=None, max_length=40)  # train, flight, bus, other
    origin: str | None = Field(default=None, max_length=120)
    destination: str | None = Field(default=None, max_length=120)
    start_at: datetime
    end_at: datetime
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lon: float | None = Field(default=None, ge=-180.0, le=180.0)
    cost_minor: int = Field(default=0, ge=0)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    is_locked: bool = True
    is_refundable: bool = False
    status: str = Field(default="booked", pattern="^(planned|booked|delayed|cancelled)$")
    payment_status: str = Field(default="paid", pattern="^(paid|unpaid)$")
    notes: str | None = Field(default=None, max_length=400)
    # Custom activity fields when booking_type == 'activity'
    category: str = Field(default="culture", max_length=64)
    duration_min: int | None = Field(default=None, ge=15, le=720)
    is_outdoor: bool = True
    cost_basis: str = Field(default="group", pattern="^(group|per_person)$")


class BookingUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    origin: str | None = None
    destination: str | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lon: float | None = Field(default=None, ge=-180.0, le=180.0)
    cost_minor: int | None = Field(default=None, ge=0)
    is_locked: bool | None = None
    is_refundable: bool | None = None
    status: str | None = Field(default=None, pattern="^(planned|booked|delayed|cancelled)$")
    payment_status: str | None = Field(default=None, pattern="^(paid|unpaid)$")
    notes: str | None = Field(default=None, max_length=400)


class BookingMutationResult(BaseModel):
    booking: BookingSchema
    needs_replan: bool = False
    validation_report: ValidationReport | None = None


class BookingService:
    """Manages user-entered bookings and custom activities without duplicating ledger expenses."""

    @staticmethod
    def _expense_category(booking_type: str) -> str:
        if booking_type == BookingType.TRANSPORT.value:
            return ExpenseCategory.TRANSPORT.value
        if booking_type == BookingType.ACCOMMODATION.value:
            return ExpenseCategory.ACCOMMODATION.value
        return ExpenseCategory.ACTIVITY.value

    @staticmethod
    def _expense_status(booking_status: str, payment_status: str) -> str:
        if booking_status == "cancelled":
            return ExpenseStatus.CANCELLED.value
        if payment_status == "paid" and booking_status == "booked":
            return ExpenseStatus.PAID.value
        if booking_status == "booked":
            return ExpenseStatus.COMMITTED.value
        return ExpenseStatus.ESTIMATED.value

    @staticmethod
    def _sync_expense(db: Session, booking: Booking, trip: Trip, payment_status: str) -> None:
        exp = db.execute(select(Expense).where(Expense.booking_id == booking.id)).scalar_one_or_none()
        cat = BookingService._expense_category(booking.booking_type)
        exp_status = BookingService._expense_status(booking.status, payment_status)
        day_idx = max(0, (booking.start_at.date() - trip.start_date).days)
        duration_days = (trip.end_date - trip.start_date).days + 1
        if day_idx >= duration_days:
            day_idx = None

        if exp is None:
            exp = Expense(
                trip_id=trip.id,
                booking_id=booking.id,
                category=cat,
                description=booking.title,
                day_index=day_idx,
                amount_minor=booking.cost_minor,
                refunded_minor=0,
                currency=booking.currency,
                status=exp_status,
                is_non_refundable=not booking.is_refundable,
                provenance=DataProvenance.CURATED.value,
            )
            db.add(exp)
        else:
            exp.category = cat
            exp.description = booking.title
            exp.day_index = day_idx
            exp.amount_minor = booking.cost_minor
            exp.status = exp_status
            exp.is_non_refundable = not booking.is_refundable

    @staticmethod
    def _revalidate_if_active(db: Session, trip: Trip) -> tuple[bool, ValidationReport | None]:
        if not trip.active_version_id:
            return False, None
        snap = DigitalTwinService.get_snapshot(db, trip.id)
        problem = ProblemBuilder.build(db, snap)
        ctx = CPSATItineraryOptimizer._build_validation_context(problem)
        report = ConstraintValidator.validate(snap.scheduled_activities, ctx)
        return (not report.is_valid), report

    @staticmethod
    def create_booking(db: Session, trip_id: str, req: BookingCreateRequest) -> BookingMutationResult:
        trip = db.execute(select(Trip).where(Trip.id == trip_id)).scalar_one_or_none()
        if trip is None:
            raise TripNotFoundError(f"Trip '{trip_id}' not found.")

        end_at = req.end_at if req.end_at >= req.start_at else req.start_at
        total_cost = req.cost_minor
        if req.booking_type == BookingType.ACTIVITY and req.cost_basis == "per_person":
            total_cost = req.cost_minor * trip.num_travellers

        dur_min = req.duration_min
        if dur_min is None and end_at > req.start_at:
            dur_min = max(15, int((end_at - req.start_at).total_seconds() // 60))

        meta: dict[str, Any] = {
            "payment_status": req.payment_status,
            "transport_subtype": req.transport_subtype,
            "notes": req.notes,
            "category": req.category,
            "duration_min": dur_min or 90,
            "is_outdoor": req.is_outdoor,
            "cost_basis": req.cost_basis,
        }

        booking = Booking(
            trip_id=trip.id,
            booking_type=req.booking_type.value,
            title=req.title.strip(),
            origin=req.origin.strip() if req.origin else None,
            destination=req.destination.strip() if req.destination else None,
            start_at=req.start_at,
            end_at=end_at,
            lat=req.lat,
            lon=req.lon,
            cost_minor=total_cost,
            currency=req.currency.upper(),
            is_locked=req.is_locked,
            is_refundable=req.is_refundable,
            status=req.status,
            delay_minutes=0,
            metadata_json=meta,
            provenance=DataProvenance.CURATED.value,
        )
        db.add(booking)
        db.flush()
        BookingService._sync_expense(db, booking, trip, req.payment_status)
        db.commit()
        db.refresh(booking)

        needs_replan, report = BookingService._revalidate_if_active(db, trip)
        return BookingMutationResult(
            booking=BookingSchema.model_validate(booking),
            needs_replan=needs_replan,
            validation_report=report,
        )

    @staticmethod
    def update_booking(
        db: Session, trip_id: str, booking_id: str, req: BookingUpdateRequest
    ) -> BookingMutationResult:
        trip = db.execute(select(Trip).where(Trip.id == trip_id)).scalar_one_or_none()
        if trip is None:
            raise TripNotFoundError(f"Trip '{trip_id}' not found.")
        booking = db.execute(
            select(Booking).where(Booking.id == booking_id, Booking.trip_id == trip_id)
        ).scalar_one_or_none()
        if booking is None:
            raise TripNotFoundError(f"Booking '{booking_id}' not found.")

        if req.title is not None:
            booking.title = req.title.strip()
        if req.origin is not None:
            booking.origin = req.origin.strip() or None
        if req.destination is not None:
            booking.destination = req.destination.strip() or None
        if req.start_at is not None:
            booking.start_at = req.start_at
        if req.end_at is not None:
            booking.end_at = max(booking.start_at, req.end_at)
        if req.lat is not None:
            booking.lat = req.lat
        if req.lon is not None:
            booking.lon = req.lon
        if req.cost_minor is not None:
            booking.cost_minor = req.cost_minor
        if req.is_locked is not None:
            booking.is_locked = req.is_locked
        if req.is_refundable is not None:
            booking.is_refundable = req.is_refundable
        if req.status is not None:
            booking.status = req.status

        meta = dict(booking.metadata_json or {})
        if req.payment_status is not None:
            meta["payment_status"] = req.payment_status
        if req.notes is not None:
            meta["notes"] = req.notes
        booking.metadata_json = meta

        BookingService._sync_expense(db, booking, trip, str(meta.get("payment_status", "paid")))
        db.commit()
        db.refresh(booking)

        needs_replan, report = BookingService._revalidate_if_active(db, trip)
        return BookingMutationResult(
            booking=BookingSchema.model_validate(booking),
            needs_replan=needs_replan,
            validation_report=report,
        )

    @staticmethod
    def delete_booking(db: Session, trip_id: str, booking_id: str) -> dict[str, Any]:
        trip = db.execute(select(Trip).where(Trip.id == trip_id)).scalar_one_or_none()
        if trip is None:
            raise TripNotFoundError(f"Trip '{trip_id}' not found.")
        booking = db.execute(
            select(Booking).where(Booking.id == booking_id, Booking.trip_id == trip_id)
        ).scalar_one_or_none()
        if booking is None:
            raise TripNotFoundError(f"Booking '{booking_id}' not found.")

        db.execute(delete(Expense).where(Expense.booking_id == booking.id))
        db.delete(booking)
        db.commit()

        needs_replan, report = BookingService._revalidate_if_active(db, trip)
        return {
            "deleted": True,
            "booking_id": booking_id,
            "needs_replan": needs_replan,
            "validation_report": report.model_dump(mode="json") if report else None,
        }
