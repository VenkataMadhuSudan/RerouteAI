"""Transparent heuristic TripHealthService (0-100 score)."""

from __future__ import annotations

from app.db.base import utc_now
from app.schemas.budget import BudgetSummaryResponse
from app.schemas.health import HealthComponentScore, TripHealthResponse
from app.schemas.trip import BookingSchema
from app.schemas.versioning import ScheduledActivitySchema


class TripHealthService:
    """Computes a transparent, weighted heuristic health score (0-100).

    Weights:
    - Schedule Feasibility: 30%
    - Budget Flexibility: 25%
    - Identified Risks: 20%
    - Availability Confidence: 15%
    - Backup Options: 10%

    Never assigns 100/100 to unevaluated components; marks trips lacking
    itinerary or expense data as 'incomplete' or 'provisional'.
    """

    WEIGHTS = {
        "budget_flexibility": 0.25,
        "schedule_feasibility": 0.30,
        "identified_risks": 0.20,
        "availability_confidence": 0.15,
        "backup_options": 0.10,
    }

    @classmethod
    def evaluate(
        cls,
        *,
        trip_id: str,
        budget: BudgetSummaryResponse,
        scheduled_activities: list[ScheduledActivitySchema],
        bookings: list[BookingSchema],
        active_disruptions_count: int = 0,
        high_severity_risks_count: int = 0,
        backup_candidates_count: int = 0,
        has_expenses: bool = False,
    ) -> TripHealthResponse:
        missing_info: list[str] = []
        observations: list[str] = []

        # 1. Budget Flexibility (25%)
        if budget.total_budget_minor == 0:
            budget_eval = False
            budget_raw = 0.0
            missing_info.append("Total trip budget is zero; budget flexibility cannot be positively scored.")
            budget_obs = ["Budget is 0."]
        elif not has_expenses:
            budget_eval = False
            budget_raw = 50.0
            missing_info.append("No planned or actual expenses recorded yet.")
            budget_obs = ["Provisional neutral score (50/100) pending expense records."]
        else:
            budget_eval = True
            if budget.is_over_budget:
                over_ratio = budget.over_budget_by_minor / max(1, budget.total_budget_minor)
                budget_raw = max(0.0, round(30.0 - min(30.0, over_ratio * 100.0), 1))
                budget_obs = [f"Over budget by {budget.over_budget_by_minor} minor units."]
            else:
                buffer_pct = 100.0 - budget.utilization_percentage
                budget_raw = min(100.0, round(55.0 + buffer_pct * 1.5, 1))
                budget_obs = [f"Budget buffer: {buffer_pct:.1f}% remaining."]

        # 2. Schedule Feasibility (30%)
        if not scheduled_activities:
            sched_eval = False
            sched_raw = 40.0
            missing_info.append("No scheduled activities in active itinerary yet.")
            sched_obs = ["Provisional score (40/100) until itinerary is generated."]
        else:
            sched_eval = True
            overlaps = 0
            tight_transitions = 0
            by_day: dict[int, list[ScheduledActivitySchema]] = {}
            for act in scheduled_activities:
                by_day.setdefault(act.day_index, []).append(act)
            for day_acts in by_day.values():
                ordered = sorted(day_acts, key=lambda a: a.start_min)
                for idx in range(1, len(ordered)):
                    prev_act = ordered[idx - 1]
                    curr_act = ordered[idx]
                    gap = curr_act.start_min - prev_act.end_min
                    if gap < curr_act.travel_time_from_prev_min:
                        overlaps += 1
                    elif gap - curr_act.travel_time_from_prev_min < 15:
                        tight_transitions += 1
            sched_raw = max(0.0, round(100.0 - overlaps * 30.0 - tight_transitions * 8.0, 1))
            sched_obs = [
                f"{len(scheduled_activities)} scheduled activities across {len(by_day)} day(s).",
                f"Detected {overlaps} time conflict(s) and {tight_transitions} tight buffer(s).",
            ]

        # 3. Identified Risks (20%)
        risk_eval = True
        risk_penalty = active_disruptions_count * 25.0 + high_severity_risks_count * 15.0
        risk_raw = max(0.0, round(100.0 - risk_penalty, 1))
        risk_obs = [
            f"Active disruptions: {active_disruptions_count}; high-severity risks: {high_severity_risks_count}."
        ]

        # 4. Availability Confidence (15%)
        if not bookings and not scheduled_activities:
            avail_eval = False
            avail_raw = 45.0
            missing_info.append("No bookings or scheduled activities to verify availability confidence.")
            avail_obs = ["Provisional score (45/100) pending bookings/activities."]
        else:
            avail_eval = True
            estimated_count = sum(1 for b in bookings if b.provenance.value in {"estimated", "simulated"})
            cancelled_count = sum(1 for b in bookings if b.status.value == "cancelled")
            avail_raw = max(20.0, round(90.0 - estimated_count * 5.0 - cancelled_count * 20.0, 1))
            avail_obs = [
                f"{len(bookings)} booking(s) tracked ({estimated_count} estimated/simulated, {cancelled_count} cancelled)."
            ]

        # 5. Backup Options (10%)
        if backup_candidates_count == 0:
            backup_eval = False
            backup_raw = 30.0
            missing_info.append("No backup activity candidates registered for destination.")
            backup_obs = ["No indoor/backup candidates available yet."]
        else:
            backup_eval = True
            backup_raw = min(100.0, round(50.0 + backup_candidates_count * 10.0, 1))
            backup_obs = [f"{backup_candidates_count} backup activity candidate(s) available."]

        components = [
            HealthComponentScore(
                name="budget_flexibility",
                weight=cls.WEIGHTS["budget_flexibility"],
                raw_score=budget_raw,
                weighted_contribution=round(budget_raw * cls.WEIGHTS["budget_flexibility"], 2),
                evaluated=budget_eval,
                observations=budget_obs,
            ),
            HealthComponentScore(
                name="schedule_feasibility",
                weight=cls.WEIGHTS["schedule_feasibility"],
                raw_score=sched_raw,
                weighted_contribution=round(sched_raw * cls.WEIGHTS["schedule_feasibility"], 2),
                evaluated=sched_eval,
                observations=sched_obs,
            ),
            HealthComponentScore(
                name="identified_risks",
                weight=cls.WEIGHTS["identified_risks"],
                raw_score=risk_raw,
                weighted_contribution=round(risk_raw * cls.WEIGHTS["identified_risks"], 2),
                evaluated=risk_eval,
                observations=risk_obs,
            ),
            HealthComponentScore(
                name="availability_confidence",
                weight=cls.WEIGHTS["availability_confidence"],
                raw_score=avail_raw,
                weighted_contribution=round(avail_raw * cls.WEIGHTS["availability_confidence"], 2),
                evaluated=avail_eval,
                observations=avail_obs,
            ),
            HealthComponentScore(
                name="backup_options",
                weight=cls.WEIGHTS["backup_options"],
                raw_score=backup_raw,
                weighted_contribution=round(backup_raw * cls.WEIGHTS["backup_options"], 2),
                evaluated=backup_eval,
                observations=backup_obs,
            ),
        ]

        overall = round(sum(c.weighted_contribution for c in components), 2)
        overall = max(0.0, min(100.0, overall))

        evaluated_count = sum(1 for c in components if c.evaluated)
        if evaluated_count == len(components) and not missing_info:
            status = "complete"
        elif evaluated_count >= 2:
            status = "provisional"
        else:
            status = "incomplete"

        for comp in components:
            observations.extend(comp.observations)

        return TripHealthResponse(
            trip_id=trip_id,
            overall_score=overall,
            assessment_status=status,
            components=components,
            supporting_observations=observations,
            missing_information=missing_info,
            calculated_at=utc_now(),
        )
