"""PostgreSQL-specific integration tests (runs ONLY when TEST_DATABASE_URL is configured and reachable).

Never uses the regular DATABASE_URL as a destructive test target.
"""

from __future__ import annotations

import os
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.config import BACKEND_DIR, normalize_db_url
from app.db.seed_demo import seed_kerala_demo
from app.db.session import create_db_engine
from app.schemas.optimization import DisruptionEventRequest, DisruptionType, RecoverRequest, SimulateRequest
from app.services.digital_twin import DigitalTwinService
from app.services.proposal_service import ProposalService
from app.services.recovery_engine import MinimumChangeRecoveryEngine
from app.services.simulation_engine import WhatIfSimulationEngine
from app.services.versioning import VersionConflictError

TEST_PG_URL = normalize_db_url(os.environ.get("TEST_DATABASE_URL", ""))


def _pg_available() -> bool:
    if not TEST_PG_URL.startswith("postgresql"):
        return False
    try:
        eng = create_db_engine(TEST_PG_URL, for_migrations=True)
        with eng.connect() as conn:
            conn.execute(text("SELECT 1"))
        eng.dispose()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _pg_available(),
    reason="Isolated TEST_DATABASE_URL (PostgreSQL) is not configured or unreachable; PostgreSQL suite skipped.",
)


def test_postgresql_alembic_migration_seed_and_workflow() -> None:
    schema_name = f"test_reroute_{uuid4().hex[:8]}"
    eng = create_db_engine(TEST_PG_URL, for_migrations=True)
    with eng.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA {schema_name}"))

    try:
        # Run Alembic migrations inside isolated disposable schema
        alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        os.environ["DATABASE_URL_UNPOOLED"] = f"{TEST_PG_URL}&options=-csearch_path%3D{schema_name}" if "?" in TEST_PG_URL else f"{TEST_PG_URL}?options=-csearch_path%3D{schema_name}"
        command.upgrade(alembic_cfg, "head")

        SessionMaker = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)
        with SessionMaker() as db:
            db.execute(text(f"SET search_path TO {schema_name}"))
            t1 = seed_kerala_demo(db)
            t2 = seed_kerala_demo(db)
            assert t1.id == t2.id

            snap = DigitalTwinService.get_snapshot(db, t1.id)
            assert snap.budget_summary.total_budget_minor == 3750000

            sim = WhatIfSimulationEngine.simulate(
                db,
                t1.id,
                SimulateRequest(
                    event=DisruptionEventRequest(
                        disruption_type=DisruptionType.WEATHER_DISRUPTION,
                        description="PG sim",
                        affected_day_index=1,
                        confirmed_closure=True,
                    )
                ),
            )
            assert sim.active_state_modified is False

            rec = MinimumChangeRecoveryEngine.recover(
                db,
                t1.id,
                RecoverRequest(
                    event=DisruptionEventRequest(
                        disruption_type=DisruptionType.TRANSPORT_DELAY,
                        description="PG 6h delay",
                        delay_minutes=360,
                    )
                ),
            )
            assert rec.proposal is not None
            v2 = ProposalService.approve_proposal(db, t1.id, rec.proposal.id)
            assert v2.version_number == 2

            with pytest.raises(VersionConflictError):
                ProposalService.approve_proposal(db, t1.id, rec.proposal.id)
    finally:
        with eng.begin() as conn:
            conn.execute(text(f"DROP SCHEMA IF EXISTS {schema_name} CASCADE"))
        eng.dispose()
