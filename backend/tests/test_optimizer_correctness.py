"""Synthetic CP-SAT optimizer correctness tests + brute-force verification."""

from __future__ import annotations

import itertools

from app.core.optimizer import (
    CPSATItineraryOptimizer,
    CandidateActivity,
    OptimizationProblem,
    OptimizerConfig,
    OriginalAssignment,
)
from app.core.travel_matrix import GeoLocation, TravelTimeMatrix
from app.schemas.optimization import OptimizationMode, SolverStatus


def _cand(
    aid: str,
    *,
    lat: float = 9.96,
    lon: float = 76.24,
    open_m: int = 480,
    close_m: int = 1200,
    dur: int = 90,
    cost: int = 0,
    pref: int = 70,
    avail: bool = True,
    mandatory: bool = False,
) -> CandidateActivity:
    return CandidateActivity(
        activity_id=aid,
        name=aid,
        category="nature",
        lat=lat,
        lon=lon,
        open_min=open_m,
        close_min=close_m,
        duration_min=dur,
        cost_total_minor=cost,
        currency="INR",
        is_outdoor=True,
        weather_sensitive=False,
        preference_score=pref,
        is_available=avail,
        is_mandatory=mandatory,
    )


def test_one_activity_and_empty_candidate_list() -> None:
    empty_prob = OptimizationProblem(
        duration_days=2,
        total_budget_minor=100000,
        fixed_non_activity_cost_minor=0,
        emergency_reserve_minor=0,
        candidates=[],
        travel_matrix=TravelTimeMatrix([]),
    )
    res_empty = CPSATItineraryOptimizer().solve(empty_prob)
    assert res_empty.solver_status == SolverStatus.OPTIMAL
    assert res_empty.scheduled_activities == []
    assert res_empty.validation_report.is_valid is True

    one = _cand("only_one", pref=80)
    one_prob = OptimizationProblem(
        duration_days=1,
        total_budget_minor=100000,
        fixed_non_activity_cost_minor=0,
        emergency_reserve_minor=0,
        candidates=[one],
        travel_matrix=TravelTimeMatrix([GeoLocation("only_one", "only_one", 9.96, 76.24)]),
    )
    res_one = CPSATItineraryOptimizer().solve(one_prob)
    assert res_one.solver_status == SolverStatus.OPTIMAL
    assert len(res_one.scheduled_activities) == 1
    assert res_one.validation_report.is_valid is True


def test_mutually_exclusive_tight_hours_and_unreachable_locations() -> None:
    # Two 90-min activities both only open 09:00-10:30 (540-630) on a 1-day trip -> mutually exclusive
    c1 = _cand("c1", open_m=540, close_m=630, dur=90, pref=90)
    c2 = _cand("c2", open_m=540, close_m=630, dur=90, pref=60)
    c3 = _cand("c3_unreachable", lat=9.97, lon=76.25, open_m=700, close_m=900, dur=60, pref=95)
    locs = [
        GeoLocation("c1", "c1", 9.96, 76.24),
        GeoLocation("c2", "c2", 9.96, 76.24),
        GeoLocation("c3_unreachable", "c3_unreachable", None, None),  # missing coords -> unreachable from c1/c2
    ]
    matrix = TravelTimeMatrix(locs)
    prob = OptimizationProblem(
        duration_days=1,
        total_budget_minor=100000,
        fixed_non_activity_cost_minor=0,
        emergency_reserve_minor=0,
        candidates=[c1, c2, c3],
        travel_matrix=matrix,
    )
    res = CPSATItineraryOptimizer().solve(prob)
    assert res.solver_status == SolverStatus.OPTIMAL
    assert res.validation_report.is_valid is True
    # Can pick at most one of {c1, c2}, and cannot connect c3 from c1/c2
    chosen = {a.activity_id for a in res.scheduled_activities}
    assert not ({"c1", "c2"}.issubset(chosen))


def test_asymmetric_travel_and_brute_force_comparison() -> None:
    # 3 activities on 1 day with asymmetric travel times; compare CP-SAT objective against brute-force
    c1 = _cand("a", dur=60, pref=80, cost=10000)
    c2 = _cand("b", dur=60, pref=70, cost=10000)
    c3 = _cand("c", dur=60, pref=60, cost=10000)
    locs = [GeoLocation("a", "a", 9.96, 76.24), GeoLocation("b", "b", 9.97, 76.25), GeoLocation("c", "c", 9.98, 76.26)]
    explicit = {
        ("a", "b"): 20,
        ("b", "a"): 120,
        ("b", "c"): 20,
        ("c", "b"): 120,
        ("a", "c"): 30,
        ("c", "a"): 120,
    }
    matrix = TravelTimeMatrix(locs, explicit_durations=explicit)
    cfg = OptimizerConfig(weight_preference=100, weight_travel_min=5, weight_cost_per_100_inr=2)
    prob = OptimizationProblem(
        duration_days=1,
        total_budget_minor=50000,
        fixed_non_activity_cost_minor=0,
        emergency_reserve_minor=0,
        candidates=[c1, c2, c3],
        travel_matrix=matrix,
        day_start_min={0: 540},
        day_end_min={0: 760},  # 220 min window: fits a(60)+20+b(60)+20+c(60)=220 exactly in a->b->c!
    )
    res = CPSATItineraryOptimizer(cfg).solve(prob)
    assert res.solver_status == SolverStatus.OPTIMAL
    assert [a.activity_id for a in res.scheduled_activities] == ["a", "b", "c"]

    # Brute force over all permutations of subsets
    best_bf = -10**9
    for r in range(len([c1, c2, c3]) + 1):
        for perm in itertools.permutations([c1, c2, c3], r):
            t = 540
            feasible = True
            travel_sum = 0
            for idx, item in enumerate(perm):
                if idx > 0:
                    tr = explicit[(perm[idx - 1].activity_id, item.activity_id)]
                    t += tr
                    travel_sum += tr
                t += item.duration_min
                if t > 760:
                    feasible = False
                    break
            if feasible:
                val = sum(cfg.weight_preference * x.preference_score - cfg.weight_cost_per_100_inr * (x.cost_total_minor // 10000) for x in perm) - cfg.weight_travel_min * travel_sum
                best_bf = max(best_bf, val)

    assert res.objective_value == float(best_bf)


def test_fixed_appointments_overnight_bounds_and_infeasible_budget() -> None:
    c1 = _cand("fixed", dur=60, pref=80, cost=20000)
    c2 = _cand("late", open_m=900, close_m=1200, dur=60, pref=90, cost=0)
    locs = [GeoLocation("fixed", "fixed", 9.96, 76.24), GeoLocation("late", "late", 9.96, 76.24)]
    matrix = TravelTimeMatrix(locs)

    # Overnight transport arrives at 10:00 (600m) on Day 0; fixed appointment at 600m fits, Day 1 ends at 840m
    prob = OptimizationProblem(
        duration_days=2,
        total_budget_minor=50000,
        fixed_non_activity_cost_minor=10000,
        emergency_reserve_minor=0,
        candidates=[c1, c2],
        travel_matrix=matrix,
        day_start_min={0: 600, 1: 480},
        day_end_min={0: 1320, 1: 840},
        original_assignments=[OriginalAssignment("fixed", day_index=0, start_min=600, is_locked=True)],
    )
    res = CPSATItineraryOptimizer(OptimizerConfig(mode=OptimizationMode.REOPTIMIZE)).solve(prob)
    assert res.solver_status == SolverStatus.OPTIMAL
    assert res.validation_report.is_valid is True

    # Infeasible budget: fixed_non_activity_cost_minor > total_budget_minor
    prob_inf = OptimizationProblem(
        duration_days=2,
        total_budget_minor=10000,
        fixed_non_activity_cost_minor=25000,
        emergency_reserve_minor=0,
        candidates=[c1],
        travel_matrix=TravelTimeMatrix([locs[0]]),
    )
    res_inf = CPSATItineraryOptimizer().solve(prob_inf)
    assert res_inf.solver_status == SolverStatus.INFEASIBLE
    assert res_inf.scheduled_activities == []
    assert len(res_inf.infeasibility_diagnostics) >= 1
