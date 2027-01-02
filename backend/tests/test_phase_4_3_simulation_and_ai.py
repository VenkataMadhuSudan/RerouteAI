"""Phase 4.3 regression tests for simulation diagnostics, proposal lifecycle, and AI tool selection."""

from __future__ import annotations

from app.agent.prompts import SYSTEM_PROMPT
from app.agent.tool_registry import TOOL_REGISTRY, _tool_simulate_scenario, DisruptionArgs
from app.db.seed_demo import seed_kerala_demo
from app.schemas.optimization import DisruptionType
from app.services.digital_twin import DigitalTwinService


def test_simulate_endpoint_returns_revised_schedule_and_preserves_active_state(client, db_session):
    trip = seed_kerala_demo(db_session)
    snap_before = DigitalTwinService.get_snapshot(db_session, trip.id)
    transport_id = snap_before.transportation_bookings[0].id

    res = client.post(
        f"/api/v1/trips/{trip.id}/simulate",
        json={
            "event": {
                "disruption_type": "transport_delay",
                "target_id": transport_id,
                "delay_minutes": 360,
                "description": "Train delayed 6 hours",
            },
            "timeout_seconds": 5.0,
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["solver_status"] in {"OPTIMAL", "FEASIBLE"}
    assert body["active_state_modified"] is False
    assert len(body["scheduled_activities"]) > 0
    assert body["comparison"]["retention_percentage"] > 0

    snap_after = DigitalTwinService.get_snapshot(db_session, trip.id)
    assert snap_after.trip.active_version_id == snap_before.trip.active_version_id
    assert len(snap_after.scheduled_activities) == len(snap_before.scheduled_activities)


def test_budget_reduction_simulation_returns_exact_budget_diagnostics(client, db_session):
    trip = seed_kerala_demo(db_session)
    res = client.post(
        f"/api/v1/trips/{trip.id}/simulate",
        json={
            "event": {
                "disruption_type": "budget_reduction",
                "new_budget_minor": 3250000,
                "budget_reduction_minor": 500000,
                "description": "Reduce budget to 32,500 INR",
            },
            "timeout_seconds": 5.0,
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["solver_status"] == "INFEASIBLE"
    diag = body["budget_diagnostics"]
    assert diag is not None
    assert diag["requested_budget_minor"] == 3250000
    assert diag["current_projected_expenditure_minor"] == 3360000
    assert diag["projected_shortfall_minor"] == 110000
    assert diag["minimum_protected_funding_minor"] == 3450000
    assert diag["minimum_funding_shortfall_minor"] == 200000
    assert diag["is_proven_minimum"] is False


def test_list_simulations_and_decisions_endpoints(client, db_session):
    trip = seed_kerala_demo(db_session)
    snap = DigitalTwinService.get_snapshot(db_session, trip.id)

    client.post(
        f"/api/v1/trips/{trip.id}/simulate",
        json={
            "event": {
                "disruption_type": "weather_disruption",
                "affected_day_index": 1,
                "confirmed_closure": True,
                "description": "Simulated Day 2 heavy rain",
            }
        },
    )
    sims = client.get(f"/api/v1/trips/{trip.id}/simulations")
    assert sims.status_code == 200
    assert len(sims.json()) >= 1
    assert sims.json()[0]["scenario_type"] == "weather_disruption"

    decs = client.get(f"/api/v1/trips/{trip.id}/decisions")
    assert decs.status_code == 200
    assert isinstance(decs.json(), list)
    assert snap.trip.active_version_id is not None


def test_recover_approve_reject_duplicate_and_stale_409(client, db_session):
    trip = seed_kerala_demo(db_session)
    snap = DigitalTwinService.get_snapshot(db_session, trip.id)
    transport_id = snap.transportation_bookings[0].id
    v1_id = snap.trip.active_version_id

    # 1. Create two pending proposals against v1
    rec1 = client.post(
        f"/api/v1/trips/{trip.id}/recover",
        json={
            "event": {
                "disruption_type": "transport_delay",
                "target_id": transport_id,
                "delay_minutes": 360,
                "description": "6h delay",
            }
        },
    )
    assert rec1.status_code == 200
    prop1_id = rec1.json()["proposal"]["id"]

    rec2 = client.post(
        f"/api/v1/trips/{trip.id}/recover",
        json={
            "event": {
                "disruption_type": "weather_disruption",
                "affected_day_index": 1,
                "confirmed_closure": True,
                "description": "Day 2 rain",
            }
        },
    )
    assert rec2.status_code == 200
    prop2_id = rec2.json()["proposal"]["id"]

    # 2. Approve prop1 -> creates v2, v1 remains immutable
    app1 = client.post(f"/api/v1/trips/{trip.id}/proposals/{prop1_id}/approve")
    assert app1.status_code == 200
    v2 = app1.json()
    assert v2["version_number"] == 2
    assert v2["id"] != v1_id

    # 3. Duplicate approval of prop1 -> 409 Conflict
    dup = client.post(f"/api/v1/trips/{trip.id}/proposals/{prop1_id}/approve")
    assert dup.status_code == 409

    # 4. Stale approval of prop2 (still based on v1) -> 409 Conflict
    stale = client.post(f"/api/v1/trips/{trip.id}/proposals/{prop2_id}/approve")
    assert stale.status_code == 409

    # 5. Reject a fresh proposal -> status rejected, active version stays v2
    rec3 = client.post(
        f"/api/v1/trips/{trip.id}/recover",
        json={
            "event": {
                "disruption_type": "weather_disruption",
                "affected_day_index": 1,
                "confirmed_closure": True,
                "description": "Day 2 rain fresh",
            }
        },
    )
    prop3_id = rec3.json()["proposal"]["id"]
    rej = client.post(f"/api/v1/trips/{trip.id}/proposals/{prop3_id}/reject")
    assert rej.status_code == 200
    assert rej.json()["status"] == "rejected"

    versions = client.get(f"/api/v1/trips/{trip.id}/versions").json()
    assert len(versions) == 2


def test_ai_prompt_and_simulate_tool_diagnostics(db_session):
    assert "simulate_scenario" in SYSTEM_PROMPT
    assert "What happens if" in TOOL_REGISTRY["simulate_scenario"].description

    trip = seed_kerala_demo(db_session)
    out = _tool_simulate_scenario(
        db_session,
        trip.id,
        DisruptionArgs(
            disruption_type=DisruptionType.BUDGET_REDUCTION,
            new_budget_minor=3250000,
            budget_reduction_minor=500000,
            description="Can we reduce budget to 32500?",
        ),
    )
    assert out["solver_status"] == "INFEASIBLE"
    assert out["active_state_modified"] is False
    assert out["budget_diagnostics"]["projected_shortfall_minor"] == 110000
    assert out["budget_diagnostics"]["minimum_funding_shortfall_minor"] == 200000


def test_delete_trip_protects_demo_and_removes_non_demo_trip(client, db_session):
    demo = seed_kerala_demo(db_session)
    # Canonical demo trip is protected (409 Conflict)
    del_demo = client.delete(f"/api/v1/trips/{demo.id}")
    assert del_demo.status_code == 409

    # Create a disposable non-demo trip, rename it, then delete it
    created = client.post(
        "/api/v1/trips",
        json={
            "title": "Temp Trip",
            "origin": "Hyderabad",
            "destination": "Kerala",
            "start_date": "2027-04-10",
            "end_date": "2027-04-12",
            "num_travellers": 2,
            "total_budget_minor": 1500000,
            "currency": "INR",
            "preferences": {
                "transport_preference": "train",
                "accommodation_tier": "budget",
                "interests": ["nature"],
                "pace": "moderate",
            },
        },
    )
    assert created.status_code == 201
    tid = created.json()["id"]

    renamed = client.patch(f"/api/v1/trips/{tid}", json={"title": "Renamed Trip"})
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "Renamed Trip"

    deleted = client.delete(f"/api/v1/trips/{tid}")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True

    get_after = client.get(f"/api/v1/trips/{tid}")
    assert get_after.status_code == 404
