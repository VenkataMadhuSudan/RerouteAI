"""Tests for deterministic BudgetCalculator and transparent TripHealthService."""

from __future__ import annotations

from datetime import datetime, timezone

from app.core.budget import BudgetCalculator
from app.core.health_score import TripHealthService
from app.schemas.common import DataProvenance, ExpenseCategory, ExpenseStatus
from app.schemas.trip import ExpenseSchema
from app.schemas.versioning import ScheduledActivitySchema


def _exp(
    *,
    category: ExpenseCategory,
    amount_minor: int,
    status: ExpenseStatus,
    day_index: int | None = 0,
    refunded_minor: int = 0,
    is_non_refundable: bool = False,
) -> ExpenseSchema:
    return ExpenseSchema(
        id="exp-1",
        trip_id="trip-1",
        category=category,
        description="test",
        day_index=day_index,
        amount_minor=amount_minor,
        refunded_minor=refunded_minor,
        currency="INR",
        status=status,
        is_non_refundable=is_non_refundable,
        is_per_person=False,
        provenance=DataProvenance.ESTIMATED,
        created_at=datetime.now(timezone.utc),
    )


def test_budget_exact_arithmetic_and_edge_cases() -> None:
    expenses = [
        _exp(category=ExpenseCategory.TRANSPORT, amount_minor=600000, status=ExpenseStatus.PAID, day_index=0),
        _exp(category=ExpenseCategory.ACCOMMODATION, amount_minor=500000, status=ExpenseStatus.COMMITTED, day_index=0),
        _exp(category=ExpenseCategory.FOOD, amount_minor=400000, status=ExpenseStatus.ESTIMATED, day_index=1),
        _exp(
            category=ExpenseCategory.ACTIVITY,
            amount_minor=200000,
            status=ExpenseStatus.CANCELLED,
            refunded_minor=150000,
            is_non_refundable=True,
            day_index=2,
        ),
        _exp(category=ExpenseCategory.EMERGENCY_RESERVE, amount_minor=250000, status=ExpenseStatus.ESTIMATED),
    ]

    summary = BudgetCalculator.calculate(
        trip_id="trip-1",
        currency="INR",
        num_travellers=5,
        total_budget_minor=3750000,
        expenses=expenses,
    )

    # Committed (paid + committed) = 600,000 + 500,000 = 1,100,000
    assert summary.committed_costs_minor == 1100000
    # Estimated = 400,000 (emergency reserve excluded!)
    assert summary.estimated_remaining_costs_minor == 400000
    # Actual = paid (600,000) + non-refundable cancelled net (50,000) = 650,000
    assert summary.actual_expenditure_minor == 650000
    # Projected = 1,100,000 + 400,000 + 50,000 = 1,550,000
    assert summary.projected_total_expenditure_minor == 1550000
    assert summary.emergency_reserve_minor == 250000
    assert summary.remaining_budget_minor == 3750000 - 1550000
    assert summary.per_person_projected_minor == 1550000 // 5
    assert summary.is_over_budget is False


def test_budget_zero_and_over_budget() -> None:
    empty_zero = BudgetCalculator.calculate(
        trip_id="t0", currency="INR", num_travellers=2, total_budget_minor=0, expenses=[]
    )
    assert empty_zero.utilization_percentage == 0.0
    assert empty_zero.is_over_budget is False

    over = BudgetCalculator.calculate(
        trip_id="t1",
        currency="INR",
        num_travellers=2,
        total_budget_minor=100000,
        expenses=[_exp(category=ExpenseCategory.TRANSPORT, amount_minor=150000, status=ExpenseStatus.COMMITTED)],
    )
    assert over.is_over_budget is True
    assert over.over_budget_by_minor == 50000
    assert over.remaining_budget_minor == -50000
    assert over.utilization_percentage == 150.0


def test_health_score_incomplete_vs_penalized() -> None:
    zero_budget = BudgetCalculator.calculate(
        trip_id="t0", currency="INR", num_travellers=2, total_budget_minor=0, expenses=[]
    )
    incomplete = TripHealthService.evaluate(
        trip_id="t0",
        budget=zero_budget,
        scheduled_activities=[],
        bookings=[],
        has_expenses=False,
    )
    assert incomplete.assessment_status == "incomplete"
    assert 0.0 <= incomplete.overall_score <= 100.0
    assert len(incomplete.missing_information) >= 3
    assert incomplete.overall_score < 60.0

    # Complete state with risk penalties
    ok_budget = BudgetCalculator.calculate(
        trip_id="t1",
        currency="INR",
        num_travellers=5,
        total_budget_minor=3750000,
        expenses=[_exp(category=ExpenseCategory.TRANSPORT, amount_minor=1500000, status=ExpenseStatus.COMMITTED)],
    )
    acts = [
        ScheduledActivitySchema(
            name="A1",
            category="nature",
            day_index=0,
            start_min=540,
            end_min=630,
            duration_min=90,
            travel_time_from_prev_min=0,
            cost_total_minor=0,
            lat=9.9,
            lon=76.2,
        )
    ]
    penalized = TripHealthService.evaluate(
        trip_id="t1",
        budget=ok_budget,
        scheduled_activities=acts,
        bookings=[],
        active_disruptions_count=2,
        high_severity_risks_count=1,
        backup_candidates_count=3,
        has_expenses=True,
    )
    assert penalized.assessment_status == "complete"
    risk_comp = next(c for c in penalized.components if c.name == "identified_risks")
    assert risk_comp.raw_score < 50.0
