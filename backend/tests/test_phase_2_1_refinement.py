"""Phase 2.1 regression tests covering separated objectives, pacing, staged recovery, and budget consistency."""

from __future__ import annotations

from ortools.sat.python import cp_model
from sqlalchemy.orm import Session

from app.core.optimizer import (
    CPSATItineraryOptimizer,
    CandidateActivity,
    OptimizationProblem,
    OptimizerConfig,
    OriginalAssignment,
)
from app.core.travel_matrix import GeoLocation, TravelTimeMatrix
from app.db.seed_demo import seed_kerala_demo
from app.schemas.optimization import (
    DisruptionEventRequest,
    DisruptionType,
    OptimizationMode,
    SimulateRequest,
    SolverStatus,
)
from app.services.digital_twin import DigitalTwinService
from app.services.itinerary_comparison import ItineraryComparisonEngine
from app.services.simulation_engine import WhatIfSimulationEngine


def _cand(aid: str, cost: int = 0, pref: int = 75, avail: bool = True, outdoor: bool = True) -> CandidateActivity:
    return CandidateActivity(
        activity_id=aid,
        name=aid,
        category="nature" if outdoor else "culture",
        lat=9.96,
        lon=76.24,
        open_min=480,
        close_min=1200,
        duration_min=90,
        cost_total_minor=cost,
        currency="INR",
        is_outdoor=outdoor,
        weather_sensitive=outdoor,
        preference_score=pref,
        is_available=avail,
    )


def test_1_replacement_does_not_add_unrelated_activities() -> None:
    cands = [
        _cand("a1", avail=False),
        _cand("a2", avail=True),
        _cand("b1", outdoor=False, pref=80),
        _cand("extra1", pref=95),
        _cand("extra2", pref=95),
    ]
    prob = OptimizationProblem(
        duration_days=3,
        total_budget_minor=500000,
        fixed_non_activity_cost_minor=0,
        emergency_reserve_minor=0,
        candidates=cands,
        travel_matrix=TravelTimeMatrix([GeoLocation(c.activity_id, c.name, c.lat, c.lon) for c in cands]),
        original_assignments=[
            OriginalAssignment("a1", day_index=0, start_min=540),
            OriginalAssignment("a2", day_index=1, start_min=540),
        ],
    )
    res = CPSATItineraryOptimizer(
        OptimizerConfig(mode=OptimizationMode.MINIMUM_CHANGE_RECOVERY, allow_expansion=False)
    ).solve(prob)
    assert res.solver_status == SolverStatus.OPTIMAL
    assert len(res.scheduled_activities) == 2
    ids = {a.activity_id for a in res.scheduled_activities}
    assert "a2" in ids
    assert len(ids & {"b1", "extra1", "extra2"}) == 1  # only 1 replacement, 0 unrelated additions


def test_2_delayed_arrival_preserves_unaffected_when_local_repair_exists() -> None:
    cands = [
        _cand("d0_early", pref=80),
        _cand("d1_keep", pref=80),
        _cand("d2_keep", pref=80),
        _cand("d0_backup", pref=70),
    ]
    prob = OptimizationProblem(
        duration_days=3,
        total_budget_minor=500000,
        fixed_non_activity_cost_minor=0,
        emergency_reserve_minor=0,
        candidates=cands,
        travel_matrix=TravelTimeMatrix([GeoLocation(c.activity_id, c.name, c.lat, c.lon) for c in cands]),
        day_start_min={0: 900, 1: 480, 2: 480},  # Day 0 delayed to 15:00 (900m)
        original_assignments=[
            OriginalAssignment("d0_early", day_index=0, start_min=540),
            OriginalAssignment("d1_keep", day_index=1, start_min=600),
            OriginalAssignment("d2_keep", day_index=2, start_min=600),
        ],
        pinned_activity_ids={"d1_keep", "d2_keep"},
    )
    res = CPSATItineraryOptimizer(
        OptimizerConfig(mode=OptimizationMode.MINIMUM_CHANGE_RECOVERY, allow_expansion=False)
    ).solve(prob)
    assert res.solver_status == SolverStatus.OPTIMAL
    by_id = {a.activity_id: a for a in res.scheduled_activities}
    assert by_id["d1_keep"].day_index == 1 and by_id["d1_keep"].start_min == 600
    assert by_id["d2_keep"].day_index == 2 and by_id["d2_keep"].start_min == 600
    assert by_id["d0_early"].day_index == 0 and by_id["d0_early"].start_min >= 900


def test_3_recovery_does_not_unnecessarily_move_activities_to_other_days() -> None:
    cands = [
        _cand("d0_a", pref=80),
        _cand("d0_b", pref=80),
        _cand("d1_a", pref=80),
    ]
    prob = OptimizationProblem(
        duration_days=3,
        total_budget_minor=500000,
        fixed_non_activity_cost_minor=0,
        emergency_reserve_minor=0,
        candidates=cands,
        travel_matrix=TravelTimeMatrix([GeoLocation(c.activity_id, c.name, c.lat, c.lon) for c in cands]),
        day_start_min={0: 600, 1: 480, 2: 480},
        original_assignments=[
            OriginalAssignment("d0_a", day_index=0, start_min=540),  # needs slight shift to 600
            OriginalAssignment("d0_b", day_index=0, start_min=800),
            OriginalAssignment("d1_a", day_index=1, start_min=600),
        ],
    )
    res = CPSATItineraryOptimizer(
        OptimizerConfig(mode=OptimizationMode.MINIMUM_CHANGE_RECOVERY, allow_expansion=False)
    ).solve(prob)
    assert res.solver_status == SolverStatus.OPTIMAL
    by_id = {a.activity_id: a for a in res.scheduled_activities}
    assert by_id["d0_a"].day_index == 0
    assert by_id["d0_b"].day_index == 0
    assert by_id["d1_a"].day_index == 1


def test_4_initial_planning_respects_travel_pace() -> None:
    cands = [_cand(f"c{i}", pref=80) for i in range(6)]
    prob = OptimizationProblem(
        duration_days=1,
        total_budget_minor=500000,
        fixed_non_activity_cost_minor=0,
        emergency_reserve_minor=0,
        candidates=cands,
        travel_matrix=TravelTimeMatrix([GeoLocation(c.activity_id, c.name, c.lat, c.lon) for c in cands]),
    )
    res_relaxed = CPSATItineraryOptimizer(OptimizerConfig(mode=OptimizationMode.INITIAL, pace="relaxed")).solve(prob)
    res_packed = CPSATItineraryOptimizer(OptimizerConfig(mode=OptimizationMode.INITIAL, pace="packed")).solve(prob)
    assert len(res_relaxed.scheduled_activities) <= 2
    assert len(res_packed.scheduled_activities) == 4


def test_5_replacement_cannot_violate_protected_budget_reserve() -> None:
    cands = [
        _cand("a1", cost=0, avail=False),
        _cand("expensive_backup", cost=200000, outdoor=False, pref=95),
        _cand("free_backup", cost=0, outdoor=False, pref=60),
    ]
    prob = OptimizationProblem(
        duration_days=1,
        total_budget_minor=500000,
        fixed_non_activity_cost_minor=200000,
        emergency_reserve_minor=250000,  # allowed for activities = 500k - 250k - 200k = 50k
        candidates=cands,
        travel_matrix=TravelTimeMatrix([GeoLocation(c.activity_id, c.name, c.lat, c.lon) for c in cands]),
        original_assignments=[OriginalAssignment("a1", day_index=0, start_min=540)],
    )
    res = CPSATItineraryOptimizer(OptimizerConfig(mode=OptimizationMode.MINIMUM_CHANGE_RECOVERY)).solve(prob)
    assert res.solver_status == SolverStatus.OPTIMAL
    assert [a.activity_id for a in res.scheduled_activities] == ["free_backup"]


def test_6_original_and_revised_counts_reconcile_exactly(db_session: Session) -> None:
    trip = seed_kerala_demo(db_session)
    snap = DigitalTwinService.get_snapshot(db_session, trip.id)
    sim = WhatIfSimulationEngine.simulate(
        db_session,
        trip.id,
        SimulateRequest(
            event=DisruptionEventRequest(
                disruption_type=DisruptionType.TRANSPORT_DELAY,
                description="6h delay",
                delay_minutes=360,
            )
        ),
    )
    diff = sim.comparison
    orig_count = len(snap.scheduled_activities)
    reconciled_orig = (
        len(diff.activities_preserved)
        + len(diff.activities_rescheduled)
        + len(diff.activities_replaced)
        + len(diff.activities_removed)
    )
    assert reconciled_orig == orig_count


def test_7_unknown_remains_distinct_from_infeasible() -> None:
    assert CPSATItineraryOptimizer._map_status(cp_model.UNKNOWN) == SolverStatus.UNKNOWN
    assert CPSATItineraryOptimizer._map_status(cp_model.INFEASIBLE) == SolverStatus.INFEASIBLE


def test_8_restricted_candidate_infeasibility_warns_clearly() -> None:
    cands = [_cand("a1", avail=False)]
    prob = OptimizationProblem(
        duration_days=1,
        total_budget_minor=100000,
        fixed_non_activity_cost_minor=0,
        emergency_reserve_minor=0,
        candidates=cands,
        travel_matrix=TravelTimeMatrix([GeoLocation("a1", "a1", 9.96, 76.24)]),
        original_assignments=[OriginalAssignment("a1", day_index=0, start_min=540, is_locked=True)],
        candidate_pool_pruned=True,
    )
    diag = CPSATItineraryOptimizer._diagnose_failure(SolverStatus.INFEASIBLE, prob)
    assert any("pruned" in m.lower() for m in diag)


def test_9_discretionary_budget_excludes_protected_reserves(db_session: Session) -> None:
    trip = seed_kerala_demo(db_session)
    before = DigitalTwinService.get_snapshot(db_session, trip.id)
    b = before.budget_summary
    assert b.total_budget_minor == 3750000
    assert b.projected_total_expenditure_minor == 3360000
    assert b.remaining_budget_minor == 390000
    assert b.protected_emergency_reserve_minor == 250000
    assert b.discretionary_remaining_minor == 140000  # 390,000 - 250,000


def test_10_simulations_remain_isolated_after_refinements(db_session: Session) -> None:
    trip = seed_kerala_demo(db_session)
    before = DigitalTwinService.get_snapshot(db_session, trip.id)
    sim = WhatIfSimulationEngine.simulate(
        db_session,
        trip.id,
        SimulateRequest(
            event=DisruptionEventRequest(
                disruption_type=DisruptionType.WEATHER_DISRUPTION,
                description="Sim rain",
                affected_day_index=1,
                confirmed_closure=True,
            )
        ),
    )
    assert sim.active_state_modified is False
    after = DigitalTwinService.get_snapshot(db_session, trip.id)
    assert after.trip.active_version_id == before.trip.active_version_id
    assert after.scheduled_activities == before.scheduled_activities
