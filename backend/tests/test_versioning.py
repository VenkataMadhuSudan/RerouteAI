"""Tests for immutable ItineraryVersion management and optimistic locking."""

from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy.orm import Session

from app.db.models import Trip
from app.schemas.common import DataProvenance
from app.schemas.trip import TripCreateRequest
from app.schemas.versioning import CreateVersionRequest, ScheduledActivitySchema
from app.services.trip_service import TripService
from app.services.versioning import VersionConflictError, VersioningService


def _sample_activity(name: str, day: int = 0, start: int = 600) -> ScheduledActivitySchema:
    return ScheduledActivitySchema(
        name=name,
        category="nature",
        day_index=day,
        start_min=start,
        end_min=start + 90,
        duration_min=90,
        travel_time_from_prev_min=15,
        cost_total_minor=50000,
        currency="INR",
        lat=9.96,
        lon=76.24,
        is_locked=False,
        is_outdoor=True,
        provenance=DataProvenance.CURATED,
    )


def test_version_immutability_parent_chain_and_stale_conflict(db_session: Session) -> None:
    created = TripService.create_trip(
        db_session,
        TripCreateRequest(
            origin="Hyderabad",
            destination="Kerala",
            start_date=date(2027, 2, 10),
            end_date=date(2027, 2, 14),
            num_travellers=5,
            total_budget_minor=3750000,
        ),
    )
    trip = db_session.get(Trip, created.id)
    assert trip is not None

    v1 = VersioningService.create_and_activate_version(
        db_session,
        trip,
        CreateVersionRequest(
            base_version_id=None,
            creation_reason="Initial schedule",
            scheduled_activities=[_sample_activity("Fort Kochi Walk", day=0, start=600)],
        ),
    )
    assert v1.version_number == 1
    assert v1.is_active is True
    assert v1.parent_version_id is None

    v2 = VersioningService.create_and_activate_version(
        db_session,
        trip,
        CreateVersionRequest(
            base_version_id=v1.id,
            creation_reason="Added Munnar Trek",
            scheduled_activities=[
                _sample_activity("Fort Kochi Walk", day=0, start=600),
                _sample_activity("Munnar Trek", day=1, start=540),
            ],
        ),
    )
    assert v2.version_number == 2
    assert v2.is_active is True
    assert v2.parent_version_id == v1.id

    # v1 must remain immutable and deactivated
    v1_reloaded = VersioningService.get_version(db_session, trip.id, v1.id)
    assert v1_reloaded.is_active is False
    assert len(v1_reloaded.scheduled_activities) == 1

    # Stale update referencing v1.id must fail with VersionConflictError
    with pytest.raises(VersionConflictError):
        VersioningService.create_and_activate_version(
            db_session,
            trip,
            CreateVersionRequest(
                base_version_id=v1.id,
                creation_reason="Stale overwrite attempt",
                scheduled_activities=[],
            ),
        )
