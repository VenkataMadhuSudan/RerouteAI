"""Tests for SQLite database integrity, Trip management, and Trip Digital Twin."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.models import Booking, Trip
from app.db.session import create_db_engine
from app.schemas.trip import TripCreateRequest, TripPreferencesSchema
from app.services.digital_twin import DigitalTwinService, TripNotFoundError
from app.services.trip_service import TripService


def test_database_initialization_and_foreign_key_enforcement(db_session: Session) -> None:
    inspector = inspect(db_session.bind)
    tables = set(inspector.get_table_names())
    expected = {
        "trips",
        "trip_preferences",
        "activities",
        "bookings",
        "expenses",
        "itinerary_versions",
        "scheduled_activities",
        "disruptions",
        "risk_assessments",
        "decision_logs",
        "simulation_results",
        "agent_messages",
        "proposals",
    }
    assert expected.issubset(tables)

    fk_pragma = db_session.execute(text("PRAGMA foreign_keys")).scalar_one()
    assert fk_pragma == 1

    # Inserting a booking for a non-existent trip_id must fail due to FK enforcement
    from datetime import datetime, timezone

    orphan_booking = Booking(
        trip_id="non-existent-trip-id",
        booking_type="transport",
        title="Orphan Train",
        start_at=datetime(2027, 2, 10, 8, 0, tzinfo=timezone.utc),
        end_at=datetime(2027, 2, 10, 12, 0, tzinfo=timezone.utc),
        cost_minor=1000,
        currency="INR",
    )
    db_session.add(orphan_booking)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_transaction_rollback_preserves_state(db_session: Session) -> None:
    trip = TripService.create_trip(
        db_session,
        TripCreateRequest(
            origin="Hyderabad",
            destination="Goa",
            start_date=date(2027, 3, 1),
            end_date=date(2027, 3, 3),
            num_travellers=2,
            total_budget_minor=1500000,
        ),
    )
    # Force an invalid DB update and roll back
    db_trip = db_session.get(Trip, trip.id)
    assert db_trip is not None
    db_trip.num_travellers = 0  # violates CheckConstraint num_travellers >= 1
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    refreshed = TripService.get_trip(db_session, trip.id)
    assert refreshed.num_travellers == 2


def test_digital_twin_empty_itinerary_and_snapshot_isolation(db_session: Session) -> None:
    created = TripService.create_trip(
        db_session,
        TripCreateRequest(
            origin="Bengaluru",
            destination="Coorg",
            start_date=date(2027, 4, 1),
            end_date=date(2027, 4, 3),
            num_travellers=4,
            total_budget_minor=2000000,
            preferences=TripPreferencesSchema(interests=["nature"]),
        ),
    )
    assert created.data_availability_notice is not None
    assert "no curated activities" in created.data_availability_notice.lower()

    snapshot = DigitalTwinService.get_snapshot(db_session, created.id)
    assert snapshot.active_version is None
    assert snapshot.scheduled_activities == []
    assert snapshot.budget_summary.total_budget_minor == 2000000

    cloned = DigitalTwinService.clone_snapshot(snapshot)
    cloned.trip.total_budget_minor = 999
    cloned.trip.title = "Mutated Clone"

    assert snapshot.trip.total_budget_minor == 2000000
    assert snapshot.trip.title != "Mutated Clone"


def test_persistence_across_database_sessions(tmp_path: Path) -> None:
    db_file = tmp_path / "persist.db"
    engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(bind=engine)
    SessionMaker = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with SessionMaker() as s1:
        created = TripService.create_trip(
            s1,
            TripCreateRequest(
                origin="Pune",
                destination="Kerala",
                start_date=date(2027, 5, 1),
                end_date=date(2027, 5, 4),
                num_travellers=3,
                total_budget_minor=2500000,
            ),
        )
        trip_id = created.id

    with SessionMaker() as s2:
        reconstructed = DigitalTwinService.get_snapshot(s2, trip_id)
        assert reconstructed.trip.id == trip_id
        assert reconstructed.trip.destination == "Kerala"

    with pytest.raises(TripNotFoundError):
        with SessionMaker() as s3:
            DigitalTwinService.get_snapshot(s3, "missing-id")

    engine.dispose()
