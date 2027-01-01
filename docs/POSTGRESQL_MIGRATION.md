# PostgreSQL & Alembic Migration Guide — Reroute AI

## 1. Initial Migration Revision
- **Revision ID:** `13514b259570` (`initial_schema`)
- **Tables Covered (14):** `activities`, `trips`, `agent_messages`, `bookings`, `decision_logs`, `disruptions`, `expenses`, `idempotency_records`, `itinerary_versions`, `proposals`, `risk_assessments`, `scheduled_activities`, `simulation_results`, `trip_preferences`.

## 2. Migration Commands (Windows PowerShell)
```powershell
cd C:\Projects\RerouteAI\backend
# Apply migrations using DATABASE_URL_UNPOOLED (configured in backend/.env)
.\.venv\Scripts\alembic.exe upgrade head

# Check current revision
.\.venv\Scripts\alembic.exe current

# Seed idempotent Kerala demo dataset
.\.venv\Scripts\python.exe -m app.db.seed_demo
```

## 3. SQLite Compatibility & Rollback
- Local SQLite development continues to work seamlessly when `DATABASE_URL=sqlite:///./data/reroute.db`.
- For PostgreSQL rollback: `.\.venv\Scripts\alembic.exe downgrade -1` (only on non-production/test schemas).
