"""Tests for idempotent Kerala demo seeding and FastAPI REST endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Trip
from app.db.seed_demo import seed_kerala_demo


def test_kerala_demo_seed_idempotency_and_provenance(db_session: Session) -> None:
    t1 = seed_kerala_demo(db_session, reset=False)
    t2 = seed_kerala_demo(db_session, reset=False)

    assert t1.id == t2.id
    assert t1.num_travellers == 5
    assert t1.total_budget_minor == 3750000
    assert t1.currency == "INR"
    assert t1.is_demo is True
    assert t1.provenance == "curated"

    count = db_session.execute(select(func.count(Trip.id))).scalar_one()
    assert count == 1


def test_api_end_to_end_phase1_endpoints(client: TestClient) -> None:
    # Health
    health_res = client.get("/api/v1/health")
    assert health_res.status_code == 200
    assert health_res.json()["status"] == "ok"

    # Invalid trip creation -> 422
    bad_trip = client.post(
        "/api/v1/trips",
        json={
            "origin": "Hyderabad",
            "destination": "Kerala",
            "start_date": "2027-02-14",
            "end_date": "2027-02-10",
            "num_travellers": 0,
            "total_budget_minor": -100,
        },
    )
    assert bad_trip.status_code == 422
    assert bad_trip.json()["error"]["code"] == "VALIDATION_ERROR"

    # Valid trip creation -> 201
    created_res = client.post(
        "/api/v1/trips",
        json={
            "origin": "Hyderabad",
            "destination": "Kerala",
            "start_date": "2027-02-10",
            "end_date": "2027-02-14",
            "num_travellers": 5,
            "total_budget_minor": 3750000,
            "currency": "INR",
        },
    )
    assert created_res.status_code == 201
    trip_id = created_res.json()["id"]

    # Retrieve trip & Digital Twin
    assert client.get(f"/api/v1/trips/{trip_id}").status_code == 200
    twin_res = client.get(f"/api/v1/trips/{trip_id}/digital-twin")
    assert twin_res.status_code == 200
    assert twin_res.json()["trip"]["id"] == trip_id

    # Seed Kerala demo via endpoint
    demo_res = client.post("/api/v1/demo/kerala")
    assert demo_res.status_code == 201
    demo_data = demo_res.json()
    demo_id = demo_data["trip"]["id"]
    assert demo_data["trip"]["num_travellers"] == 5
    assert demo_data["trip"]["total_budget_minor"] == 3750000
    assert len(demo_data["scheduled_activities"]) == 8

    # Budget & Health & Versions endpoints
    assert client.get(f"/api/v1/trips/{demo_id}/budget").status_code == 200
    assert client.get(f"/api/v1/trips/{demo_id}/health").status_code == 200
    vers_res = client.get(f"/api/v1/trips/{demo_id}/versions")
    assert vers_res.status_code == 200
    assert len(vers_res.json()) == 1

    # Stale version creation via API -> 409
    stale_res = client.post(
        f"/api/v1/trips/{demo_id}/versions",
        json={
            "base_version_id": "wrong-version-id",
            "creation_reason": "Should conflict",
            "scheduled_activities": [],
        },
    )
    assert stale_res.status_code == 409
    assert stale_res.json()["error"]["code"] == "VERSION_CONFLICT"

    # Missing trip -> 404
    assert client.get("/api/v1/trips/missing-trip").status_code == 404
