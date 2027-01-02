"""Opt-in live verification of Nominatim destination resolution and Overpass POI discovery."""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.config import settings
from app.db.session import SessionLocal
from app.services.activity_discovery import ActivityDiscoveryService
from app.services.destination_resolver import DestinationResolver


def main() -> None:
    settings.enable_live_external_providers = True

    print("1. Live Nominatim resolution for 'Udaipur, India'...")
    res = DestinationResolver.resolve("Udaipur, India", limit=3)
    print(f"   status={res.status}, candidates={len(res.candidates)}")
    for c in res.candidates:
        print(f"   - {c.canonical_name} ({c.lat:.4f}, {c.lon:.4f}) [{c.provider}]")

    print("2. Live Nominatim ambiguous query for 'Springfield'...")
    amb = DestinationResolver.resolve("Springfield", limit=3)
    print(f"   status={amb.status}, candidates={len(amb.candidates)}")

    print("3. Live Overpass POI discovery for Udaipur...")
    with SessionLocal() as db:
        lat = res.candidates[0].lat if res.candidates else 24.5854
        lon = res.candidates[0].lon if res.candidates else 73.7125
        disc = ActivityDiscoveryService.discover(
            db,
            destination="Udaipur",
            lat=lat,
            lon=lon,
            interests=["history", "culture"],
            limit=10,
        )
        print(f"   data_source={disc.data_source}, count={len(disc.activities)}")
        for item in disc.activities[:5]:
            print(f"   - {item.name} ({item.category}, {item.cost_status}, {item.source})")


if __name__ == "__main__":
    main()
