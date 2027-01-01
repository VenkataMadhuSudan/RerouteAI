"""Pydantic v2 schemas for transparent heuristic TripHealthService."""

from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, Field


class HealthComponentScore(BaseModel):
    name: str
    weight: float
    raw_score: float = Field(..., ge=0.0, le=100.0)
    weighted_contribution: float = Field(..., ge=0.0, le=100.0)
    evaluated: bool
    observations: list[str] = Field(default_factory=list)


class TripHealthResponse(BaseModel):
    trip_id: str
    overall_score: float = Field(..., ge=0.0, le=100.0)
    assessment_status: str = Field(..., pattern="^(complete|provisional|incomplete)$")
    components: list[HealthComponentScore]
    supporting_observations: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    disclaimer: str = (
        "Transparent heuristic indicator based on current trip state; "
        "not a scientifically validated prediction."
    )
    calculated_at: datetime
