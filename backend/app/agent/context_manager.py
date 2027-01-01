"""Relevant trip context builder (avoids dumping the entire Digital Twin repeatedly)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Trip
from app.services.digital_twin import TripNotFoundError


class ContextManager:
    """Builds compact, relevant trip & memory context for the LLM."""

    @staticmethod
    def build_context(
        db: Session,
        trip_id: str,
        memory_meta: dict[str, Any],
    ) -> dict[str, Any]:
        trip = db.execute(select(Trip).where(Trip.id == trip_id)).scalar_one_or_none()
        if trip is None:
            raise TripNotFoundError(f"Trip '{trip_id}' not found.")

        duration_days = (trip.end_date - trip.start_date).days + 1
        today_utc = datetime.now(timezone.utc).date()

        ctx: dict[str, Any] = {
            "trip_id": trip.id,
            "title": trip.title,
            "origin": trip.origin,
            "destination": trip.destination,
            "start_date": trip.start_date.isoformat(),
            "end_date": trip.end_date.isoformat(),
            "duration_days": duration_days,
            "num_travellers": trip.num_travellers,
            "currency": trip.currency,
            "active_version_id": trip.active_version_id,
            "current_utc_date": today_utc.isoformat(),
            "is_demo": trip.is_demo,
        }

        if memory_meta.get("last_ordered_activities"):
            ctx["previously_displayed_ordered_activities"] = memory_meta["last_ordered_activities"]
        if memory_meta.get("version_changed_since_last_turn"):
            ctx["warning_version_changed"] = (
                "The active itinerary version changed since the previous turn; "
                "re-verify current schedule before referencing earlier items."
            )
        return ctx
