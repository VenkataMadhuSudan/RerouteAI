"""Phase 5.2 regression and integration tests for multi-destination discovery, bookings, backups, and continuity."""

from __future__ import annotations

from unittest.mock import patch

from app.agent.tool_registry import (
    EmptyArgs,
    GetActivityAlternativesArgs,
    ResolveDestinationArgs,
    TOOL_REGISTRY,
    _tool_get_activity_alternatives,
    _tool_get_booking_summary,
    _tool_resolve_destination,
    get_llm_tool_declarations,
)
from app.core.validator import ConstraintValidator, ValidationContext
from app.db.seed_demo import seed_kerala_demo
from app.providers.gemini_provider import GeminiProvider
from app.schemas.common import DataProvenance
from app.schemas.versioning import ScheduledActivitySchema


def test_destination_resolve_curated_and_ambiguous_nominatim(client):
    # Curated destination resolves immediately without external call
    r1 = client.get("/api/v1/destinations/resolve?query=Goa")
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["status"] == "resolved"
    assert d1["candidates"][0]["canonical_name"] == "Goa"

    # Ambiguous Nominatim response returns multiple candidates
    fake_nom = [
        {
            "place_id": 101,
            "name": "Springfield",
            "display_name": "Springfield, Illinois, USA",
            "lat": "39.7817",
            "lon": "-89.6501",
            "address": {"city": "Springfield", "state": "Illinois", "country": "United States"},
        },
        {
            "place_id": 102,
            "name": "Springfield",
            "display_name": "Springfield, Missouri, USA",
            "lat": "37.2090",
            "lon": "-93.2923",
            "address": {"city": "Springfield", "state": "Missouri", "country": "United States"},
        },
    ]
    with patch("app.services.destination_resolver.settings.enable_live_external_providers", True):
        with patch("app.services.destination_resolver.httpx.Client") as mock_client:
            mock_resp = mock_client.return_value.__enter__.return_value.get.return_value
            mock_resp.status_code = 200
            mock_resp.json.return_value = fake_nom
            r2 = client.get("/api/v1/destinations/resolve?query=Springfield")
            assert r2.status_code == 200
            d2 = r2.json()
            assert d2["status"] == "ambiguous"
            assert len(d2["candidates"]) == 2


def test_multi_destination_discovery_curated_and_overpass_dedup(client):
    # Curated Goa, Jaipur, Hyderabad
    for dest in ("Goa", "Jaipur", "Hyderabad"):
        resp = client.post("/api/v1/destinations/discover", json={"destination": dest, "limit": 10})
        assert resp.status_code == 200
        data = resp.json()
        assert data["destination"] == dest
        assert len(data["activities"]) >= 5

    # Overpass POI deduplication + unknown_cost vs verified_free
    elements = [
        {
            "type": "node",
            "id": 1,
            "lat": 35.7148,
            "lon": 139.7967,
            "tags": {"name": "Senso-ji Temple", "tourism": "attraction", "fee": "no"},
        },
        {
            "type": "way",
            "id": 2,
            "center": {"lat": 35.7149, "lon": 139.7968},
            "tags": {"name": "Senso-ji Temple", "tourism": "attraction", "fee": "no"},
        },
        {
            "type": "node",
            "id": 3,
            "lat": 35.7188,
            "lon": 139.7765,
            "tags": {"name": "Tokyo National Museum", "tourism": "museum", "fee": "yes"},
        },
    ]
    with patch("app.services.activity_discovery.OverpassProvider.search_pois", return_value=(elements, False, None)):
        resp = client.post(
            "/api/v1/destinations/discover",
            json={"destination": "Tokyo", "lat": 35.7148, "lon": 139.7967, "interests": ["culture"]},
        )
        assert resp.status_code == 200
        items = resp.json()["activities"]
        # Duplicate Senso-ji Temple collapsed to 1
        assert len(items) == 2
        by_name = {i["name"]: i for i in items}
        assert by_name["Senso-ji Temple"]["cost_status"] == "verified_free"
        assert by_name["Tokyo National Museum"]["cost_status"] == "unknown_cost"


def test_booking_crud_expense_sync_and_custom_activity_optimization(client):
    # Create a custom Goa trip
    create_resp = client.post(
        "/api/v1/trips",
        json={
            "title": "Goa Custom Test",
            "origin": "Hyderabad",
            "destination": "Goa",
            "start_date": "2027-03-10",
            "end_date": "2027-03-12",
            "num_travellers": 2,
            "total_budget_minor": 2000000,  # INR 20,000
            "currency": "INR",
            "preferences": {"interests": ["beaches", "history"], "pace": "moderate"},
        },
    )
    assert create_resp.status_code == 201
    trip_id = create_resp.json()["id"]

    # Add paid transport booking (INR 4,000)
    b1 = client.post(
        f"/api/v1/trips/{trip_id}/bookings",
        json={
            "booking_type": "transport",
            "title": "IndiGo 6E-210",
            "origin": "Hyderabad",
            "destination": "Goa",
            "start_at": "2027-03-10T06:00:00Z",
            "end_at": "2027-03-10T07:30:00Z",
            "cost_minor": 400000,
            "currency": "INR",
            "is_locked": True,
            "status": "booked",
            "payment_status": "paid",
        },
    )
    assert b1.status_code == 201
    booking_id = b1.json()["booking"]["id"]

    # Add custom locked activity (INR 1,000)
    b2 = client.post(
        f"/api/v1/trips/{trip_id}/bookings",
        json={
            "booking_type": "activity",
            "title": "Private Sunset Kayak",
            "destination": "Palolem",
            "start_at": "2027-03-11T16:00:00Z",
            "end_at": "2027-03-11T17:30:00Z",
            "lat": 15.01,
            "lon": 74.023,
            "cost_minor": 100000,
            "currency": "INR",
            "is_locked": True,
            "status": "booked",
            "payment_status": "paid",
            "category": "moderate_adventure",
            "duration_min": 90,
            "is_outdoor": True,
        },
    )
    assert b2.status_code == 201

    # Verify non-duplicating budget accounting
    twin = client.get(f"/api/v1/trips/{trip_id}/digital-twin").json()
    assert len(twin["transportation_bookings"]) == 1
    assert len(twin["activity_bookings"]) == 1
    assert twin["budget_summary"]["actual_expenditure_minor"] == 500000

    # Update transport cost to INR 5,000 -> no duplicate expense
    upd = client.patch(
        f"/api/v1/trips/{trip_id}/bookings/{booking_id}",
        json={"cost_minor": 500000},
    )
    assert upd.status_code == 200
    twin2 = client.get(f"/api/v1/trips/{trip_id}/digital-twin").json()
    assert twin2["budget_summary"]["actual_expenditure_minor"] == 600000

    # Delete transport booking -> expense removed cleanly
    dele = client.delete(f"/api/v1/trips/{trip_id}/bookings/{booking_id}")
    assert dele.status_code == 200
    twin3 = client.get(f"/api/v1/trips/{trip_id}/digital-twin").json()
    assert len(twin3["transportation_bookings"]) == 0
    assert twin3["budget_summary"]["actual_expenditure_minor"] == 100000


def test_backup_recommendations_and_cross_day_continuity(client, db_session):
    trip = seed_kerala_demo(db_session)
    res = client.get(f"/api/v1/trips/{trip.id}/backups")
    assert res.status_code == 200
    groups = res.json()
    assert len(groups) > 0
    for g in groups:
        assert len(g["alternatives"]) <= 3
        for alt in g["alternatives"]:
            assert alt["requires_validation_before_apply"] is True

    # Cross-day continuity warning when Day 0 ends in Kochi and Day 1 starts in Munnar (> 80 km)
    sched = [
        ScheduledActivitySchema(
            activity_id="a1",
            name="Fort Kochi",
            category="history",
            day_index=0,
            start_min=600,
            end_min=720,
            duration_min=120,
            cost_total_minor=0,
            currency="INR",
            lat=9.9658,
            lon=76.2421,
            provenance=DataProvenance.CURATED,
        ),
        ScheduledActivitySchema(
            activity_id="a2",
            name="Munnar Tea Hills",
            category="nature",
            day_index=1,
            start_min=600,
            end_min=720,
            duration_min=120,
            cost_total_minor=0,
            currency="INR",
            lat=10.0889,
            lon=77.0595,
            provenance=DataProvenance.CURATED,
        ),
    ]
    report = ConstraintValidator.validate(
        sched,
        ValidationContext(
            duration_days=2,
            total_budget_minor=1000000,
            fixed_non_activity_cost_minor=0,
        ),
    )
    assert report.is_valid is True
    assert any(v.rule == "cross_day_geographical_continuity" and v.severity == "warning" for v in report.violations)


def test_phase_5_2_ai_tools_and_gemini_schema_sanitization(db_session):
    decls = get_llm_tool_declarations()
    assert len(decls) == 18
    for d in decls:
        sanitized = GeminiProvider._sanitize_schema(d.parameters_schema)
        assert "$defs" not in str(sanitized)

    for tool_name in ("resolve_destination", "get_activity_alternatives", "get_booking_summary", "discover_activities"):
        assert tool_name in TOOL_REGISTRY

    trip = seed_kerala_demo(db_session)
    res_dest = _tool_resolve_destination(db_session, trip.id, ResolveDestinationArgs(query="Jaipur"))
    assert res_dest["status"] == "resolved"

    res_alt = _tool_get_activity_alternatives(db_session, trip.id, GetActivityAlternativesArgs())
    assert "groups" in res_alt

    res_bk = _tool_get_booking_summary(db_session, trip.id, EmptyArgs())
    assert len(res_bk["transportation_bookings"]) >= 1
