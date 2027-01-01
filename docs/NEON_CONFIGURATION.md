# Neon PostgreSQL Configuration — Reroute AI

## 1. Pooled vs. Unpooled Connections
- `DATABASE_URL`: Neon **pooled** endpoint (`-pooler` hostname, `sslmode=require`). Used by FastAPI (`pool_pre_ping=True`, `pool_size=5`, `max_overflow=5`, `pool_recycle=300`, `prepare_threshold=None` for PgBouncer transaction pooling).
- `DATABASE_URL_UNPOOLED`: Neon **direct** endpoint. Used by Alembic migrations (`NullPool`) so DDL and advisory locks bypass PgBouncer.
- `TEST_DATABASE_URL`: Optional isolated PostgreSQL test database/branch (never set to the normal `DATABASE_URL`).

## 2. Dialect Normalization
- `postgresql://` and `postgres://` are automatically normalized to `postgresql+psycopg://` (Psycopg 3) while preserving all URL-encoded credentials and TLS query parameters.
- No silent fallback to SQLite occurs when `DATABASE_URL` is PostgreSQL.
