"""FastAPI v1 REST API router for Phase 1 endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.agent.memory import ConversationMemory
from app.agent.orchestrator import AgentOrchestrator
from app.config import settings
from app.core.optimizer import CPSATItineraryOptimizer, OptimizerConfig
from app.core.validator import ConstraintValidator
from app.db.models import DecisionLog
from app.db.seed_demo import seed_kerala_demo
from app.db.session import get_db
from app.providers.provider_router import ProviderRouter
from app.schemas.agent import (
    ChatRequest,
    ChatResponse,
    ConversationMessageResponse,
    ConversationSummary,
)
from app.schemas.budget import BudgetSummaryResponse
from app.schemas.digital_twin import DecisionLogSchema, TripDigitalTwinSnapshot
from app.schemas.health import TripHealthResponse
from app.schemas.optimization import (
    DisruptionEventRequest,
    DisruptionImpactReport,
    OptimizationRequest,
    OptimizationResult,
    ProposalResponse,
    RecoverRequest,
    RecoverResponse,
    SimulateRequest,
    SimulateResponse,
    ValidationReport,
)
from app.schemas.trip import TripCreateRequest, TripResponse, TripSummaryResponse, TripUpdateRequest
from app.schemas.versioning import CreateVersionRequest, ItineraryVersionResponse
from app.services.digital_twin import DigitalTwinService, TripNotFoundError
from app.services.disruption_analyzer import DisruptionAnalyzer
from app.services.problem_builder import ProblemBuilder
from app.services.proposal_service import ProposalService
from app.services.recovery_engine import MinimumChangeRecoveryEngine
from app.services.simulation_engine import WhatIfSimulationEngine
from app.services.trip_service import TripService
from app.services.versioning import VersioningService

router = APIRouter()


@router.get("/health", tags=["System"])
def health_check(db: Session = Depends(get_db)) -> dict[str, object]:
    """Verify API, actual connected database dialect/latency/migration status, and safe AI status."""
    import time
    from fastapi import HTTPException
    from sqlalchemy import inspect

    t0 = time.perf_counter()
    configured_dialect = "postgresql" if settings.database_url.startswith("postgresql") else "sqlite"
    try:
        db.execute(text("SELECT 1"))
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        actual_dialect = db.bind.dialect.name if db.bind is not None else configured_dialect
        tables = inspect(db.bind).get_table_names() if db.bind is not None else []
        migration_status = "current" if "alembic_version" in tables else ("schema_initialized" if "trips" in tables else "uninitialized")
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database connectivity check failed ({type(exc).__name__}).",
        ) from exc

    ai_status = ProviderRouter.from_settings(settings).get_status_summary()
    return {
        "status": "ok",
        "app": settings.app_name,
        "environment": settings.app_env,
        "database": {
            "configured_dialect": configured_dialect,
            "dialect": actual_dialect,
            "connected": True,
            "migration_status": migration_status,
            "latency_ms": latency_ms,
        },
        "ai": {
            "primary_provider": settings.llm_provider,
            "fallback_provider": settings.llm_fallback_provider,
            "configured": ai_status["ai_available"],
        },
        "llm_configured": bool(settings.gemini_api_key or settings.groq_api_key),
        "ai_capabilities": ai_status,
    }


@router.post(
    "/demo/kerala",
    response_model=TripDigitalTwinSnapshot,
    status_code=status.HTTP_201_CREATED,
    tags=["Demo"],
)
def load_kerala_demo(
    reset: bool = Query(default=False, description="Reset demo trip to baseline if it already exists."),
    db: Session = Depends(get_db),
) -> TripDigitalTwinSnapshot:
    """Create or load the idempotent 5-day Hyderabad -> Kerala demonstration trip."""
    trip = seed_kerala_demo(db, reset=reset)
    return DigitalTwinService.get_snapshot(db, trip.id)


@router.post("/trips", response_model=TripResponse, status_code=status.HTTP_201_CREATED, tags=["Trips"])
def create_trip(req: TripCreateRequest, db: Session = Depends(get_db)) -> TripResponse:
    """Create a new trip with validated constraints and preferences."""
    return TripService.create_trip(db, req)


@router.get("/trips", response_model=list[TripSummaryResponse], tags=["Trips"])
def list_trips(db: Session = Depends(get_db)) -> list[TripSummaryResponse]:
    """List all persisted trips."""
    return TripService.list_trips(db)


@router.get("/trips/{trip_id}", response_model=TripResponse, tags=["Trips"])
def get_trip(trip_id: str, db: Session = Depends(get_db)) -> TripResponse:
    """Retrieve a single trip's metadata and preferences."""
    return TripService.get_trip(db, trip_id)


@router.patch("/trips/{trip_id}", response_model=TripResponse, tags=["Trips"])
def update_trip(trip_id: str, req: TripUpdateRequest, db: Session = Depends(get_db)) -> TripResponse:
    """Update permitted trip metadata and preferences."""
    return TripService.update_trip(db, trip_id, req)


@router.delete("/trips/{trip_id}", tags=["Trips"])
def delete_trip(trip_id: str, db: Session = Depends(get_db)) -> dict[str, object]:
    """Delete a non-demo trip and its dependent records."""
    TripService.delete_trip(db, trip_id)
    return {"deleted": True, "trip_id": trip_id}


@router.get("/trips/{trip_id}/digital-twin", response_model=TripDigitalTwinSnapshot, tags=["Digital Twin"])
def get_digital_twin(trip_id: str, db: Session = Depends(get_db)) -> TripDigitalTwinSnapshot:
    """Reconstruct and return the complete Trip Digital Twin."""
    return DigitalTwinService.get_snapshot(db, trip_id)


@router.get("/trips/{trip_id}/budget", response_model=BudgetSummaryResponse, tags=["Budget"])
def get_trip_budget(trip_id: str, db: Session = Depends(get_db)) -> BudgetSummaryResponse:
    """Retrieve deterministic budget calculations for a trip."""
    snapshot = DigitalTwinService.get_snapshot(db, trip_id)
    return snapshot.budget_summary


@router.get("/trips/{trip_id}/health", response_model=TripHealthResponse, tags=["Health"])
def get_trip_health(trip_id: str, db: Session = Depends(get_db)) -> TripHealthResponse:
    """Retrieve transparent heuristic Trip Health assessment."""
    snapshot = DigitalTwinService.get_snapshot(db, trip_id)
    return snapshot.health_assessment


@router.get("/trips/{trip_id}/versions", response_model=list[ItineraryVersionResponse], tags=["Versioning"])
def list_itinerary_versions(trip_id: str, db: Session = Depends(get_db)) -> list[ItineraryVersionResponse]:
    """List all immutable itinerary versions for a trip."""
    TripService.get_trip(db, trip_id)
    return VersioningService.list_versions(db, trip_id)


@router.get(
    "/trips/{trip_id}/versions/{version_id}",
    response_model=ItineraryVersionResponse,
    tags=["Versioning"],
)
def get_itinerary_version(
    trip_id: str, version_id: str, db: Session = Depends(get_db)
) -> ItineraryVersionResponse:
    """Retrieve a specific immutable itinerary version."""
    TripService.get_trip(db, trip_id)
    return VersioningService.get_version(db, trip_id, version_id)


@router.post(
    "/trips/{trip_id}/versions",
    response_model=ItineraryVersionResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Versioning"],
)
def create_itinerary_version(
    trip_id: str, req: CreateVersionRequest, db: Session = Depends(get_db)
) -> ItineraryVersionResponse:
    """Create and atomically activate a new immutable itinerary version with optimistic locking."""
    from app.db.models import Trip
    from sqlalchemy import select

    trip = db.execute(select(Trip).where(Trip.id == trip_id)).scalar_one_or_none()
    if trip is None:
        raise TripNotFoundError(f"Trip '{trip_id}' not found.")
    return VersioningService.create_and_activate_version(db, trip, req)


# ==============================================================================
# Phase 2 — Computational Intelligence, Recovery, Simulation & Proposals
# ==============================================================================


@router.post("/trips/{trip_id}/optimize", response_model=OptimizationResult, tags=["Optimization"])
async def optimize_trip(
    trip_id: str,
    req: OptimizationRequest,
    db: Session = Depends(get_db),
) -> OptimizationResult:
    """Run OR-Tools CP-SAT optimization without mutating active trip state."""

    def _run() -> OptimizationResult:
        from app.db.models import Proposal
        from app.schemas.optimization import ProposalStatus, SolverStatus
        from app.services.itinerary_comparison import ItineraryComparisonEngine

        snapshot = DigitalTwinService.get_snapshot(db, trip_id)
        problem = ProblemBuilder.build(db, snapshot, candidate_limit=req.candidate_limit)
        if req.emergency_reserve_minor > 0:
            problem.emergency_reserve_minor = req.emergency_reserve_minor
        config = OptimizerConfig(
            mode=req.mode,
            pace=req.pace,
            allow_expansion=req.allow_expansion,
            timeout_seconds=req.timeout_seconds,
            candidate_limit=req.candidate_limit,
        )
        res = CPSATItineraryOptimizer(config).solve(problem)
        if (
            req.create_proposal
            and res.solver_status in {SolverStatus.OPTIMAL, SolverStatus.FEASIBLE}
            and res.validation_report.is_valid
        ):
            comp = ItineraryComparisonEngine.compare(
                original_activities=snapshot.scheduled_activities,
                revised_activities=res.scheduled_activities,
                original_budget_minor=snapshot.trip.total_budget_minor,
                revised_budget_minor=problem.total_budget_minor,
                original_expenditure_minor=snapshot.budget_summary.projected_total_expenditure_minor,
                revised_expenditure_minor=res.projected_total_cost_minor,
                fixed_bookings_preserved=[b.id for b in snapshot.transportation_bookings + snapshot.accommodation_bookings if b.is_locked],
            )
            prop = Proposal(
                trip_id=trip_id,
                base_version_id=snapshot.trip.active_version_id or "initial",
                trigger_type=f"optimize_{req.mode.value}",
                summary=f"Suggested {req.pace} itinerary ({len(res.scheduled_activities)} activities)",
                proposed_items_json=[a.model_dump(mode="json") for a in res.scheduled_activities],
                diff_json={
                    "comparison": comp.model_dump(mode="json"),
                    "validation_report": res.validation_report.model_dump(mode="json"),
                    "solver_status": res.solver_status.value,
                    "constraint_fingerprint": {
                        "total_budget_minor": snapshot.trip.total_budget_minor,
                        "num_travellers": snapshot.trip.num_travellers,
                        "revised_budget_minor": problem.total_budget_minor,
                    },
                },
                status=ProposalStatus.PENDING.value,
            )
            db.add(prop)
            db.commit()
            db.refresh(prop)
            res.proposal_id = prop.id
        return res

    return await run_in_threadpool(_run)


@router.post("/trips/{trip_id}/validate", response_model=ValidationReport, tags=["Validation"])
def validate_trip_itinerary(trip_id: str, db: Session = Depends(get_db)) -> ValidationReport:
    """Independently validate the active itinerary against all 12 hard constraints."""
    snapshot = DigitalTwinService.get_snapshot(db, trip_id)
    problem = ProblemBuilder.build(db, snapshot)
    ctx = CPSATItineraryOptimizer._build_validation_context(problem)
    return ConstraintValidator.validate(snapshot.scheduled_activities, ctx)


@router.post(
    "/trips/{trip_id}/disruptions/analyze",
    response_model=DisruptionImpactReport,
    tags=["Disruptions"],
)
def analyze_disruption(
    trip_id: str,
    event: DisruptionEventRequest,
    db: Session = Depends(get_db),
) -> DisruptionImpactReport:
    """Analyze a disruption event against an isolated snapshot without mutating active state."""
    snapshot = DigitalTwinService.get_snapshot(db, trip_id)
    working = DigitalTwinService.clone_snapshot(snapshot)
    return DisruptionAnalyzer.analyze(working, event)


@router.post("/trips/{trip_id}/recover", response_model=RecoverResponse, tags=["Disruptions"])
async def recover_from_disruption(
    trip_id: str,
    req: RecoverRequest,
    db: Session = Depends(get_db),
) -> RecoverResponse:
    """Run minimum-change disruption recovery and create a pending Proposal (active state unchanged)."""
    return await run_in_threadpool(MinimumChangeRecoveryEngine.recover, db, trip_id, req)


@router.post("/trips/{trip_id}/simulate", response_model=SimulateResponse, tags=["Simulation"])
async def simulate_what_if(
    trip_id: str,
    req: SimulateRequest,
    db: Session = Depends(get_db),
) -> SimulateResponse:
    """Run an isolated What-If simulation without modifying any active trip state."""
    return await run_in_threadpool(WhatIfSimulationEngine.simulate, db, trip_id, req)


@router.get("/trips/{trip_id}/simulations", tags=["Simulation"])
def list_trip_simulations(trip_id: str, db: Session = Depends(get_db)) -> list[dict[str, object]]:
    """Retrieve recent isolated What-If simulation records for a trip."""
    TripService.get_trip(db, trip_id)
    from sqlalchemy import select
    from app.db.models import SimulationResult

    rows = (
        db.execute(
            select(SimulationResult)
            .where(SimulationResult.trip_id == trip_id)
            .order_by(SimulationResult.created_at.desc())
            .limit(20)
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": r.id,
            "trip_id": r.trip_id,
            "base_version_id": r.base_version_id,
            "scenario_type": r.scenario_type,
            "parameters": r.parameters,
            "comparison_diff": r.comparison_diff,
            "provenance": r.provenance,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/trips/{trip_id}/proposals", response_model=list[ProposalResponse], tags=["Proposals"])
def list_proposals(trip_id: str, db: Session = Depends(get_db)) -> list[ProposalResponse]:
    """List all recovery proposals for a trip."""
    TripService.get_trip(db, trip_id)
    return ProposalService.list_proposals(db, trip_id)


@router.get(
    "/trips/{trip_id}/proposals/{proposal_id}",
    response_model=ProposalResponse,
    tags=["Proposals"],
)
def get_proposal(trip_id: str, proposal_id: str, db: Session = Depends(get_db)) -> ProposalResponse:
    """Retrieve a specific recovery proposal."""
    TripService.get_trip(db, trip_id)
    return ProposalService.get_proposal(db, trip_id, proposal_id)


@router.post(
    "/trips/{trip_id}/proposals/{proposal_id}/approve",
    response_model=ItineraryVersionResponse,
    tags=["Proposals"],
)
def approve_proposal(
    trip_id: str, proposal_id: str, db: Session = Depends(get_db)
) -> ItineraryVersionResponse:
    """Atomically approve a pending proposal, revalidate, and activate a new immutable version."""
    return ProposalService.approve_proposal(db, trip_id, proposal_id)


@router.post(
    "/trips/{trip_id}/proposals/{proposal_id}/reject",
    response_model=ProposalResponse,
    tags=["Proposals"],
)
def reject_proposal(
    trip_id: str, proposal_id: str, db: Session = Depends(get_db)
) -> ProposalResponse:
    """Reject a pending proposal without modifying active itinerary."""
    return ProposalService.reject_proposal(db, trip_id, proposal_id)


# ==============================================================================
# Phase 3 — Agentic AI Chat, Conversations, Decisions & AI Status
# ==============================================================================


@router.get("/ai/status", tags=["AI Agent"])
def get_ai_status() -> dict[str, object]:
    """Return safe AI provider configuration and capability status (never exposes secrets)."""
    return ProviderRouter.from_settings(settings).get_status_summary()


@router.post("/trips/{trip_id}/chat", response_model=ChatResponse, tags=["AI Agent"])
async def chat_with_trip_agent(
    trip_id: str,
    req: ChatRequest,
    db: Session = Depends(get_db),
) -> ChatResponse:
    """Interact with the Reroute AI grounded tool-calling travel orchestrator."""
    orchestrator = AgentOrchestrator()
    return await orchestrator.handle_chat(db, trip_id, req)


@router.get(
    "/trips/{trip_id}/conversations",
    response_model=list[ConversationSummary],
    tags=["AI Agent"],
)
def list_trip_conversations(trip_id: str, db: Session = Depends(get_db)) -> list[ConversationSummary]:
    """List all persisted AI conversations for a trip."""
    TripService.get_trip(db, trip_id)
    return [ConversationSummary(**c) for c in ConversationMemory.list_conversations(db, trip_id)]


@router.get(
    "/trips/{trip_id}/conversations/{conversation_id}/messages",
    response_model=list[ConversationMessageResponse],
    tags=["AI Agent"],
)
def get_conversation_messages(
    trip_id: str,
    conversation_id: str,
    db: Session = Depends(get_db),
) -> list[ConversationMessageResponse]:
    """Retrieve persisted messages for a specific trip conversation."""
    TripService.get_trip(db, trip_id)
    return [
        ConversationMessageResponse(**m)
        for m in ConversationMemory.get_conversation_messages(db, trip_id, conversation_id)
    ]


@router.get("/trips/{trip_id}/decisions", response_model=list[DecisionLogSchema], tags=["AI Agent"])
def list_trip_decisions(trip_id: str, db: Session = Depends(get_db)) -> list[DecisionLogSchema]:
    """Retrieve chronological explainable decision logs for a trip."""
    TripService.get_trip(db, trip_id)
    from sqlalchemy import select

    rows = (
        db.execute(
            select(DecisionLog)
            .where(DecisionLog.trip_id == trip_id)
            .order_by(DecisionLog.created_at.desc())
        )
        .scalars()
        .all()
    )
    return [DecisionLogSchema.model_validate(r) for r in rows]


# ==============================================================================
# Phase 5.1 — Real-World Weather & Road Routing Intelligence
# ==============================================================================


@router.get("/trips/{trip_id}/weather", tags=["Weather"])
async def get_trip_weather(trip_id: str, db: Session = Depends(get_db)) -> dict[str, object]:
    """Retrieve live Open-Meteo weather forecast (or horizon limitation) and activity advisories."""
    from app.services.weather_service import WeatherService

    report = await run_in_threadpool(WeatherService.get_trip_weather, db, trip_id)
    return report.model_dump(mode="json")


@router.get("/trips/{trip_id}/weather/risks", tags=["Weather"])
async def get_trip_weather_risks(trip_id: str, db: Session = Depends(get_db)) -> list[dict[str, object]]:
    """Retrieve transparent activity-level weather risk advisories."""
    from app.services.weather_service import WeatherService

    report = await run_in_threadpool(WeatherService.get_trip_weather, db, trip_id)
    return [a.model_dump(mode="json") for a in report.advisories]


@router.get("/trips/{trip_id}/routes", tags=["Routing"])
async def get_trip_routes(trip_id: str, db: Session = Depends(get_db)) -> list[dict[str, object]]:
    """Retrieve day-by-day road route segments and Leaflet geometries."""
    from app.services.routing_service import RoutingService

    plans = await run_in_threadpool(RoutingService.get_trip_routes, db, trip_id)
    return [p.model_dump(mode="json") for p in plans]


@router.get("/trips/{trip_id}/routes/day/{day_index}", tags=["Routing"])
async def get_trip_day_route(
    trip_id: str,
    day_index: int,
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Retrieve road route segments and geometry for a specific trip day."""
    from app.services.routing_service import RoutingService

    if day_index < 0:
        raise HTTPException(status_code=422, detail="day_index must be >= 0.")
    plan = await run_in_threadpool(RoutingService.get_day_route, db, trip_id, day_index)
    return plan.model_dump(mode="json")


@router.get("/providers/status", tags=["Providers"])
def get_external_providers_status() -> dict[str, object]:
    """Return safe configuration, cache, and cooldown status for external weather, routing, and AI providers."""
    from app.providers.open_meteo import OpenMeteoProvider
    from app.providers.osrm import OSRMProvider
    from app.services.provider_cache import routing_cache, weather_cache

    return {
        "live_external_providers_enabled": settings.enable_live_external_providers,
        "weather": OpenMeteoProvider().status_summary(),
        "routing": OSRMProvider().status_summary(),
        "cache": {
            "weather": weather_cache.stats(),
            "routing": routing_cache.stats(),
        },
        "ai": ProviderRouter.from_settings(settings).get_status_summary(),
    }


# ==============================================================================
# Phase 5.2 — Destination Intelligence, Activity Discovery, Bookings & Backups
# ==============================================================================


@router.get("/destinations/resolve", tags=["Destinations"])
async def resolve_destination(
    query: str = Query(..., min_length=2, max_length=120),
    limit: int = Query(default=5, ge=1, le=10),
) -> dict[str, object]:
    """Resolve a destination query via Nominatim + curated metadata without search-as-you-type."""
    from app.services.destination_resolver import DestinationResolver

    res = await run_in_threadpool(DestinationResolver.resolve, query, limit=limit)
    return res.model_dump(mode="json")


@router.get("/destinations/discover", tags=["Destinations"])
async def discover_destination_activities_get(
    destination: str = Query(..., min_length=2, max_length=120),
    lat: float | None = Query(default=None, ge=-90.0, le=90.0),
    lon: float | None = Query(default=None, ge=-180.0, le=180.0),
    interests: str | None = Query(default=None, description="Comma-separated interest tags"),
    budget_per_person_minor: int | None = Query(default=None, ge=0),
    limit: int = Query(default=25, ge=1, le=50),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Discover real-world and curated activities for any destination."""
    from app.services.activity_discovery import ActivityDiscoveryService

    interest_list = [i.strip() for i in interests.split(",") if i.strip()] if interests else None
    res = await run_in_threadpool(
        ActivityDiscoveryService.discover,
        db,
        destination=destination,
        lat=lat,
        lon=lon,
        interests=interest_list,
        budget_per_person_minor=budget_per_person_minor,
        limit=limit,
    )
    return res.model_dump(mode="json")


@router.post("/destinations/discover", tags=["Destinations"])
async def discover_destination_activities_post(
    payload: dict[str, object],
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Discover real-world and curated activities for any destination (JSON body)."""
    from fastapi import HTTPException
    from app.services.activity_discovery import ActivityDiscoveryService

    destination = str(payload.get("destination") or "").strip()
    if len(destination) < 2:
        raise HTTPException(status_code=422, detail="destination must be at least 2 characters.")
    raw_interests = payload.get("interests")
    interest_list = [str(i).strip() for i in raw_interests] if isinstance(raw_interests, list) else None
    lat = float(payload["lat"]) if payload.get("lat") is not None else None
    lon = float(payload["lon"]) if payload.get("lon") is not None else None
    budget_pp = int(payload["budget_per_person_minor"]) if payload.get("budget_per_person_minor") is not None else None
    limit = int(payload.get("limit") or 25)
    res = await run_in_threadpool(
        ActivityDiscoveryService.discover,
        db,
        destination=destination,
        lat=lat,
        lon=lon,
        interests=interest_list,
        budget_per_person_minor=budget_pp,
        limit=min(50, max(1, limit)),
    )
    return res.model_dump(mode="json")


@router.post("/trips/{trip_id}/bookings", status_code=status.HTTP_201_CREATED, tags=["Bookings"])
def create_trip_booking(
    trip_id: str,
    payload: dict[str, object],
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Create a manual transport, accommodation, or custom activity booking with synced ledger expense."""
    from fastapi import HTTPException
    from app.services.booking_service import BookingCreateRequest, BookingService

    try:
        req = BookingCreateRequest.model_validate(payload)
        res = BookingService.create_booking(db, trip_id, req)
        return res.model_dump(mode="json")
    except TripNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.patch("/trips/{trip_id}/bookings/{booking_id}", tags=["Bookings"])
def update_trip_booking(
    trip_id: str,
    booking_id: str,
    payload: dict[str, object],
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Update an existing booking or custom activity and resync its expense."""
    from fastapi import HTTPException
    from app.services.booking_service import BookingService, BookingUpdateRequest

    try:
        req = BookingUpdateRequest.model_validate(payload)
        res = BookingService.update_booking(db, trip_id, booking_id, req)
        return res.model_dump(mode="json")
    except TripNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.delete("/trips/{trip_id}/bookings/{booking_id}", tags=["Bookings"])
def delete_trip_booking(
    trip_id: str,
    booking_id: str,
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Delete a booking and its linked ledger expense."""
    from fastapi import HTTPException
    from app.services.booking_service import BookingService

    try:
        return BookingService.delete_booking(db, trip_id, booking_id)
    except TripNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/trips/{trip_id}/backups", tags=["Bookings"])
def get_trip_backups(
    trip_id: str,
    activity_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[dict[str, object]]:
    """Retrieve up to 3 compatible backup alternatives per scheduled activity."""
    from fastapi import HTTPException
    from app.services.backup_service import BackupRecommendationService

    try:
        groups = BackupRecommendationService.get_backups_for_trip(db, trip_id, activity_id=activity_id)
        return [g.model_dump(mode="json") for g in groups]
    except TripNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
