"""Deterministic BudgetCalculator using exact integer minor-unit arithmetic."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable

from app.schemas.budget import (
    BudgetSummaryResponse,
    CategoryBudgetBreakdown,
    DailyBudgetBreakdown,
)
from app.schemas.common import ExpenseCategory, ExpenseStatus
from app.schemas.trip import ExpenseSchema


class BudgetCalculator:
    """Exact deterministic financial calculator. Never uses binary floats for totals."""

    @staticmethod
    def calculate(
        *,
        trip_id: str,
        currency: str,
        num_travellers: int,
        total_budget_minor: int,
        expenses: Iterable[ExpenseSchema],
    ) -> BudgetSummaryResponse:
        if num_travellers < 1:
            raise ValueError("num_travellers must be >= 1")
        if total_budget_minor < 0:
            raise ValueError("total_budget_minor must be >= 0")

        cat_estimated: dict[str, int] = defaultdict(int)
        cat_committed: dict[str, int] = defaultdict(int)
        cat_paid: dict[str, int] = defaultdict(int)
        cat_cancelled_net: dict[str, int] = defaultdict(int)
        daily_totals: dict[int, int] = defaultdict(int)

        committed_costs_minor = 0
        estimated_remaining_minor = 0
        actual_expenditure_minor = 0
        cancelled_sunk_minor = 0
        emergency_reserve_minor = 0

        for exp in expenses:
            cat = exp.category.value if isinstance(exp.category, ExpenseCategory) else str(exp.category)
            status = exp.status.value if isinstance(exp.status, ExpenseStatus) else str(exp.status)
            amount = exp.amount_minor
            refunded = min(exp.refunded_minor, amount)

            if cat == ExpenseCategory.EMERGENCY_RESERVE.value:
                if status in {
                    ExpenseStatus.ESTIMATED.value,
                    ExpenseStatus.COMMITTED.value,
                    ExpenseStatus.PAID.value,
                }:
                    emergency_reserve_minor += amount
                    cat_estimated[cat] += amount
                continue

            if status == ExpenseStatus.ESTIMATED.value:
                estimated_remaining_minor += amount
                cat_estimated[cat] += amount
                if exp.day_index is not None:
                    daily_totals[exp.day_index] += amount

            elif status == ExpenseStatus.COMMITTED.value:
                committed_costs_minor += amount
                cat_committed[cat] += amount
                if exp.day_index is not None:
                    daily_totals[exp.day_index] += amount

            elif status == ExpenseStatus.PAID.value:
                committed_costs_minor += amount
                actual_expenditure_minor += amount
                cat_paid[cat] += amount
                if exp.day_index is not None:
                    daily_totals[exp.day_index] += amount

            elif status in {ExpenseStatus.CANCELLED.value, ExpenseStatus.REFUNDED.value}:
                net_sunk = max(0, amount - refunded) if (exp.is_non_refundable or refunded < amount and status == ExpenseStatus.CANCELLED.value) else 0
                if status == ExpenseStatus.REFUNDED.value:
                    net_sunk = max(0, amount - refunded)
                cancelled_sunk_minor += net_sunk
                if net_sunk > 0:
                    actual_expenditure_minor += net_sunk
                    cat_cancelled_net[cat] += net_sunk
                    if exp.day_index is not None:
                        daily_totals[exp.day_index] += net_sunk

        projected_total_minor = committed_costs_minor + estimated_remaining_minor + cancelled_sunk_minor
        remaining_budget_minor = total_budget_minor - projected_total_minor
        discretionary_remaining_minor = remaining_budget_minor - emergency_reserve_minor
        minimum_unavoidable_minor = committed_costs_minor + cancelled_sunk_minor
        constraint_shortfall_minor = max(
            0, (minimum_unavoidable_minor + emergency_reserve_minor) - total_budget_minor
        )
        is_over_budget = projected_total_minor > total_budget_minor
        over_budget_by_minor = max(0, projected_total_minor - total_budget_minor)

        if total_budget_minor == 0:
            utilization_pct = 100.0 if projected_total_minor > 0 else 0.0
        else:
            pct_dec = (
                Decimal(projected_total_minor) * Decimal(100) / Decimal(total_budget_minor)
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            utilization_pct = float(pct_dec)

        per_person_projected_minor = projected_total_minor // num_travellers
        per_person_budget_minor = total_budget_minor // num_travellers

        category_breakdown = []
        for cat_enum in ExpenseCategory:
            c = cat_enum.value
            total_active = cat_estimated[c] + cat_committed[c] + cat_paid[c] + cat_cancelled_net[c]
            category_breakdown.append(
                CategoryBudgetBreakdown(
                    category=c,
                    estimated_minor=cat_estimated[c],
                    committed_minor=cat_committed[c],
                    paid_minor=cat_paid[c],
                    cancelled_net_minor=cat_cancelled_net[c],
                    total_active_minor=total_active,
                )
            )

        daily_breakdown = [
            DailyBudgetBreakdown(day_index=d, total_active_minor=daily_totals[d])
            for d in sorted(daily_totals.keys())
        ]

        notes = [
            "All monetary calculations use exact integer minor units.",
            "Emergency reserve is tracked separately and excluded from actual/projected expenditure.",
        ]
        if is_over_budget:
            notes.append(f"Trip is over budget by {over_budget_by_minor} minor units ({currency}).")

        return BudgetSummaryResponse(
            trip_id=trip_id,
            currency=currency,
            num_travellers=num_travellers,
            total_budget_minor=total_budget_minor,
            committed_costs_minor=committed_costs_minor,
            estimated_remaining_costs_minor=estimated_remaining_minor,
            actual_expenditure_minor=actual_expenditure_minor,
            projected_total_expenditure_minor=projected_total_minor,
            emergency_reserve_minor=emergency_reserve_minor,
            protected_emergency_reserve_minor=emergency_reserve_minor,
            remaining_budget_minor=remaining_budget_minor,
            discretionary_remaining_minor=discretionary_remaining_minor,
            minimum_unavoidable_expenditure_minor=minimum_unavoidable_minor,
            constraint_shortfall_minor=constraint_shortfall_minor,
            is_over_budget=is_over_budget,
            over_budget_by_minor=over_budget_by_minor,
            utilization_percentage=utilization_pct,
            per_person_projected_minor=per_person_projected_minor,
            per_person_budget_minor=per_person_budget_minor,
            category_breakdown=category_breakdown,
            daily_breakdown=daily_breakdown,
            accounting_notes=notes,
        )
