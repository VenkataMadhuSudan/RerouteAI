"""Pydantic v2 schemas for deterministic BudgetCalculator outputs."""

from __future__ import annotations

from pydantic import BaseModel, Field


class CategoryBudgetBreakdown(BaseModel):
    category: str
    estimated_minor: int = 0
    committed_minor: int = 0
    paid_minor: int = 0
    cancelled_net_minor: int = 0
    total_active_minor: int = 0


class DailyBudgetBreakdown(BaseModel):
    day_index: int
    total_active_minor: int = 0


class BudgetSummaryResponse(BaseModel):
    trip_id: str
    currency: str
    num_travellers: int
    total_budget_minor: int
    committed_costs_minor: int
    estimated_remaining_costs_minor: int
    actual_expenditure_minor: int
    projected_total_expenditure_minor: int
    emergency_reserve_minor: int
    protected_emergency_reserve_minor: int = 0
    remaining_budget_minor: int
    discretionary_remaining_minor: int = 0
    minimum_unavoidable_expenditure_minor: int = 0
    constraint_shortfall_minor: int = 0
    is_over_budget: bool
    over_budget_by_minor: int
    utilization_percentage: float = Field(..., description="Derived display percentage rounded to 2 decimals.")
    per_person_projected_minor: int
    per_person_budget_minor: int
    category_breakdown: list[CategoryBudgetBreakdown]
    daily_breakdown: list[DailyBudgetBreakdown]
    accounting_notes: list[str] = Field(default_factory=list)
