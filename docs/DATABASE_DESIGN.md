# Database Design — Reroute AI

## 1. Persistence Strategy

- **Engine:** SQLite (`reroute.db`) via SQLAlchemy 2.0 ORM (`sqlite:///./data/reroute.db`).
- **Why SQLite:** Zero-setup on Windows, single-file portability for hackathon judging, ACID transactions for atomic itinerary versioning, and fast local reads (<5ms).
- **JSON Columns:** Structured nested fields (preferences, tool logs, validation results, diff payloads) use SQLite JSON columns validated by Pydantic schemas at the domain boundary.

---

## 2. Entity-Relationship Diagram

```mermaid
erDiagram
    TRIPS ||--o{ ITINERARY_VERSIONS : has
    TRIPS ||--o{ TRANSPORT_LEGS : includes
    TRIPS ||--o{ ACCOMMODATIONS : includes
    TRIPS ||--o{ DISRUPTIONS : experiences
    TRIPS ||--o{ DECISION_RECORDS : logs
    TRIPS ||--o{ PROPOSALS : receives
    ITINERARY_VERSIONS ||--o{ SCHEDULED_ACTIVITIES : contains
    ACTIVITIES_CATALOG ||--o{ SCHEDULED_ACTIVITIES : instantiates
    PROPOSALS ||--o| DECISION_RECORDS : backed_by

    TRIPS {
        string id PK
        string title
        string origin
        string destination
        date start_date
        date end_date
        int num_travellers
        int total_budget_inr
        int active_version_id FK
        json preferences
        boolean is_demo
        datetime created_at
    }

    ITINERARY_VERSIONS {
        int id PK
        string trip_id FK
        int version_number
        string parent_version_id
        string trigger_reason
        int total_cost_inr
        int remaining_budget_inr
        float health_score
        json health_breakdown
        boolean is_active
        datetime created_at
    }

    SCHEDULED_ACTIVITIES {
        string id PK
        int version_id FK
        string catalog_activity_id FK
        string name
        string category
        int day_index
        int start_min
        int end_min
        int duration_min
        int cost_total_inr
        int travel_time_from_prev_min
        float lat
        float lon
        boolean is_locked
        boolean is_outdoor
        string status
        string provenance
    }

    TRANSPORT_LEGS {
        string id PK
        string trip_id FK
        string mode
        string carrier_ref
        string origin
        string destination
        datetime scheduled_departure
        datetime scheduled_arrival
        int delay_minutes
        int cost_total_inr
        boolean is_locked
        string provenance
    }

    ACCOMMODATIONS {
        string id PK
        string trip_id FK
        string name
        string area
        float lat
        float lon
        date check_in
        date check_out
        int cost_total_inr
        boolean is_locked
        string provenance
    }

    DISRUPTIONS {
        string id PK
        string trip_id FK
        string disruption_type
        json payload
        string severity
        string status
        datetime detected_at
    }

    PROPOSALS {
        string id PK
        string trip_id FK
        int base_version_id FK
        string trigger_type
        string summary
        json proposed_items_json
        json diff_json
        json budget_impact_json
        json validation_result_json
        string status
        datetime created_at
    }

    DECISION_RECORDS {
        string id PK
        string trip_id FK
        string proposal_id FK
        string trigger
        json input_data
        json tools_executed
        json affected_activities
        json proposed_changes
        json constraint_validation
        int cost_delta_inr
        json source_provenance
        string approval_status
        datetime created_at
    }
```

---

## 3. Versioning & State Transitions

### Immutable Itinerary Versions
- Modifying an active itinerary **never** mutates `SCHEDULED_ACTIVITIES` of an existing `ITINERARY_VERSIONS` row in place.
- Instead, approving a `Proposal` creates a **new** `ITINERARY_VERSIONS` row (`version_number = prev + 1`), copies/inserts the new `SCHEDULED_ACTIVITIES`, sets `is_active = True` on the new version (`False` on the old), and updates `TRIPS.active_version_id` inside a single SQLite transaction.
- This enables instant **Original vs. Revised** comparison and deterministic rollback if needed.

### Proposal State Machine
- `pending` → `approved` (if `trip.active_version_id == proposal.base_version_id`, else `409 Conflict` stale-approval error)
- `pending` → `rejected` (no itinerary mutation; logged in `DECISION_RECORDS`)
- `simulated` (used for What-If Lab; never mutates active state unless promoted to a `pending` proposal and approved)

---

## 4. Supporting Cache & Catalog Tables

- `activities_catalog`: Pre-seeded curated attractions, outdoor/indoor alternatives, opening/closing minutes, per-person cost, coordinates, and category tags (`nature`, `beach`, `adventure`, `culture`, `indoor_backup`).
- `travel_time_cache`: `(origin_key, dest_key, mode) -> duration_min, distance_km, source, updated_at`.
- `weather_cache`: `(lat_round, lon_round, date) -> condition, precip_mm, risk_level, source, updated_at`.
