"""Backup activity recommendation service (suggested alternatives, not auto-applied)."""

from __future__ import annotations

from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.travel_matrix import haversine_km
from app.db.models import Activity
from app.services.digital_twin import DigitalTwinService


class BackupAlternative(BaseModel):
    activity_id: str
    name: str
    category: str
    area: str
    duration_min: int
    cost_total_minor: int
    currency: str
    is_outdoor: bool
    distance_km: float | None = None
    reasons: list[str] = Field(default_factory=list)
    provenance: str
    requires_validation_before_apply: bool = True


class ActivityBackupGroup(BaseModel):
    scheduled_activity_id: str | None = None
    scheduled_activity_name: str
    day_index: int
    alternatives: list[BackupAlternative] = Field(default_factory=list)


class BackupRecommendationService:
    """Finds up to 3 compatible backup alternatives per scheduled activity."""

    @staticmethod
    def get_backups_for_trip(
        db: Session,
        trip_id: str,
        *,
        activity_id: str | None = None,
    ) -> list[ActivityBackupGroup]:
        snap = DigitalTwinService.get_snapshot(db, trip_id)
        trip = snap.trip
        scheduled = snap.scheduled_activities
        if activity_id:
            scheduled = [a for a in scheduled if a.activity_id == activity_id or a.id == activity_id]

        if not scheduled:
            return []

        scheduled_ids = {a.activity_id for a in snap.scheduled_activities if a.activity_id}
        interests = {i.lower() for i in (snap.preferences.interests if snap.preferences else [])}
        remaining_budget = max(0, snap.budget_summary.discretionary_remaining_minor)

        catalog = (
            db.execute(
                select(Activity).where(func.lower(Activity.destination) == trip.destination.strip().lower())
            )
            .scalars()
            .all()
        )
        candidates = [c for c in catalog if c.id not in scheduled_ids]

        groups: list[ActivityBackupGroup] = []
        for act in scheduled:
            scored: list[tuple[int, BackupAlternative]] = []
            for cand in candidates:
                score = 0
                reasons: list[str] = []

                cand_cost = cand.cost_per_person_minor * trip.num_travellers
                if cand_cost > act.cost_total_minor + remaining_budget:
                    continue

                if cand.duration_min <= act.duration_min + 15:
                    score += 20
                    reasons.append("Fits the available time")
                elif cand.duration_min > act.duration_min + 60:
                    continue

                dist_km: float | None = None
                if (act.lat != 0.0 or act.lon != 0.0) and (cand.lat != 0.0 or cand.lon != 0.0):
                    dist_km = round(haversine_km(act.lat, act.lon, cand.lat, cand.lon), 2)
                    if dist_km <= 25.0:
                        score += 25
                    elif dist_km > 60.0:
                        continue

                if act.is_outdoor and not cand.is_outdoor:
                    score += 30
                    reasons.append("Nearby indoor alternative" if dist_km is not None and dist_km <= 15 else "Indoor weather-safe option")
                if cand_cost <= act.cost_total_minor:
                    score += 15
                    if cand_cost < act.cost_total_minor:
                        reasons.append("Lower-cost option")
                if cand.category.lower() == act.category.lower():
                    score += 15
                    reasons.append("Similar activity")
                if cand.category.lower() in interests:
                    score += 10

                if not reasons:
                    reasons.append("Compatible destination backup")

                scored.append(
                    (
                        score,
                        BackupAlternative(
                            activity_id=cand.id,
                            name=cand.name,
                            category=cand.category,
                            area=cand.area,
                            duration_min=cand.duration_min,
                            cost_total_minor=cand_cost,
                            currency=cand.currency,
                            is_outdoor=cand.is_outdoor,
                            distance_km=dist_km,
                            reasons=reasons[:3],
                            provenance=cand.provenance,
                        ),
                    )
                )

            scored.sort(key=lambda pair: pair[0], reverse=True)
            groups.append(
                ActivityBackupGroup(
                    scheduled_activity_id=act.activity_id,
                    scheduled_activity_name=act.name,
                    day_index=act.day_index,
                    alternatives=[alt for _, alt in scored[:3]],
                )
            )

        return groups
