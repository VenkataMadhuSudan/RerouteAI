"""Translates a Trip Digital Twin + catalog + optional disruption into an OptimizationProblem."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.optimizer import CandidateActivity, OptimizationProblem, OriginalAssignment
from app.core.travel_matrix import GeoLocation
from app.db.models import Activity
from app.schemas.common import DataProvenance, ExpenseCategory, ExpenseStatus
from app.schemas.digital_twin import TripDigitalTwinSnapshot
from app.schemas.optimization import DisruptionEventRequest, DisruptionImpactReport, DisruptionType
from app.services.routing_service import RoutingService


class ProblemBuilder:
    """Builds an OptimizationProblem without double-counting expenses or fabricating data."""

    @staticmethod
    def build(
        db: Session,
        snapshot: TripDigitalTwinSnapshot,
        *,
        candidate_limit: int = 30,
        impact_report: DisruptionImpactReport | None = None,
        event: DisruptionEventRequest | None = None,
    ) -> OptimizationProblem:
        trip = snapshot.trip
        interests = set((snapshot.preferences.interests if snapshot.preferences else []) or [])
        if event and event.disruption_type == DisruptionType.PREFERENCE_CHANGE and event.new_interests is not None:
            interests = set(event.new_interests)

        # Query destination catalog
        catalog_rows = (
            db.execute(
                select(Activity).where(func.lower(Activity.destination) == trip.destination.strip().lower())
            )
            .scalars()
            .all()
        )

        # Fixed non-activity costs = transport + accommodation + food + misc + non-refundable cancelled
        # (Exclude 'activity' estimated expenses so CP-SAT prices scheduled activities cleanly without double-counting,
        #  and exclude 'emergency_reserve' from expenditure!)
        fixed_non_activity_minor = 0
        for exp in snapshot.all_expenses:
            if exp.category == ExpenseCategory.EMERGENCY_RESERVE:
                continue
            if exp.category == ExpenseCategory.ACTIVITY:
                continue
            if exp.status in {ExpenseStatus.ESTIMATED, ExpenseStatus.COMMITTED, ExpenseStatus.PAID}:
                fixed_non_activity_minor += exp.amount_minor
            elif exp.status in {ExpenseStatus.CANCELLED, ExpenseStatus.REFUNDED}:
                sunk = max(0, exp.amount_minor - min(exp.refunded_minor, exp.amount_minor))
                if exp.is_non_refundable or exp.status == ExpenseStatus.REFUNDED:
                    fixed_non_activity_minor += sunk

        emergency_reserve_minor = snapshot.budget_summary.emergency_reserve_minor

        effective_budget_minor = trip.total_budget_minor
        if event and event.disruption_type == DisruptionType.BUDGET_REDUCTION:
            if event.new_budget_minor is not None:
                effective_budget_minor = event.new_budget_minor
            elif event.budget_reduction_minor is not None:
                effective_budget_minor = max(0, trip.total_budget_minor - event.budget_reduction_minor)

        # Day windows (default 08:00-22:00; Day 0 & Last Day bounded by transport bookings + processing/boarding buffers)
        day_start_min: dict[int, int] = {d: 480 for d in range(trip.duration_days)}
        day_end_min: dict[int, int] = {d: 1320 for d in range(trip.duration_days)}
        arrival_anchor_loc: GeoLocation | None = None
        departure_anchor_loc: GeoLocation | None = None

        for b in snapshot.transportation_bookings:
            if b.status.value == "cancelled":
                continue
            if b.end_at.date() == trip.start_date:
                arr = b.end_at.hour * 60 + b.end_at.minute + 30
                day_start_min[0] = max(day_start_min[0], min(1320, arr))
                if b.lat is not None and b.lon is not None:
                    arrival_anchor_loc = GeoLocation(
                        location_id=f"arrival_{b.id}",
                        name=f"Arrival: {b.title}",
                        lat=b.lat,
                        lon=b.lon,
                    )
            if b.start_at.date() == trip.end_date:
                dep = b.start_at.hour * 60 + b.start_at.minute - 60
                day_end_min[trip.duration_days - 1] = min(day_end_min[trip.duration_days - 1], max(480, dep))
                if b.lat is not None and b.lon is not None:
                    departure_anchor_loc = GeoLocation(
                        location_id=f"departure_{b.id}",
                        name=f"Departure: {b.title}",
                        lat=b.lat,
                        lon=b.lon,
                    )

        if impact_report and impact_report.updated_arrival_min_day0 is not None:
            day_start_min[0] = max(day_start_min[0], impact_report.updated_arrival_min_day0)
        if impact_report and impact_report.updated_departure_min_last_day is not None:
            day_end_min[trip.duration_days - 1] = min(
                day_end_min[trip.duration_days - 1], impact_report.updated_departure_min_last_day
            )

        unavailable_ids: set[str] = set()
        if event and impact_report:
            if event.disruption_type in {
                DisruptionType.ACTIVITY_CANCELLATION,
                DisruptionType.VENUE_CLOSURE,
            }:
                unavailable_ids.update(impact_report.affected_activity_ids)
            elif event.disruption_type == DisruptionType.WEATHER_DISRUPTION and event.confirmed_closure:
                unavailable_ids.update(impact_report.affected_activity_ids)

        weather_risk_days: set[int] = set()
        if event and event.disruption_type == DisruptionType.WEATHER_DISRUPTION and not event.confirmed_closure:
            weather_risk_days.update(impact_report.impacted_day_indices if impact_report else [])

        # Build candidates from catalog (plus any custom scheduled activities not in catalog)
        candidates: list[CandidateActivity] = []
        seen_ids: set[str] = set()

        for row in catalog_rows:
            pref = 85 if row.category in interests else 55
            if row.is_backup_candidate:
                pref = max(pref, 50)
            candidates.append(
                CandidateActivity(
                    activity_id=row.id,
                    name=row.name,
                    category=row.category,
                    lat=row.lat,
                    lon=row.lon,
                    open_min=row.open_min,
                    close_min=row.close_min,
                    duration_min=row.duration_min,
                    cost_total_minor=row.cost_per_person_minor * trip.num_travellers,
                    currency=row.currency,
                    is_outdoor=row.is_outdoor,
                    weather_sensitive=row.weather_sensitive,
                    preference_score=pref,
                    is_available=(row.id not in unavailable_ids),
                    provenance=DataProvenance(row.provenance),
                )
            )
            seen_ids.add(row.id)

        for ab in snapshot.activity_bookings:
            if ab.status.value == "cancelled":
                continue
            aid = str(ab.metadata_json.get("activity_id") or f"booking_{ab.id}")
            if aid in seen_ids:
                continue
            duration_min = int(
                ab.metadata_json.get("duration_min")
                or max(15, int((ab.end_at - ab.start_at).total_seconds() // 60))
            )
            open_min = int(
                ab.metadata_json.get("open_min")
                or (ab.start_at.hour * 60 + ab.start_at.minute if ab.is_locked else 480)
            )
            close_min = int(
                ab.metadata_json.get("close_min")
                or (min(1380, open_min + duration_min) if ab.is_locked else 1320)
            )
            if close_min <= open_min:
                close_min = min(1440, open_min + duration_min)
            candidates.append(
                CandidateActivity(
                    activity_id=aid,
                    name=ab.title,
                    category=str(ab.metadata_json.get("category") or "custom"),
                    lat=ab.lat,
                    lon=ab.lon,
                    open_min=open_min,
                    close_min=close_min,
                    duration_min=duration_min,
                    cost_total_minor=ab.cost_minor,
                    currency=ab.currency,
                    is_outdoor=bool(ab.metadata_json.get("is_outdoor", False)),
                    weather_sensitive=bool(ab.metadata_json.get("weather_sensitive", False)),
                    preference_score=95 if ab.is_locked else 85,
                    is_available=(aid not in unavailable_ids),
                    is_mandatory=bool(ab.is_locked or ab.metadata_json.get("is_mandatory", False)),
                    provenance=ab.provenance,
                )
            )
            seen_ids.add(aid)

        for sa in snapshot.scheduled_activities:
            aid = sa.activity_id or sa.id or sa.name
            if aid not in seen_ids:
                candidates.append(
                    CandidateActivity(
                        activity_id=aid,
                        name=sa.name,
                        category=sa.category,
                        lat=sa.lat,
                        lon=sa.lon,
                        open_min=360,
                        close_min=1320,
                        duration_min=sa.duration_min,
                        cost_total_minor=sa.cost_total_minor,
                        currency=sa.currency,
                        is_outdoor=sa.is_outdoor,
                        weather_sensitive=sa.is_outdoor,
                        preference_score=75,
                        is_available=(aid not in unavailable_ids),
                        provenance=sa.provenance,
                    )
                )
                seen_ids.add(aid)

        pruned = False
        if len(candidates) > candidate_limit:
            # Keep original scheduled activities + highest preference candidates
            orig_ids = {sa.activity_id or sa.id or sa.name for sa in snapshot.scheduled_activities}
            orig_cands = [c for c in candidates if c.activity_id in orig_ids]
            other_cands = sorted(
                [c for c in candidates if c.activity_id not in orig_ids],
                key=lambda c: c.preference_score,
                reverse=True,
            )
            candidates = (orig_cands + other_cands)[:candidate_limit]
            pruned = True

        # Build TravelTimeMatrix over candidates + transport & accommodation anchors
        locations: list[GeoLocation] = [
            GeoLocation(location_id=c.activity_id, name=c.name, lat=c.lat, lon=c.lon) for c in candidates
        ]
        seen_loc_ids = {loc.location_id for loc in locations}
        day_anchor_ids: dict[int, str] = {}
        day_end_anchor_ids: dict[int, str] = {}

        if arrival_anchor_loc and arrival_anchor_loc.location_id not in seen_loc_ids:
            locations.append(arrival_anchor_loc)
            seen_loc_ids.add(arrival_anchor_loc.location_id)
            day_anchor_ids[0] = arrival_anchor_loc.location_id

        if departure_anchor_loc and departure_anchor_loc.location_id not in seen_loc_ids:
            locations.append(departure_anchor_loc)
            seen_loc_ids.add(departure_anchor_loc.location_id)
            day_end_anchor_ids[trip.duration_days - 1] = departure_anchor_loc.location_id

        for stay in snapshot.accommodation_bookings:
            loc_id = f"stay_{stay.id}"
            if loc_id not in seen_loc_ids:
                locations.append(GeoLocation(location_id=loc_id, name=stay.title, lat=stay.lat, lon=stay.lon))
                seen_loc_ids.add(loc_id)

        matrix = RoutingService.build_travel_matrix(locations, use_live_matrix=True)

        original_assignments = [
            OriginalAssignment(
                activity_id=sa.activity_id or sa.id or sa.name,
                day_index=sa.day_index,
                start_min=sa.start_min,
                is_locked=sa.is_locked,
                is_completed=(sa.status == "completed"),
            )
            for sa in snapshot.scheduled_activities
        ]
        orig_assignment_ids = {oa.activity_id for oa in original_assignments}
        for ab in snapshot.activity_bookings:
            if ab.status.value == "cancelled" or not ab.is_locked:
                continue
            aid = str(ab.metadata_json.get("activity_id") or f"booking_{ab.id}")
            if aid not in orig_assignment_ids:
                day_idx = max(0, min(trip.duration_days - 1, (ab.start_at.date() - trip.start_date).days))
                original_assignments.append(
                    OriginalAssignment(
                        activity_id=aid,
                        day_index=day_idx,
                        start_min=ab.start_at.hour * 60 + ab.start_at.minute,
                        is_locked=True,
                        is_completed=False,
                    )
                )
                orig_assignment_ids.add(aid)

        return OptimizationProblem(
            duration_days=trip.duration_days,
            total_budget_minor=effective_budget_minor,
            fixed_non_activity_cost_minor=fixed_non_activity_minor,
            emergency_reserve_minor=emergency_reserve_minor,
            candidates=candidates,
            travel_matrix=matrix,
            day_start_min=day_start_min,
            day_end_min=day_end_min,
            day_anchor_ids=day_anchor_ids,
            day_end_anchor_ids=day_end_anchor_ids,
            original_assignments=original_assignments,
            weather_risk_days=weather_risk_days,
            candidate_pool_pruned=pruned,
        )
