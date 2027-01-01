"""Mandatory Phase 2 Scenarios A-G and REST endpoint integration tests."""

from __future__ import annotations

from datetime import date

from fastapi.testclient import TestClient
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
from app.schemas.common import DataProvenance
from app.schemas.optimization import (
    DisruptionEventRequest,
    DisruptionType,
    OptimizationMode,
    RecoverRequest,
    SimulateRequest,
    SolverStatus,
)
from app.schemas.trip import TripCreateRequest
from app.services.digital_twin import DigitalTwinService
from app.services.proposal_service import ProposalService
from app.services.recovery_engine import MinimumChangeRecoveryEngine
from app.services.simulation_engine import WhatIfSimulationEngine
from app.services.trip_service import TripService


def test_scenario_a_train_delay_6_hours(db_session: Session) -> None:
    trip = seed_kerala_demo(db_session)
    before = DigitalTwinService.get_snapshot(db_session, trip.id)
    orig_version_id = before.trip.active_version_id

    resp = MinimumChangeRecoveryEngine.recover(
        db_session,
        trip.id,
        RecoverRequest(
            event=DisruptionEventRequest(
                disruption_type=DisruptionType.TRANSPORT_DELAY,
                description="Sabari Express delayed by 6 hours (360 min)",
                delay_minutes=360,
                provenance=DataProvenance.SIMULATED,
            )
        ),
    )

    # Arrival anchor shifted past Day 0 morning (08:30 + 6h + 1h buffer = 15:30 = 930m)
    assert resp.impact_report.updated_arrival_min_day0 == 930
    assert len(resp.impact_report.affected_activity_ids) >= 2
    assert len(resp.impact_report.protected_booking_ids) >= 1
    assert resp.optimization_result.solver_status in {SolverStatus.OPTIMAL, SolverStatus.FEASIBLE}
    assert resp.optimization_result.validation_report.is_valid is True
    assert resp.proposal is not None
    assert resp.active_state_modified is False

    # Impossible Day 0 timings (< 930m) must not be retained
    for act in resp.proposal.proposed_activities:
        if act.day_index == 0:
            assert act.start_min >= 930

    # Active state unchanged before approval
    after = DigitalTwinService.get_snapshot(db_session, trip.id)
    assert after.trip.active_version_id == orig_version_id


def test_scenario_b_outdoor_activity_weather_cancellation(db_session: Session) -> None:
    trip = seed_kerala_demo(db_session)
    before = DigitalTwinService.get_snapshot(db_session, trip.id)
    munnar_trek = next(a for a in before.scheduled_activities if "Munnar Tea Plantation" in a.name)

    resp = MinimumChangeRecoveryEngine.recover(
        db_session,
        trip.id,
        RecoverRequest(
            event=DisruptionEventRequest(
                disruption_type=DisruptionType.WEATHER_DISRUPTION,
                description="Simulated heavy rainfall closing Munnar Tea Plantation trek",
                target_id=munnar_trek.activity_id,
                affected_day_index=munnar_trek.day_index,
                confirmed_closure=True,
                provenance=DataProvenance.SIMULATED,
            )
        ),
    )

    assert resp.impact_report.provenance == DataProvenance.SIMULATED
    assert munnar_trek.activity_id in resp.impact_report.affected_activity_ids
    assert resp.optimization_result.validation_report.is_valid is True
    assert resp.proposal is not None

    proposed_ids = {a.activity_id for a in resp.proposal.proposed_activities}
    assert munnar_trek.activity_id not in proposed_ids
    # Indoor alternative should be present
    assert any(not a.is_outdoor for a in resp.proposal.proposed_activities)


def test_scenario_c_budget_reduction_37500_to_32500(db_session: Session) -> None:
    trip = seed_kerala_demo(db_session)
    # Phase 1 baseline projected expenditure = 33,600 INR (3,360,000 minor)
    before = DigitalTwinService.get_snapshot(db_session, trip.id)
    assert before.budget_summary.projected_total_expenditure_minor == 3360000

    resp = MinimumChangeRecoveryEngine.recover(
        db_session,
        trip.id,
        RecoverRequest(
            event=DisruptionEventRequest(
                disruption_type=DisruptionType.BUDGET_REDUCTION,
                description="Reduce budget by INR 5,000 to INR 32,500",
                new_budget_minor=3250000,
                provenance=DataProvenance.SIMULATED,
            )
        ),
    )

    assert "110000" in resp.impact_report.summary  # 3,360,000 - 3,250,000 = 110,000 minor (INR 1,100) shortfall
    # Under strict reserve protection (INR 2,500) + fixed non-activity (INR 30,000) + locked Shikara (INR 2,000),
    # total unavoidable = INR 34,500 > INR 32,500, so solver must report INFEASIBLE rather than deleting expenses.
    assert resp.optimization_result.solver_status == SolverStatus.INFEASIBLE
    assert resp.proposal is None
    assert len(resp.optimization_result.infeasibility_diagnostics) >= 1
    assert len(resp.optimization_result.suggested_relaxations) >= 1


def test_scenario_d_deliberately_infeasible_trip(db_session: Session) -> None:
    trip = seed_kerala_demo(db_session)
    # Fixed non-activity costs alone (~30,000 INR) exceed INR 10,000 budget -> infeasible
    resp = MinimumChangeRecoveryEngine.recover(
        db_session,
        trip.id,
        RecoverRequest(
            event=DisruptionEventRequest(
                disruption_type=DisruptionType.BUDGET_REDUCTION,
                description="Impossible budget INR 10,000",
                new_budget_minor=1000000,
                provenance=DataProvenance.SIMULATED,
            )
        ),
    )
    assert resp.optimization_result.solver_status == SolverStatus.INFEASIBLE
    assert resp.proposal is None
    assert len(resp.optimization_result.infeasibility_diagnostics) >= 1


def test_scenario_e_stale_proposal_and_approval_flow(client: TestClient) -> None:
    demo = client.post("/api/v1/demo/kerala").json()
    trip_id = demo["trip"]["id"]

    # Create two proposals based on the same active version
    p1 = client.post(
        f"/api/v1/trips/{trip_id}/recover",
        json={
            "event": {
                "disruption_type": "transport_delay",
                "description": "Delay 6h",
                "delay_minutes": 360,
            }
        },
    ).json()["proposal"]
    p2 = client.post(
        f"/api/v1/trips/{trip_id}/recover",
        json={
            "event": {
                "disruption_type": "weather_disruption",
                "description": "Heavy rain on Day 1",
                "affected_day_index": 1,
                "confirmed_closure": True,
            }
        },
    ).json()["proposal"]
    assert p2 is not None

    # Approve p1 -> 200 OK
    app1 = client.post(f"/api/v1/trips/{trip_id}/proposals/{p1['id']}/approve")
    assert app1.status_code == 200
    assert app1.json()["version_number"] == 2

    # Approving p2 (stale) -> 409 Conflict
    app2 = client.post(f"/api/v1/trips/{trip_id}/proposals/{p2['id']}/approve")
    assert app2.status_code == 409
    assert app2.json()["error"]["code"] == "VERSION_CONFLICT"


def test_scenario_f_simulation_isolation(db_session: Session) -> None:
    trip = seed_kerala_demo(db_session)
    before = DigitalTwinService.get_snapshot(db_session, trip.id)

    sim1 = WhatIfSimulationEngine.simulate(
        db_session,
        trip.id,
        SimulateRequest(
            event=DisruptionEventRequest(
                disruption_type=DisruptionType.TRANSPORT_DELAY,
                description="Sim 6h delay",
                delay_minutes=360,
            )
        ),
    )
    sim2 = WhatIfSimulationEngine.simulate(
        db_session,
        trip.id,
        SimulateRequest(
            event=DisruptionEventRequest(
                disruption_type=DisruptionType.BUDGET_REDUCTION,
                description="Sim 5000 INR cut",
                new_budget_minor=3250000,
            )
        ),
    )

    assert sim1.active_state_modified is False
    assert sim2.active_state_modified is False

    after = DigitalTwinService.get_snapshot(db_session, trip.id)
    assert after.trip.active_version_id == before.trip.active_version_id
    assert after.trip.total_budget_minor == before.trip.total_budget_minor
    assert len(after.scheduled_activities) == len(before.scheduled_activities)


def test_scenario_g_minimum_change_preservation() -> None:
    # Deterministic 3-activity fixture where only a1 is cancelled; a2 & a3 must remain untouched
    c1 = CandidateActivity("a1", "A1", "nature", 9.96, 76.24, 480, 1200, 60, 0, "INR", True, False, 80, is_available=False)
    c2 = CandidateActivity("a2", "A2", "nature", 9.96, 76.24, 480, 1200, 60, 0, "INR", True, False, 80, is_available=True)
    c3 = CandidateActivity("a3", "A3", "nature", 9.96, 76.24, 480, 1200, 60, 0, "INR", True, False, 80, is_available=True)
    c4 = CandidateActivity("b1", "Backup", "culture", 9.96, 76.24, 480, 1200, 60, 0, "INR", False, False, 70, is_available=True)

    locs = [GeoLocation(c.activity_id, c.name, c.lat, c.lon) for c in [c1, c2, c3, c4]]
    prob = OptimizationProblem(
        duration_days=2,
        total_budget_minor=100000,
        fixed_non_activity_cost_minor=0,
        emergency_reserve_minor=0,
        candidates=[c1, c2, c3, c4],
        travel_matrix=TravelTimeMatrix(locs),
        original_assignments=[
            OriginalAssignment("a1", day_index=0, start_min=540),
            OriginalAssignment("a2", day_index=0, start_min=700),
            OriginalAssignment("a3", day_index=1, start_min=600),
        ],
    )
    res = CPSATItineraryOptimizer(OptimizerConfig(mode=OptimizationMode.MINIMUM_CHANGE_RECOVERY)).solve(prob)
    assert res.solver_status == SolverStatus.OPTIMAL
    by_id = {a.activity_id: a for a in res.scheduled_activities}
    assert "a1" not in by_id
    assert by_id["a2"].day_index == 0 and by_id["a2"].start_min == 700
    assert by_id["a3"].day_index == 1 and by_id["a3"].start_min == 600


def test_phase2_rest_endpoints_smoke(client: TestClient) -> None:
    demo = client.post("/api/v1/demo/kerala").json()
    trip_id = demo["trip"]["id"]

    assert client.post(f"/api/v1/trips/{trip_id}/optimize", json={"mode": "initial"}).status_code == 200
    assert client.post(f"/api/v1/trips/{trip_id}/validate").status_code == 200
    assert (
        client.post(
            f"/api/v1/trips/{trip_id}/disruptions/analyze",
            json={"disruption_type": "weather_disruption", "description": "Advisory rain", "confirmed_closure": False},
        ).status_code
        == 200
    )
    sim = client.post(
        f"/api/v1/trips/{trip_id}/simulate",
        json={"event": {"disruption_type": "budget_reduction", "description": "Cut 5k", "new_budget_minor": 3250000}},
    )
    assert sim.status_code == 200
    assert sim.json()["active_state_modified"] is False

    rec = client.post(
        f"/api/v1/trips/{trip_id}/recover",
        json={"event": {"disruption_type": "transport_delay", "description": "Delay 6h", "delay_minutes": 360}},
    )
    assert rec.status_code == 200
    prop_id = rec.json()["proposal"]["id"]

    assert client.get(f"/api/v1/trips/{trip_id}/proposals").status_code == 200
    assert client.get(f"/api/v1/trips/{trip_id}/proposals/{prop_id}").status_code == 200
    rej = client.post(f"/api/v1/trips/{trip_id}/proposals/{prop_id}/reject")
    assert rej.status_code == 200
    assert rej.json()["status"] == "rejected"

    # Additional coverage: list_trips, update_trip, and remaining disruption types
    assert len(client.get("/api/v1/trips").json()) >= 1
    assert client.patch(f"/api/v1/trips/{trip_id}", json={"num_travellers": 5}).status_code == 200
    for dtype, extra in [
        ("transport_cancellation", {}),
        ("venue_closure", {}),
        ("activity_overrun", {"affected_day_index": 0, "extra_duration_min": 60}),
        ("preference_change", {"new_interests": ["culture"]}),
    ]:
        r = client.post(
            f"/api/v1/trips/{trip_id}/disruptions/analyze",
            json={"disruption_type": dtype, "description": f"Test {dtype}", **extra},
        )
        assert r.status_code == 200
