"""Deterministic, idempotent Kerala 5-day demonstration dataset seeder.

All prices, train timings, opening hours, and bookings are illustrative
curated/estimated/simulated demonstration data, never live verified bookings.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    Activity,
    Booking,
    DecisionLog,
    Expense,
    RiskAssessment,
    Trip,
    TripPreferences,
)
from app.db.session import SessionLocal, init_db
from app.schemas.common import DataProvenance
from app.schemas.versioning import CreateVersionRequest, ScheduledActivitySchema
from app.services.versioning import VersioningService

KERALA_DEMO_KEY = "kerala-5day-hyd-demo-v1"


def _utc(year: int, month: int, day: int, hour: int, minute: int) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)


CURATED_KERALA_ACTIVITIES = [
    {
        "slug": "fort-kochi-heritage-walk",
        "name": "Fort Kochi & Chinese Fishing Nets Walk",
        "destination": "Kerala",
        "area": "Fort Kochi",
        "category": "culture",
        "description": "Coastal heritage walk covering Chinese Fishing Nets and Vasco da Gama Square.",
        "lat": 9.9658,
        "lon": 76.2421,
        "open_min": 420,
        "close_min": 1140,
        "duration_min": 120,
        "cost_per_person_minor": 0,
        "is_outdoor": True,
        "weather_sensitive": True,
        "is_backup_candidate": False,
    },
    {
        "slug": "mattancherry-palace-museum",
        "name": "Mattancherry Dutch Palace & Museum",
        "destination": "Kerala",
        "area": "Mattancherry, Kochi",
        "category": "culture",
        "description": "Indoor heritage museum with Kerala murals and royal artifacts.",
        "lat": 9.9579,
        "lon": 76.2593,
        "open_min": 600,
        "close_min": 1020,
        "duration_min": 90,
        "cost_per_person_minor": 5000,  # INR 50
        "is_outdoor": False,
        "weather_sensitive": False,
        "is_backup_candidate": True,
    },
    {
        "slug": "kerala-kathakali-centre",
        "name": "Kerala Kathakali Centre Evening Show",
        "destination": "Kerala",
        "area": "Fort Kochi",
        "category": "culture",
        "description": "Indoor traditional Kathakali classical dance-drama performance.",
        "lat": 9.9642,
        "lon": 76.2414,
        "open_min": 1020,
        "close_min": 1230,
        "duration_min": 90,
        "cost_per_person_minor": 35000,  # INR 350
        "is_outdoor": False,
        "weather_sensitive": False,
        "is_backup_candidate": True,
    },
    {
        "slug": "munnar-tea-gardens-trek",
        "name": "Munnar Tea Plantation & Eravikulam Trail",
        "destination": "Kerala",
        "area": "Munnar",
        "category": "nature",
        "description": "Guided moderate nature trek through high-altitude tea estates.",
        "lat": 10.0889,
        "lon": 77.0595,
        "open_min": 480,
        "close_min": 990,
        "duration_min": 180,
        "cost_per_person_minor": 20000,  # INR 200
        "is_outdoor": True,
        "weather_sensitive": True,
        "is_backup_candidate": False,
    },
    {
        "slug": "munnar-tea-museum",
        "name": "Kannan Devan Tea Museum (Indoor)",
        "destination": "Kerala",
        "area": "Munnar",
        "category": "culture",
        "description": "Indoor tea processing heritage tour and tasting.",
        "lat": 10.0956,
        "lon": 77.0695,
        "open_min": 540,
        "close_min": 1020,
        "duration_min": 90,
        "cost_per_person_minor": 15000,  # INR 150
        "is_outdoor": False,
        "weather_sensitive": False,
        "is_backup_candidate": True,
    },
    {
        "slug": "mattupetty-dam-boating",
        "name": "Mattupetty Dam & Echo Point",
        "destination": "Kerala",
        "area": "Munnar",
        "category": "moderate_adventure",
        "description": "Scenic reservoir viewpoint and group pedal boating.",
        "lat": 10.1066,
        "lon": 77.1238,
        "open_min": 540,
        "close_min": 1020,
        "duration_min": 120,
        "cost_per_person_minor": 12000,  # INR 120
        "is_outdoor": True,
        "weather_sensitive": True,
        "is_backup_candidate": False,
    },
    {
        "slug": "alleppey-shikara-backwaters",
        "name": "Alleppey Backwater Shikara Cruise",
        "destination": "Kerala",
        "area": "Alappuzha",
        "category": "nature",
        "description": "Covered group shikara boat ride through Kuttanad canals.",
        "lat": 9.4981,
        "lon": 76.3388,
        "open_min": 480,
        "close_min": 1080,
        "duration_min": 180,
        "cost_per_person_minor": 40000,  # INR 400
        "is_outdoor": True,
        "weather_sensitive": True,
        "is_backup_candidate": False,
    },
    {
        "slug": "marari-beach-sunset",
        "name": "Marari Beach Coastal Evening",
        "destination": "Kerala",
        "area": "Alappuzha",
        "category": "beaches",
        "description": "Unspoiled sandy beach relaxation and sunset walk.",
        "lat": 9.6003,
        "lon": 76.2983,
        "open_min": 360,
        "close_min": 1170,
        "duration_min": 120,
        "cost_per_person_minor": 0,
        "is_outdoor": True,
        "weather_sensitive": True,
        "is_backup_candidate": False,
    },
    {
        "slug": "varkala-cliff-beach",
        "name": "Varkala Cliff & Papanasam Beach",
        "destination": "Kerala",
        "area": "Varkala",
        "category": "beaches",
        "description": "Dramatic red laterite cliff promenade overlooking the Arabian Sea.",
        "lat": 8.7379,
        "lon": 76.7163,
        "open_min": 360,
        "close_min": 1200,
        "duration_min": 150,
        "cost_per_person_minor": 0,
        "is_outdoor": True,
        "weather_sensitive": True,
        "is_backup_candidate": False,
    },
    {
        "slug": "coir-craft-museum-alleppey",
        "name": "International Coir Museum (Indoor)",
        "destination": "Kerala",
        "area": "Alappuzha",
        "category": "culture",
        "description": "Indoor museum showcasing traditional Kerala coir craftsmanship.",
        "lat": 9.5416,
        "lon": 76.3312,
        "open_min": 570,
        "close_min": 1020,
        "duration_min": 75,
        "cost_per_person_minor": 4000,  # INR 40
        "is_outdoor": False,
        "weather_sensitive": False,
        "is_backup_candidate": True,
    },
    {
        "slug": "kochi-indo-portuguese-museum",
        "name": "Indo-Portuguese Museum (Indoor)",
        "destination": "Kerala",
        "area": "Fort Kochi",
        "category": "culture",
        "description": "Compact indoor heritage gallery in Fort Kochi.",
        "lat": 9.9631,
        "lon": 76.2428,
        "open_min": 570,
        "close_min": 1020,
        "duration_min": 60,
        "cost_per_person_minor": 2500,  # INR 25
        "is_outdoor": False,
        "weather_sensitive": False,
        "is_backup_candidate": True,
    },
    {
        "slug": "jew-town-spice-market-kochi",
        "name": "Jew Town & Spice Market Covered Walk",
        "destination": "Kerala",
        "area": "Mattancherry, Kochi",
        "category": "culture",
        "description": "Covered arcade spice and antique market walk.",
        "lat": 9.9571,
        "lon": 76.2598,
        "open_min": 600,
        "close_min": 1140,
        "duration_min": 75,
        "cost_per_person_minor": 0,
        "is_outdoor": False,
        "weather_sensitive": False,
        "is_backup_candidate": True,
    },
    {
        "slug": "marine-drive-kochi-promenade",
        "name": "Marine Drive Kochi Waterfront Walk",
        "destination": "Kerala",
        "area": "Ernakulam",
        "category": "beaches",
        "description": "Free scenic waterfront promenade near Ernakulam Junction.",
        "lat": 9.9772,
        "lon": 76.2773,
        "open_min": 360,
        "close_min": 1260,
        "duration_min": 60,
        "cost_per_person_minor": 0,
        "is_outdoor": True,
        "weather_sensitive": True,
        "is_backup_candidate": False,
    },
    {
        "slug": "munnar-blossom-park",
        "name": "Blossom Hydel Park",
        "destination": "Kerala",
        "area": "Munnar",
        "category": "nature",
        "description": "Low-cost riverside botanical park near Munnar town.",
        "lat": 10.0725,
        "lon": 77.0581,
        "open_min": 540,
        "close_min": 1080,
        "duration_min": 90,
        "cost_per_person_minor": 3000,  # INR 30
        "is_outdoor": True,
        "weather_sensitive": True,
        "is_backup_candidate": False,
    },
    {
        "slug": "munnar-spice-ayurveda-centre",
        "name": "Munnar Spice & Ayurveda Discovery Centre (Indoor)",
        "destination": "Kerala",
        "area": "Munnar",
        "category": "culture",
        "description": "Indoor spice processing and traditional Ayurveda demonstration.",
        "lat": 10.0812,
        "lon": 77.0621,
        "open_min": 540,
        "close_min": 1140,
        "duration_min": 60,
        "cost_per_person_minor": 10000,  # INR 100
        "is_outdoor": False,
        "weather_sensitive": False,
        "is_backup_candidate": True,
    },
    {
        "slug": "munnar-echo-point-zipline",
        "name": "Munnar Valley Zipline & Ridge Adventure",
        "destination": "Kerala",
        "area": "Munnar",
        "category": "moderate_adventure",
        "description": "Guided moderate adventure zipline overlooking tea valleys.",
        "lat": 10.1235,
        "lon": 77.1522,
        "open_min": 540,
        "close_min": 1020,
        "duration_min": 90,
        "cost_per_person_minor": 30000,  # INR 300
        "is_outdoor": True,
        "weather_sensitive": True,
        "is_backup_candidate": False,
    },
    {
        "slug": "alleppey-lighthouse-visit",
        "name": "Alappuzha Lighthouse & Coastal Museum",
        "destination": "Kerala",
        "area": "Alappuzha",
        "category": "culture",
        "description": "Historic coastal lighthouse with indoor maritime exhibits.",
        "lat": 9.4904,
        "lon": 76.3193,
        "open_min": 540,
        "close_min": 1020,
        "duration_min": 45,
        "cost_per_person_minor": 2000,  # INR 20
        "is_outdoor": False,
        "weather_sensitive": False,
        "is_backup_candidate": True,
    },
    {
        "slug": "alleppey-beach-walk",
        "name": "Alappuzha Beach Sunset Promenade",
        "destination": "Kerala",
        "area": "Alappuzha",
        "category": "beaches",
        "description": "Free public beach and historic pier walk.",
        "lat": 9.4927,
        "lon": 76.3175,
        "open_min": 360,
        "close_min": 1200,
        "duration_min": 90,
        "cost_per_person_minor": 0,
        "is_outdoor": True,
        "weather_sensitive": True,
        "is_backup_candidate": False,
    },
    {
        "slug": "alleppey-kayak-paddle",
        "name": "Kuttanad Backwater Kayak Tour",
        "destination": "Kerala",
        "area": "Alappuzha",
        "category": "moderate_adventure",
        "description": "Guided morning kayaking through narrow village canals.",
        "lat": 9.4865,
        "lon": 76.3482,
        "open_min": 420,
        "close_min": 960,
        "duration_min": 120,
        "cost_per_person_minor": 35000,  # INR 350
        "is_outdoor": True,
        "weather_sensitive": True,
        "is_backup_candidate": False,
    },
    {
        "slug": "kalaripayattu-martial-arts-show",
        "name": "Kalaripayattu Traditional Martial Arts Arena (Indoor)",
        "destination": "Kerala",
        "area": "Fort Kochi",
        "category": "culture",
        "description": "Covered indoor arena showcasing Kerala's ancient martial art.",
        "lat": 9.9618,
        "lon": 76.2452,
        "open_min": 960,
        "close_min": 1200,
        "duration_min": 60,
        "cost_per_person_minor": 20000,  # INR 200
        "is_outdoor": False,
        "weather_sensitive": False,
        "is_backup_candidate": True,
    },
    {
        "slug": "cherai-beach-day-excursion",
        "name": "Cherai Beach & Lagoon Walk",
        "destination": "Kerala",
        "area": "Kochi North",
        "category": "beaches",
        "description": "Clean golden beach flanked by backwater lagoons.",
        "lat": 10.1416,
        "lon": 76.1783,
        "open_min": 360,
        "close_min": 1170,
        "duration_min": 150,
        "cost_per_person_minor": 0,
        "is_outdoor": True,
        "weather_sensitive": True,
        "is_backup_candidate": False,
    },
    {
        "slug": "hill-palace-museum-tripunithura",
        "name": "Hill Palace Archaeological Museum (Indoor)",
        "destination": "Kerala",
        "area": "Ernakulam",
        "category": "culture",
        "description": "Large indoor heritage palace complex near Ernakulam.",
        "lat": 9.9526,
        "lon": 76.3639,
        "open_min": 570,
        "close_min": 1020,
        "duration_min": 120,
        "cost_per_person_minor": 5000,  # INR 50
        "is_outdoor": False,
        "weather_sensitive": False,
        "is_backup_candidate": True,
    },
]


def seed_activity_catalog(db: Session) -> dict[str, Activity]:
    """Idempotently seed curated Kerala activities into the destination-independent catalog."""
    by_slug: dict[str, Activity] = {}
    for item in CURATED_KERALA_ACTIVITIES:
        existing = db.execute(select(Activity).where(Activity.slug == item["slug"])).scalar_one_or_none()
        if existing is None:
            existing = Activity(**item, currency="INR", provenance=DataProvenance.CURATED.value)
            db.add(existing)
            db.flush()
        by_slug[item["slug"]] = existing
    db.commit()
    return by_slug


def seed_kerala_demo(db: Session, *, reset: bool = False) -> Trip:
    """Idempotently seed the 5-day Hyderabad -> Kerala demonstration trip (5 travellers, INR 37,500)."""
    catalog = seed_activity_catalog(db)

    existing_trip = db.execute(select(Trip).where(Trip.demo_key == KERALA_DEMO_KEY)).scalar_one_or_none()
    if existing_trip is not None:
        if not reset:
            return existing_trip
        db.delete(existing_trip)
        db.commit()

    trip = Trip(
        title="Kerala 5-Day Group Escape (Demo)",
        origin="Hyderabad",
        destination="Kerala",
        start_date=date(2027, 2, 10),
        end_date=date(2027, 2, 14),
        num_travellers=5,
        total_budget_minor=3750000,  # INR 37,500.00
        currency="INR",
        is_demo=True,
        demo_key=KERALA_DEMO_KEY,
        provenance=DataProvenance.CURATED.value,
    )
    db.add(trip)
    db.flush()

    db.add(
        TripPreferences(
            trip_id=trip.id,
            transport_preference="train",
            accommodation_tier="budget",
            interests=["nature", "beaches", "moderate_adventure"],
            pace="moderate",
        )
    )

    # Fixed & flexible illustrative bookings (all clearly marked estimated/curated)
    train_in = Booking(
        trip_id=trip.id,
        booking_type="transport",
        title="Sabari Express (Hyderabad -> Ernakulam Jn)",
        provider_ref="DEMO-TRAIN-17230",
        origin="Hyderabad",
        destination="Ernakulam",
        start_at=_utc(2027, 2, 9, 12, 20),
        end_at=_utc(2027, 2, 10, 8, 30),
        lat=9.9816,
        lon=76.2999,
        cost_minor=600000,  # INR 6,000 for 5 sleeper tickets
        currency="INR",
        is_locked=True,
        is_refundable=False,
        status="booked",
        provenance=DataProvenance.ESTIMATED.value,
    )
    train_out = Booking(
        trip_id=trip.id,
        booking_type="transport",
        title="Sabari Express Return (Ernakulam Jn -> Hyderabad)",
        provider_ref="DEMO-TRAIN-17229",
        origin="Ernakulam",
        destination="Hyderabad",
        start_at=_utc(2027, 2, 14, 18, 30),
        end_at=_utc(2027, 2, 15, 14, 0),
        lat=9.9816,
        lon=76.2999,
        cost_minor=600000,  # INR 6,000
        currency="INR",
        is_locked=True,
        is_refundable=False,
        status="booked",
        provenance=DataProvenance.ESTIMATED.value,
    )
    stay_kochi = Booking(
        trip_id=trip.id,
        booking_type="accommodation",
        title="Fort Kochi Budget Hostel & Homestay (2 Nights)",
        provider_ref="DEMO-STAY-KOC",
        destination="Fort Kochi",
        start_at=_utc(2027, 2, 10, 12, 0),
        end_at=_utc(2027, 2, 12, 10, 0),
        lat=9.9650,
        lon=76.2425,
        cost_minor=500000,  # INR 5,000
        currency="INR",
        is_locked=True,
        is_refundable=True,
        status="booked",
        provenance=DataProvenance.ESTIMATED.value,
    )
    stay_alleppey = Booking(
        trip_id=trip.id,
        booking_type="accommodation",
        title="Alleppey Backwater Budget Guesthouse (2 Nights)",
        provider_ref="DEMO-STAY-ALL",
        destination="Alappuzha",
        start_at=_utc(2027, 2, 12, 12, 0),
        end_at=_utc(2027, 2, 14, 10, 0),
        lat=9.4981,
        lon=76.3388,
        cost_minor=500000,  # INR 5,000
        currency="INR",
        is_locked=False,
        is_refundable=True,
        status="planned",
        provenance=DataProvenance.ESTIMATED.value,
    )
    db.add_all([train_in, train_out, stay_kochi, stay_alleppey])
    db.flush()

    # Exact budget ledger (Total = 33,350 INR committed/estimated + 2,500 INR emergency reserve)
    expenses = [
        Expense(
            trip_id=trip.id,
            booking_id=train_in.id,
            category="transport",
            description="Inbound train (5 travellers)",
            day_index=0,
            amount_minor=600000,
            currency="INR",
            status="committed",
            is_non_refundable=True,
            provenance=DataProvenance.ESTIMATED.value,
        ),
        Expense(
            trip_id=trip.id,
            booking_id=train_out.id,
            category="transport",
            description="Return train (5 travellers)",
            day_index=4,
            amount_minor=600000,
            currency="INR",
            status="committed",
            is_non_refundable=True,
            provenance=DataProvenance.ESTIMATED.value,
        ),
        Expense(
            trip_id=trip.id,
            category="transport",
            description="Local buses & Kochi-Munnar-Alleppey transfers",
            day_index=1,
            amount_minor=350000,  # INR 3,500
            currency="INR",
            status="estimated",
            provenance=DataProvenance.ESTIMATED.value,
        ),
        Expense(
            trip_id=trip.id,
            booking_id=stay_kochi.id,
            category="accommodation",
            description="Fort Kochi stay (2 nights, 5 guests)",
            day_index=0,
            amount_minor=500000,
            currency="INR",
            status="committed",
            provenance=DataProvenance.ESTIMATED.value,
        ),
        Expense(
            trip_id=trip.id,
            booking_id=stay_alleppey.id,
            category="accommodation",
            description="Alleppey stay (2 nights, 5 guests)",
            day_index=2,
            amount_minor=500000,
            currency="INR",
            status="estimated",
            provenance=DataProvenance.ESTIMATED.value,
        ),
        Expense(
            trip_id=trip.id,
            category="food",
            description="Group meals estimate (5 days)",
            day_index=0,
            amount_minor=450000,  # INR 4,500
            currency="INR",
            status="estimated",
            provenance=DataProvenance.ESTIMATED.value,
        ),
        Expense(
            trip_id=trip.id,
            category="activity",
            description="Munnar tea trail & Mattupetty boating (5 travellers)",
            day_index=1,
            amount_minor=160000,  # INR 1,600
            currency="INR",
            status="estimated",
            provenance=DataProvenance.CURATED.value,
        ),
        Expense(
            trip_id=trip.id,
            category="activity",
            description="Alleppey Shikara cruise (5 travellers)",
            day_index=2,
            amount_minor=200000,  # INR 2,000
            currency="INR",
            status="estimated",
            provenance=DataProvenance.CURATED.value,
        ),
        Expense(
            trip_id=trip.id,
            category="emergency_reserve",
            description="Contingency emergency buffer (excluded from expenditure)",
            amount_minor=250000,  # INR 2,500
            currency="INR",
            status="estimated",
            provenance=DataProvenance.ESTIMATED.value,
        ),
    ]
    db.add_all(expenses)

    db.add(
        RiskAssessment(
            trip_id=trip.id,
            risk_type="weather_exposure",
            severity="medium",
            description="Day 2 Munnar trek and Day 3 Shikara cruise are outdoor weather-sensitive activities.",
            mitigation="Indoor backup candidates (Tea Museum, Coir Museum, Kathakali Centre) are pre-linked.",
            provenance=DataProvenance.CURATED.value,
        )
    )

    db.add(
        DecisionLog(
            trip_id=trip.id,
            trigger="demo_seed_initialization",
            input_data={"demo_key": KERALA_DEMO_KEY, "num_travellers": 5, "budget_minor": 3750000},
            tools_executed=["seed_kerala_demo"],
            affected_activities=[],
            proposed_changes={"version_number": 1},
            constraint_validation={"status": "baseline_curated"},
            cost_delta_minor=0,
            source_provenance=[DataProvenance.CURATED.value, DataProvenance.ESTIMATED.value],
            approval_status="approved",
        )
    )
    db.commit()

    # Create immutable initial Version 1 itinerary
    def _act_item(slug: str, day: int, start: int, travel: int, locked: bool = False) -> ScheduledActivitySchema:
        act = catalog[slug]
        return ScheduledActivitySchema(
            activity_id=act.id,
            name=act.name,
            category=act.category,
            day_index=day,
            start_min=start,
            end_min=start + act.duration_min,
            duration_min=act.duration_min,
            travel_time_from_prev_min=travel,
            cost_total_minor=act.cost_per_person_minor * 5,
            currency="INR",
            lat=act.lat,
            lon=act.lon,
            is_locked=locked,
            is_outdoor=act.is_outdoor,
            status="scheduled",
            provenance=DataProvenance.CURATED,
        )

    initial_schedule = [
        _act_item("fort-kochi-heritage-walk", day=0, start=600, travel=35),
        _act_item("mattancherry-palace-museum", day=0, start=810, travel=20),
        _act_item("kalaripayattu-martial-arts-show", day=0, start=960, travel=20),
        _act_item("munnar-tea-gardens-trek", day=1, start=540, travel=180),
        _act_item("mattupetty-dam-boating", day=1, start=810, travel=30),
        _act_item("alleppey-shikara-backwaters", day=2, start=600, travel=150, locked=True),
        _act_item("marari-beach-sunset", day=2, start=960, travel=25),
        _act_item("varkala-cliff-beach", day=3, start=600, travel=160),
    ]

    VersioningService.create_and_activate_version(
        db,
        trip,
        CreateVersionRequest(
            base_version_id=None,
            creation_reason="Initial Kerala 5-day demonstration itinerary",
            scheduled_activities=initial_schedule,
            constraint_snapshot={"total_budget_minor": 3750000, "num_travellers": 5},
            validation_status="baseline_curated",
            provenance=DataProvenance.CURATED,
        ),
    )

    return trip


if __name__ == "__main__":
    import sys

    init_db()
    do_reset = "--reset" in sys.argv
    with SessionLocal() as session:
        seeded = seed_kerala_demo(session, reset=do_reset)
        print(f"Seeded demo trip: {seeded.id} ({seeded.title})")
