"""Disruption Impact Analyzer for all 8 supported disruption types."""

from __future__ import annotations

from datetime import timedelta

from app.schemas.digital_twin import TripDigitalTwinSnapshot
from app.schemas.optimization import (
    DisruptionEventRequest,
    DisruptionImpactReport,
    DisruptionType,
)


class DisruptionAnalyzer:
    """Analyzes a disruption event against an isolated Trip Digital Twin snapshot."""

    @staticmethod
    def analyze(
        snapshot: TripDigitalTwinSnapshot,
        event: DisruptionEventRequest,
    ) -> DisruptionImpactReport:
        scheduled = snapshot.scheduled_activities
        bookings = (
            snapshot.transportation_bookings
            + snapshot.accommodation_bookings
            + snapshot.activity_bookings
        )
        protected_booking_ids = [b.id for b in bookings if b.is_locked and b.status.value != "cancelled"]

        affected_ids: list[str] = []
        unaffected_ids: list[str] = []
        impacted_days: set[int] = set()
        updated_arrival_min_day0: int | None = None
        updated_departure_min_last_day: int | None = None
        financial_impact_minor = 0
        is_advisory_only = False
        warnings: list[str] = []
        directly_affected: str | None = event.target_id

        all_ids = [a.activity_id or a.id or a.name for a in scheduled]

        if event.disruption_type == DisruptionType.TRANSPORT_DELAY:
            delay = event.delay_minutes or 0
            if delay <= 0:
                raise ValueError("transport_delay requires delay_minutes > 0.")

            # Find target transport leg (default to inbound leg if target_id omitted)
            inbound = snapshot.transportation_bookings[0] if snapshot.transportation_bookings else None
            target_leg = next(
                (b for b in snapshot.transportation_bookings if b.id == event.target_id),
                inbound,
            )
            if target_leg is not None:
                directly_affected = target_leg.id
                new_end = target_leg.end_at + timedelta(minutes=delay)
                # Check if inbound arrival is on Day 0
                if target_leg.end_at.date() == snapshot.trip.start_date:
                    arrival_min = new_end.hour * 60 + new_end.minute
                    # 60-min station exit + check-in buffer
                    updated_arrival_min_day0 = min(1380, arrival_min + 60)
                    impacted_days.add(0)
                    for act in scheduled:
                        key = act.activity_id or act.id or act.name
                        if act.day_index == 0 and act.start_min < updated_arrival_min_day0:
                            affected_ids.append(key)
                        else:
                            unaffected_ids.append(key)
                else:
                    # Outbound or mid-trip leg delay
                    impacted_days.add(snapshot.trip.duration_days - 1)
                    unaffected_ids = list(all_ids)
            else:
                updated_arrival_min_day0 = min(1380, 540 + delay)
                impacted_days.add(0)
                for act in scheduled:
                    key = act.activity_id or act.id or act.name
                    if act.day_index == 0 and act.start_min < updated_arrival_min_day0:
                        affected_ids.append(key)
                    else:
                        unaffected_ids.append(key)
            summary = (
                f"Transport delay of {delay} min shifts Day 0 arrival anchor to "
                f"{updated_arrival_min_day0} min; {len(affected_ids)} activity(ies) impacted."
            )

        elif event.disruption_type == DisruptionType.TRANSPORT_CANCELLATION:
            target_leg = next(
                (b for b in snapshot.transportation_bookings if b.id == event.target_id),
                snapshot.transportation_bookings[0] if snapshot.transportation_bookings else None,
            )
            if target_leg is not None:
                directly_affected = target_leg.id
                if target_leg.is_refundable:
                    financial_impact_minor = -target_leg.cost_minor
                else:
                    warnings.append(f"Cancelled transport '{target_leg.title}' is non-refundable.")
                impacted_days.add(0)
                for act in scheduled:
                    key = act.activity_id or act.id or act.name
                    if act.day_index == 0:
                        affected_ids.append(key)
                    else:
                        unaffected_ids.append(key)
            else:
                unaffected_ids = list(all_ids)
            summary = f"Transport cancellation impacts {len(affected_ids)} Day 0 activity(ies); remaining days preserved."

        elif event.disruption_type in {DisruptionType.ACTIVITY_CANCELLATION, DisruptionType.VENUE_CLOSURE}:
            target = event.target_id
            for act in scheduled:
                key = act.activity_id or act.id or act.name
                if target and (key == target or act.id == target or act.name.lower() == target.lower()):
                    affected_ids.append(key)
                    impacted_days.add(act.day_index)
                    directly_affected = key
                    financial_impact_minor -= act.cost_total_minor
                else:
                    unaffected_ids.append(key)
            if not affected_ids and target is None and scheduled:
                # Default to first scheduled activity if unspecified
                first = scheduled[0]
                key = first.activity_id or first.id or first.name
                affected_ids.append(key)
                impacted_days.add(first.day_index)
                directly_affected = key
                unaffected_ids = [a.activity_id or a.id or a.name for a in scheduled[1:]]
            summary = f"{event.disruption_type.value} affects {len(affected_ids)} activity(ies) on day(s) {sorted(impacted_days)}."

        elif event.disruption_type == DisruptionType.WEATHER_DISRUPTION:
            # Distinguish confirmed closures from advisory risks
            if not event.confirmed_closure:
                is_advisory_only = True
                unaffected_ids = list(all_ids)
                for act in scheduled:
                    if act.is_outdoor and (event.affected_day_index is None or act.day_index == event.affected_day_index):
                        impacted_days.add(act.day_index)
                warnings.append(
                    "Weather disruption is an advisory forecast risk; outdoor activities are flagged, not forcibly cancelled."
                )
                summary = f"Weather advisory flagged on day(s) {sorted(impacted_days)}; no forced cancellations."
            else:
                for act in scheduled:
                    key = act.activity_id or act.id or act.name
                    day_match = event.affected_day_index is None or act.day_index == event.affected_day_index
                    target_match = event.target_id is None or key == event.target_id or act.name.lower() == event.target_id.lower()
                    if act.is_outdoor and day_match and target_match:
                        affected_ids.append(key)
                        impacted_days.add(act.day_index)
                    else:
                        unaffected_ids.append(key)
                summary = f"Confirmed weather closure impacts {len(affected_ids)} outdoor activity(ies) on day(s) {sorted(impacted_days)}."

        elif event.disruption_type == DisruptionType.BUDGET_REDUCTION:
            current_budget = snapshot.trip.total_budget_minor
            if event.new_budget_minor is not None:
                reduction = max(0, current_budget - event.new_budget_minor)
                new_budget = event.new_budget_minor
            elif event.budget_reduction_minor is not None:
                reduction = event.budget_reduction_minor
                new_budget = max(0, current_budget - reduction)
            else:
                raise ValueError("budget_reduction requires budget_reduction_minor or new_budget_minor.")

            financial_impact_minor = -reduction
            shortfall = max(0, snapshot.budget_summary.projected_total_expenditure_minor - new_budget)
            for act in scheduled:
                key = act.activity_id or act.id or act.name
                if act.cost_total_minor > 0 and not act.is_locked:
                    affected_ids.append(key)
                    impacted_days.add(act.day_index)
                else:
                    unaffected_ids.append(key)
            summary = (
                f"Budget reduced by {reduction} minor to {new_budget} minor; "
                f"projected shortfall is {shortfall} minor across {len(affected_ids)} paid flexible activity(ies)."
            )

        elif event.disruption_type == DisruptionType.ACTIVITY_OVERRUN:
            extra = event.extra_duration_min or 60
            target_day = event.affected_day_index
            for act in scheduled:
                key = act.activity_id or act.id or act.name
                if event.target_id and (key == event.target_id or act.name.lower() == event.target_id.lower()):
                    affected_ids.append(key)
                    target_day = act.day_index
                    impacted_days.add(act.day_index)
                elif target_day is not None and act.day_index == target_day:
                    affected_ids.append(key)
                    impacted_days.add(act.day_index)
                else:
                    unaffected_ids.append(key)
            summary = f"Activity overrun (+{extra} min) impacts day {target_day} schedule ({len(affected_ids)} items)."

        else:  # PREFERENCE_CHANGE
            unaffected_ids = list(all_ids)
            summary = "Preference modification recorded; flexible activities can be re-scored."

        return DisruptionImpactReport(
            disruption_type=event.disruption_type,
            directly_affected_entity=directly_affected,
            impacted_day_indices=sorted(impacted_days),
            updated_arrival_min_day0=updated_arrival_min_day0,
            updated_departure_min_last_day=updated_departure_min_last_day,
            affected_activity_ids=affected_ids,
            unaffected_activity_ids=unaffected_ids,
            protected_booking_ids=protected_booking_ids,
            estimated_financial_impact_minor=financial_impact_minor,
            is_advisory_only=is_advisory_only,
            summary=summary,
            warnings=warnings,
            provenance=event.provenance,
        )
