# Database Validation Report — Reroute AI (Phase 3.1)

- **Neon PostgreSQL Pooled & Unpooled Connectivity:** **VERIFIED** (`PostgreSQL 18.7`, `neondb`, `public` schema, external TLS `sslmode=require`).
- **Alembic Migration (`alembic upgrade head`):** **CURRENT** (`13514b259570`, `initial_schema`). All 14 application tables + `alembic_version` (15 total) verified on Neon.
- **Idempotent Kerala Demo Seed:** **VERIFIED** (`85b984e9-666e-46b1-86c2-801c7dd4484e`; repeated runs returned identical ID with zero duplicates; `8` scheduled activities, `INR 3,900` remaining, `INR 1,400` discretionary remaining).
- **Live Server & Restart Persistence:** **VERIFIED** (`/api/v1/health` returned `configured_dialect="postgresql"`, `dialect="postgresql"`, `connected=true`, `migration_status="current"`, `latency_ms=317.77`).
- **Automated Test Suites:**
  - SQLite regression suite: **44 passed, 0 failed**.
  - Isolated `TEST_DATABASE_URL` test (`test_postgresql_integration.py`): **SKIPPED** (because `TEST_DATABASE_URL` is not configured separately from `DATABASE_URL` in `.env`, preserving production/demo DB isolation).
