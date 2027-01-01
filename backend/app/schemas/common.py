"""Shared Pydantic schemas, provenance enums, and standard error envelopes."""

from __future__ import annotations

from enum import Enum
from typing import Any
from pydantic import BaseModel, Field


class DataProvenance(str, Enum):
    """Explicit origin classification for every data item."""

    CURATED = "curated"
    ESTIMATED = "estimated"
    SIMULATED = "simulated"
    CACHED = "cached"
    LIVE = "live"


class BookingType(str, Enum):
    TRANSPORT = "transport"
    ACCOMMODATION = "accommodation"
    ACTIVITY = "activity"


class BookingStatus(str, Enum):
    PLANNED = "planned"
    BOOKED = "booked"
    DELAYED = "delayed"
    CANCELLED = "cancelled"


class ExpenseCategory(str, Enum):
    TRANSPORT = "transport"
    ACCOMMODATION = "accommodation"
    FOOD = "food"
    ACTIVITY = "activity"
    MISC = "misc"
    EMERGENCY_RESERVE = "emergency_reserve"


class ExpenseStatus(str, Enum):
    ESTIMATED = "estimated"
    COMMITTED = "committed"
    PAID = "paid"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"


class APIErrorDetail(BaseModel):
    code: str = Field(..., description="Machine-readable error code.")
    message: str = Field(..., description="Human-readable error description.")
    details: dict[str, Any] = Field(default_factory=dict)


class APIErrorResponse(BaseModel):
    error: APIErrorDetail
