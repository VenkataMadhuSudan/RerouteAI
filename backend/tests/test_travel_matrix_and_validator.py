"""Tests for TravelTimeMatrix and independent ConstraintValidator."""

from __future__ import annotations

import pytest

from app.core.travel_matrix import GeoLocation, TravelMatrixConfig, TravelTimeMatrix
from app.core.validator import ConstraintValidator, ValidationContext
from app.schemas.common import DataProvenance
from app.schemas.versioning import ScheduledActivitySchema


def test_travel_matrix_haversine_asymmetric_and_validation() -> None:
    locs = [
        GeoLocation("a", "Fort Kochi", 9.9658, 76.2421),
        GeoLocation("b", "Fort Kochi Copy", 9.9658, 76.2421),  # identical coords
        GeoLocation("c", "Munnar", 10.0889, 77.0595),
        GeoLocation("d", "Missing Coords", None, None),
    ]
    matrix = TravelTimeMatrix(
        locs,
        config=TravelMatrixConfig(mode="road_regional"),
        explicit_durations={("a", "c"): 210, ("c", "a"): 195},  # asymmetric
    )

    assert matrix.get_duration_min("a", "a") == 0
    assert matrix.get_duration_min("a", "b") == 0
    assert matrix.get_duration_min("a", "c") == 210
    assert matrix.get_duration_min("c", "a") == 195

    seg_bc = matrix.get_segment("b", "c")
    assert seg_bc.available is True
    assert seg_bc.duration_min is not None and seg_bc.duration_min > 0
    assert seg_bc.provenance == DataProvenance.ESTIMATED

    seg_ad = matrix.get_segment("a", "d")
    assert seg_ad.available is False
    assert seg_ad.duration_min is None  # missing coords must NOT become 0

    with pytest.raises(ValueError):
        TravelTimeMatrix([GeoLocation("dup", "X", 10.0, 76.0), GeoLocation("dup", "Y", 10.0, 76.0)])
    with pytest.raises(ValueError):
        TravelTimeMatrix([GeoLocation("bad", "BadLat", 95.0, 76.0)])
    with pytest.raises(ValueError):
        TravelTimeMatrix(locs[:2], explicit_durations={("a", "b"): -5})


def test_independent_validator_catches_all_major_violations() -> None:
    locs = [
        GeoLocation("a1", "A1", 9.9658, 76.2421),
        GeoLocation("a2", "A2", 10.0889, 77.0595),  # ~90km away
    ]
    matrix = TravelTimeMatrix(locs)

    # Deliberately invalid schedule: overlap + outside opening hours + over budget + missing locked + duplicate
    bad_schedule = [
        ScheduledActivitySchema(
            activity_id="a1",
            name="A1",
            category="nature",
            day_index=0,
            start_min=500,
            end_min=620,
            duration_min=120,
            travel_time_from_prev_min=0,
            cost_total_minor=300000,
            lat=9.9658,
            lon=76.2421,
        ),
        ScheduledActivitySchema(
            activity_id="a2",
            name="A2",
            category="nature",
            day_index=0,
            start_min=600,  # overlaps a1 (ends 620) & violates travel time!
            end_min=720,
            duration_min=120,
            travel_time_from_prev_min=0,
            cost_total_minor=300000,
            lat=10.0889,
            lon=77.0595,
        ),
        ScheduledActivitySchema(
            activity_id="a1",  # duplicate!
            name="A1",
            category="nature",
            day_index=5,  # outside 2-day trip!
            start_min=500,
            end_min=620,
            duration_min=120,
            cost_total_minor=0,
            lat=9.9658,
            lon=76.2421,
        ),
    ]

    locked_a3 = ScheduledActivitySchema(
        activity_id="a3",
        name="Locked A3",
        category="culture",
        day_index=1,
        start_min=600,
        end_min=660,
        duration_min=60,
        lat=9.96,
        lon=76.24,
        is_locked=True,
    )

    ctx = ValidationContext(
        duration_days=2,
        total_budget_minor=500000,
        fixed_non_activity_cost_minor=100000,
        day_start_min={0: 540, 1: 480},
        day_end_min={0: 1200, 1: 1200},
        opening_hours_by_activity_id={"a1": (540, 1080)},
        unavailable_activity_ids={"a2"},
        locked_activities=[locked_a3],
        travel_matrix=matrix,
    )

    report = ConstraintValidator.validate(bad_schedule, ctx)
    assert report.is_valid is False
    rules = {v.rule for v in report.violations}
    assert "no_temporal_overlap" in rules
    assert "sufficient_travel_time" in rules
    assert "trip_date_boundaries" in rules
    assert "duplicate_activity_prevention" in rules
    assert "budget_compliance" in rules
    assert "fixed_booking_preservation" in rules
    assert "activity_availability" in rules
    assert "activity_opening_hours" in rules
