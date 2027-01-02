"""Independent ConstraintValidator for extracted or manually constructed schedules.

Never assumes a solver output is valid merely because OR-Tools returned OPTIMAL/FEASIBLE.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import math

from app.core.travel_matrix import EARTH_RADIUS_KM, TravelTimeMatrix
from app.schemas.optimization import ValidationReport, ValidationViolation
from app.schemas.versioning import ScheduledActivitySchema


@dataclass
class ValidationContext:
    """Authoritative constraints against which a schedule is validated."""

    duration_days: int
    total_budget_minor: int
    fixed_non_activity_cost_minor: int
    emergency_reserve_minor: int = 0
    day_start_min: dict[int, int] | None = None
    day_end_min: dict[int, int] | None = None
    day_start_anchor_ids: dict[int, str] | None = None
    day_end_anchor_ids: dict[int, str] | None = None
    opening_hours_by_activity_id: dict[str, tuple[int, int]] | None = None
    unavailable_activity_ids: set[str] | None = None
    locked_activities: list[ScheduledActivitySchema] | None = None
    completed_activities: list[ScheduledActivitySchema] | None = None
    mandatory_activity_ids: set[str] | None = None
    travel_matrix: TravelTimeMatrix | None = None


class ConstraintValidator:
    """Independently verifies all 12 hard scheduling & financial constraints."""

    CHECKS = [
        "trip_date_boundaries",
        "activity_opening_hours",
        "activity_durations",
        "no_temporal_overlap",
        "sufficient_travel_time",
        "budget_compliance",
        "fixed_booking_preservation",
        "activity_availability",
        "arrival_departure_restrictions",
        "duplicate_activity_prevention",
        "protected_completed_activities",
        "required_schedule_anchors",
    ]

    @classmethod
    def validate(
        cls,
        schedule: list[ScheduledActivitySchema],
        ctx: ValidationContext,
    ) -> ValidationReport:
        violations: list[ValidationViolation] = []

        seen_ids: dict[str, str] = {}
        by_day: dict[int, list[ScheduledActivitySchema]] = defaultdict(list)

        for act in schedule:
            act_key = act.activity_id or act.id or act.name
            # 1. Trip date boundaries
            if act.day_index < 0 or act.day_index >= ctx.duration_days:
                violations.append(
                    ValidationViolation(
                        rule="trip_date_boundaries",
                        severity="error",
                        message=f"Activity '{act.name}' day_index={act.day_index} is outside [0, {ctx.duration_days - 1}].",
                        affected_activity_ids=[act_key],
                        expected=f"0..{ctx.duration_days - 1}",
                        actual=str(act.day_index),
                        suggested_action="Move activity within trip dates or remove it.",
                    )
                )

            # 3. Activity duration consistency
            if act.end_min - act.start_min != act.duration_min:
                violations.append(
                    ValidationViolation(
                        rule="activity_durations",
                        severity="error",
                        message=f"Activity '{act.name}' interval ({act.end_min - act.start_min}m) != duration_min ({act.duration_min}m).",
                        affected_activity_ids=[act_key],
                        expected=str(act.duration_min),
                        actual=str(act.end_min - act.start_min),
                    )
                )

            # 2. Opening hours
            if ctx.opening_hours_by_activity_id and act.activity_id in ctx.opening_hours_by_activity_id:
                open_m, close_m = ctx.opening_hours_by_activity_id[act.activity_id]
                if act.start_min < open_m or act.end_min > close_m:
                    violations.append(
                        ValidationViolation(
                            rule="activity_opening_hours",
                            severity="error",
                            message=f"Activity '{act.name}' ({act.start_min}-{act.end_min}) outside opening hours ({open_m}-{close_m}).",
                            affected_activity_ids=[act_key],
                            expected=f"{open_m}..{close_m}",
                            actual=f"{act.start_min}..{act.end_min}",
                            suggested_action="Shift activity inside venue opening hours.",
                        )
                    )

            # 8. Activity availability
            if ctx.unavailable_activity_ids and act.activity_id in ctx.unavailable_activity_ids:
                violations.append(
                    ValidationViolation(
                        rule="activity_availability",
                        severity="error",
                        message=f"Unavailable/cancelled activity '{act.name}' is scheduled.",
                        affected_activity_ids=[act_key],
                        suggested_action="Remove unavailable activity or replace with a backup.",
                    )
                )

            # 9. Arrival and departure restrictions
            d_start = (ctx.day_start_min or {}).get(act.day_index, 0)
            d_end = (ctx.day_end_min or {}).get(act.day_index, 1440)
            if act.start_min < d_start or act.end_min > d_end:
                violations.append(
                    ValidationViolation(
                        rule="arrival_departure_restrictions",
                        severity="error",
                        message=f"Activity '{act.name}' ({act.start_min}-{act.end_min}) violates day {act.day_index} window ({d_start}-{d_end}).",
                        affected_activity_ids=[act_key],
                        expected=f"{d_start}..{d_end}",
                        actual=f"{act.start_min}..{act.end_min}",
                        suggested_action="Reschedule after arrival / before departure.",
                    )
                )

            # 10. Duplicate activity prevention
            if act.activity_id:
                if act.activity_id in seen_ids:
                    violations.append(
                        ValidationViolation(
                            rule="duplicate_activity_prevention",
                            severity="error",
                            message=f"Activity '{act.name}' ({act.activity_id}) is scheduled multiple times.",
                            affected_activity_ids=[act.activity_id],
                        )
                    )
                seen_ids[act.activity_id] = act.name

            by_day[act.day_index].append(act)

        # 4 & 5. No temporal overlap, sufficient travel time & anchor continuity
        for day_idx, day_acts in by_day.items():
            ordered = sorted(day_acts, key=lambda a: (a.start_min, a.end_min))
            d_start = (ctx.day_start_min or {}).get(day_idx, 0)
            d_end = (ctx.day_end_min or {}).get(day_idx, 1440)

            # First activity: arrival/start anchor -> first_activity
            if ordered and ctx.travel_matrix and ctx.day_start_anchor_ids:
                s_anchor = ctx.day_start_anchor_ids.get(day_idx)
                first_a = ordered[0]
                if (
                    s_anchor
                    and first_a.activity_id
                    and s_anchor in ctx.travel_matrix.location_ids
                    and first_a.activity_id in ctx.travel_matrix.location_ids
                ):
                    seg_s = ctx.travel_matrix.get_segment(s_anchor, first_a.activity_id)
                    if not seg_s.available or seg_s.duration_min is None:
                        violations.append(
                            ValidationViolation(
                                rule="sufficient_travel_time",
                                severity="error",
                                message=f"Day {day_idx}: Unreachable start anchor '{s_anchor}' -> '{first_a.name}'.",
                                affected_activity_ids=[first_a.activity_id],
                            )
                        )
                    elif first_a.start_min < d_start + seg_s.duration_min:
                        violations.append(
                            ValidationViolation(
                                rule="arrival_departure_restrictions",
                                severity="error",
                                message=(
                                    f"Day {day_idx}: First activity '{first_a.name}' starts at {first_a.start_min}m "
                                    f"before arrival/anchor + {seg_s.duration_min}m travel ({d_start + seg_s.duration_min}m)."
                                ),
                                affected_activity_ids=[first_a.activity_id],
                                expected=f">= {d_start + seg_s.duration_min}",
                                actual=str(first_a.start_min),
                            )
                        )

            # Last activity: last_activity -> departure/end anchor
            if ordered and ctx.travel_matrix and ctx.day_end_anchor_ids:
                e_anchor = ctx.day_end_anchor_ids.get(day_idx)
                last_a = ordered[-1]
                if (
                    e_anchor
                    and last_a.activity_id
                    and e_anchor in ctx.travel_matrix.location_ids
                    and last_a.activity_id in ctx.travel_matrix.location_ids
                ):
                    seg_e = ctx.travel_matrix.get_segment(last_a.activity_id, e_anchor)
                    if not seg_e.available or seg_e.duration_min is None:
                        violations.append(
                            ValidationViolation(
                                rule="sufficient_travel_time",
                                severity="error",
                                message=f"Day {day_idx}: Unreachable end anchor '{last_a.name}' -> '{e_anchor}'.",
                                affected_activity_ids=[last_a.activity_id],
                            )
                        )
                    elif last_a.end_min + seg_e.duration_min > d_end:
                        violations.append(
                            ValidationViolation(
                                rule="arrival_departure_restrictions",
                                severity="error",
                                message=(
                                    f"Day {day_idx}: Last activity '{last_a.name}' ends at {last_a.end_min}m "
                                    f"+ {seg_e.duration_min}m travel > departure/end limit ({d_end}m)."
                                ),
                                affected_activity_ids=[last_a.activity_id],
                                expected=f"<= {d_end - seg_e.duration_min}",
                                actual=str(last_a.end_min),
                            )
                        )

            for i in range(1, len(ordered)):
                prev_a = ordered[i - 1]
                curr_a = ordered[i]
                prev_key = prev_a.activity_id or prev_a.id or prev_a.name
                curr_key = curr_a.activity_id or curr_a.id or curr_a.name

                if curr_a.start_min < prev_a.end_min:
                    violations.append(
                        ValidationViolation(
                            rule="no_temporal_overlap",
                            severity="error",
                            message=f"Day {day_idx}: '{curr_a.name}' starts at {curr_a.start_min} before '{prev_a.name}' ends at {prev_a.end_min}.",
                            affected_activity_ids=[prev_key, curr_key],
                            expected=f">= {prev_a.end_min}",
                            actual=str(curr_a.start_min),
                        )
                    )

                req_travel = curr_a.travel_time_from_prev_min
                if ctx.travel_matrix and prev_a.activity_id and curr_a.activity_id:
                    if prev_a.activity_id in ctx.travel_matrix.location_ids and curr_a.activity_id in ctx.travel_matrix.location_ids:
                        seg = ctx.travel_matrix.get_segment(prev_a.activity_id, curr_a.activity_id)
                        if not seg.available or seg.duration_min is None:
                            violations.append(
                                ValidationViolation(
                                    rule="sufficient_travel_time",
                                    severity="error",
                                    message=f"Day {day_idx}: No travel connection between '{prev_a.name}' and '{curr_a.name}'.",
                                    affected_activity_ids=[prev_key, curr_key],
                                )
                            )
                            continue
                        req_travel = max(req_travel, seg.duration_min)

                if curr_a.start_min - prev_a.end_min < req_travel:
                    violations.append(
                        ValidationViolation(
                            rule="sufficient_travel_time",
                            severity="error",
                            message=(
                                f"Day {day_idx}: Gap {curr_a.start_min - prev_a.end_min}m between "
                                f"'{prev_a.name}' and '{curr_a.name}' < required travel {req_travel}m."
                            ),
                            affected_activity_ids=[prev_key, curr_key],
                            expected=f">= {req_travel}m",
                            actual=f"{curr_a.start_min - prev_a.end_min}m",
                        )
                    )

        # 6. Budget compliance
        activity_cost = sum(a.cost_total_minor for a in schedule)
        projected = ctx.fixed_non_activity_cost_minor + activity_cost
        allowed = ctx.total_budget_minor - ctx.emergency_reserve_minor
        if projected > allowed:
            violations.append(
                ValidationViolation(
                    rule="budget_compliance",
                    severity="error",
                    message=f"Projected cost {projected} minor exceeds allowed budget {allowed} minor.",
                    expected=f"<= {allowed}",
                    actual=str(projected),
                    suggested_action="Remove or swap paid activities for lower-cost alternatives.",
                )
            )

        # 7 & 11. Fixed booking & completed activity preservation
        sched_by_aid = {a.activity_id: a for a in schedule if a.activity_id}
        sched_by_name = {a.name: a for a in schedule}

        for locked in ctx.locked_activities or []:
            match = sched_by_aid.get(locked.activity_id) if locked.activity_id else sched_by_name.get(locked.name)
            key = locked.activity_id or locked.name
            if match is None or match.day_index != locked.day_index or match.start_min != locked.start_min:
                violations.append(
                    ValidationViolation(
                        rule="fixed_booking_preservation",
                        severity="error",
                        message=f"Locked activity '{locked.name}' was moved or removed.",
                        affected_activity_ids=[key],
                    )
                )

        for comp in ctx.completed_activities or []:
            match = sched_by_aid.get(comp.activity_id) if comp.activity_id else sched_by_name.get(comp.name)
            key = comp.activity_id or comp.name
            if match is None or match.day_index != comp.day_index or match.start_min != comp.start_min:
                violations.append(
                    ValidationViolation(
                        rule="protected_completed_activities",
                        severity="error",
                        message=f"Completed activity '{comp.name}' must remain unchanged.",
                        affected_activity_ids=[key],
                    )
                )

        # 12. Mandatory / required anchors
        for req_id in ctx.mandatory_activity_ids or set():
            if req_id not in sched_by_aid:
                violations.append(
                    ValidationViolation(
                        rule="required_schedule_anchors",
                        severity="error",
                        message=f"Mandatory activity '{req_id}' is missing from schedule.",
                        affected_activity_ids=[req_id],
                    )
                )

        # 13. Cross-day geographical continuity check (advisory warning if > 80 km between consecutive days)
        for day_idx in range(ctx.duration_days - 1):
            curr_day = sorted(by_day.get(day_idx, []), key=lambda x: x.start_min)
            next_day = sorted(by_day.get(day_idx + 1, []), key=lambda x: x.start_min)
            if not curr_day or not next_day:
                continue
            last_act = curr_day[-1]
            first_act = next_day[0]
            if (last_act.lat == 0.0 and last_act.lon == 0.0) or (first_act.lat == 0.0 and first_act.lon == 0.0):
                continue
            lat1, lon1, lat2, lon2 = map(math.radians, [last_act.lat, last_act.lon, first_act.lat, first_act.lon])
            dlat = lat2 - lat1
            dlon = lon2 - lon1
            a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
            dist_km = 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))
            if dist_km > 80.0:
                violations.append(
                    ValidationViolation(
                        rule="cross_day_geographical_continuity",
                        severity="warning",
                        message=(
                            f"Day {day_idx + 1} ends at '{last_act.name}' and Day {day_idx + 2} starts at "
                            f"'{first_act.name}' ({dist_km:.1f} km apart). Verify overnight stay or inter-city transfer."
                        ),
                        affected_activity_ids=[
                            last_act.activity_id or last_act.name,
                            first_act.activity_id or first_act.name,
                        ],
                        suggested_action="Add an inter-city transport or accommodation booking between these hubs.",
                    )
                )

        is_valid = len([v for v in violations if v.severity == "error"]) == 0
        summary = "All 12 constraint checks passed." if is_valid else f"Validation failed with {len(violations)} violation(s)."
        return ValidationReport(
            is_valid=is_valid,
            checks_run=list(cls.CHECKS),
            violations=violations,
            summary=summary,
        )
