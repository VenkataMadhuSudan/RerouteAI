"""Itinerary Comparison Engine using stable activity identifiers."""

from __future__ import annotations

from app.schemas.optimization import ItineraryComparisonDiff
from app.schemas.versioning import ScheduledActivitySchema


class ItineraryComparisonEngine:
    """Compares two itinerary snapshots without double-counting replacements."""

    @staticmethod
    def compare(
        *,
        original_activities: list[ScheduledActivitySchema],
        revised_activities: list[ScheduledActivitySchema],
        original_budget_minor: int,
        revised_budget_minor: int,
        original_expenditure_minor: int,
        revised_expenditure_minor: int,
        conflicts_before: int = 0,
        conflicts_after: int = 0,
        fixed_bookings_preserved: list[str] | None = None,
    ) -> ItineraryComparisonDiff:
        def _key(act: ScheduledActivitySchema) -> str:
            return act.activity_id or act.id or act.name

        orig_map = {_key(a): a for a in original_activities}
        rev_map = {_key(a): a for a in revised_activities}

        preserved: list[str] = []
        rescheduled: list[dict] = []
        removed: list[str] = []
        added: list[str] = []
        replaced: list[dict] = []

        for k, orig in orig_map.items():
            if k in rev_map:
                rev = rev_map[k]
                if orig.day_index == rev.day_index and orig.start_min == rev.start_min:
                    preserved.append(k)
                else:
                    rescheduled.append(
                        {
                            "activity_id": k,
                            "name": orig.name,
                            "from_day": orig.day_index,
                            "to_day": rev.day_index,
                            "from_start_min": orig.start_min,
                            "to_start_min": rev.start_min,
                        }
                    )
            else:
                removed.append(k)

        for k in rev_map:
            if k not in orig_map:
                added.append(k)

        # Pair explicit replacements on the same day if 1-to-1 removed/added exist on that day
        unpaired_removed = list(removed)
        unpaired_added = list(added)
        for r_key in list(unpaired_removed):
            r_act = orig_map[r_key]
            match_add = next(
                (a_key for a_key in unpaired_added if rev_map[a_key].day_index == r_act.day_index),
                None,
            )
            if match_add is not None:
                replaced.append(
                    {
                        "removed_id": r_key,
                        "removed_name": r_act.name,
                        "replacement_id": match_add,
                        "replacement_name": rev_map[match_add].name,
                        "day_index": r_act.day_index,
                    }
                )
                unpaired_removed.remove(r_key)
                unpaired_added.remove(match_add)

        orig_travel = sum(a.travel_time_from_prev_min for a in original_activities)
        rev_travel = sum(a.travel_time_from_prev_min for a in revised_activities)
        exp_diff = revised_expenditure_minor - original_expenditure_minor

        if not original_activities:
            retention_pct = 100.0 if revised_activities else 0.0
        else:
            retained = len(preserved) + len(rescheduled)
            retention_pct = round((retained / len(original_activities)) * 100.0, 2)

        explanation = [
            f"Retained {len(preserved)} unchanged and {len(rescheduled)} rescheduled activity(ies) ({retention_pct}% retention).",
            f"Replaced {len(replaced)}, removed {len(unpaired_removed)}, and added {len(unpaired_added)} activity(ies).",
            f"Expenditure delta: {exp_diff} minor units; travel time: {orig_travel}m -> {rev_travel}m.",
        ]

        return ItineraryComparisonDiff(
            original_count=len(original_activities),
            revised_count=len(revised_activities),
            activities_preserved=preserved,
            activities_rescheduled=rescheduled,
            activities_removed=unpaired_removed,
            activities_added=unpaired_added,
            activities_replaced=replaced,
            original_budget_minor=original_budget_minor,
            revised_budget_minor=revised_budget_minor,
            original_expenditure_minor=original_expenditure_minor,
            revised_expenditure_minor=revised_expenditure_minor,
            expenditure_difference_minor=exp_diff,
            original_travel_duration_min=orig_travel,
            revised_travel_duration_min=rev_travel,
            fixed_bookings_preserved=fixed_bookings_preserved or [],
            conflicts_before=conflicts_before,
            conflicts_after=conflicts_after,
            retention_percentage=retention_pct,
            explanation=explanation,
        )
