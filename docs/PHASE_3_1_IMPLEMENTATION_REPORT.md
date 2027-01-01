# Phase 3.1 Implementation Report — Reroute AI

**Phase:** Phase 3.1 — Neon PostgreSQL Integration, Alembic Migrations & AI Connectivity Refinement  
**Status:** Local Implementation & SQLite/Live-Groq Verification Complete; Remote Neon Host DNS Unreachable in Current Environment  
**Date:** 2027-01-01  

---

## 1. Summary of Changes
- **Drivers & Migrations:** Installed `psycopg[binary]==3.3.11` (Psycopg 3) and `alembic==1.20.1`; pinned in `backend/requirements.txt`.
- **Explicit Database Selection (`app/config.py`, `app/db/session.py`):**
  - Supports `DATABASE_URL`, `DATABASE_URL_UNPOOLED`, and `TEST_DATABASE_URL`.
  - Normalizes `postgresql://` and `postgres://` to `postgresql+psycopg://` while preserving TLS/SSL parameters.
  - **Removed** Phase 3's temporary PostgreSQL-to-SQLite fallback: PostgreSQL errors fail loudly without silent split-brain persistence.
  - Neon pooling config: `pool_pre_ping=True`, `pool_size=5`, `max_overflow=5`, `pool_recycle=300`, `connect_timeout=10`, `prepare_threshold=None` (PgBouncer compatibility); `NullPool` for unpooled Alembic migrations.
- **Alembic Initial Migration (`backend/alembic/versions/13514b259570_initial_schema.py`):** Covers all 14 ORM tables (`13` core + `idempotency_records`) with dialect-neutral types, constraints, and FK ordering.
- **Persistent Idempotency & Concurrency Safety:** Added `IdempotencyRecord` table (`uq_idempotency_trip_op_req`) in `models.py` + `AgentOrchestrator`, and row-level `FOR UPDATE` locking in `ProposalService.approve_proposal` for PostgreSQL.
- **Health Endpoint (`GET /api/v1/health`):** Returns `configured_dialect`, actual `dialect`, `connected`, `migration_status`, `latency_ms`, and safe `ai` status (503 on DB failure).
- **Gemini Diagnosis & Provider Cooldown:** Diagnosed Phase 3 Gemini failure (`404 NOT_FOUND` on `gemini-2.5-flash` for new users; `gemini-3.5-flash-lite` verified for plain text, though Pydantic `anyOf` tool schemas triggered `400 ClientError` on Gemini). Added 60s provider cooldown, granular exception classification, and per-stage `LatencyBreakdown`.

---

## 2. Blocker & Honest Verification Status
- **Neon Connectivity Blocker:** The configured Neon host (`ep-bitter-math-bstgi961.c-7.ap-southeast-1.aws.neon.tech`) failed DNS resolution (`psycopg.OperationalError: [Errno 11001] getaddrinfo failed`) from this environment (`Resolve-DnsName` returned empty). Therefore, live Neon migration and `test_postgresql_integration.py` could not run against the remote Neon cluster and are honestly reported as **UNVERIFIED / SKIPPED**.
- **Groq Primary Live AI Verification:** Verified with `LLM_PROVIDER=groq` (`openai/gpt-oss-120b`), completing Scenario 1 (`get_budget`) in **`2,469.0 ms`** (down from `11,319.23 ms` in Phase 3).
