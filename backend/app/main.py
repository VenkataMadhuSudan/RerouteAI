"""FastAPI application entrypoint, lifecycle hooks, logging, and exception handlers."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import router as v1_router
from app.config import settings
from app.db.session import init_db
from app.schemas.common import APIErrorDetail, APIErrorResponse
from app.services.digital_twin import TripNotFoundError
from app.services.proposal_service import ProposalNotFoundError
from app.services.versioning import VersionConflictError, VersionNotFoundError

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("reroute_ai")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize SQLite schema on startup without auto-seeding duplicate demo data."""
    logger.info("Initializing Reroute AI database...")
    init_db()
    logger.info("Reroute AI backend ready.")
    yield
    logger.info("Shutting down Reroute AI backend.")


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Reroute AI — Trip Digital Twin & Adaptive Travel Intelligence API (Phase 1).",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _error_response(http_status: int, code: str, message: str, details: dict | None = None) -> JSONResponse:
    payload = APIErrorResponse(
        error=APIErrorDetail(code=code, message=message, details=details or {})
    )
    return JSONResponse(status_code=http_status, content=payload.model_dump())


@app.exception_handler(TripNotFoundError)
@app.exception_handler(VersionNotFoundError)
@app.exception_handler(ProposalNotFoundError)
async def handle_not_found(_request: Request, exc: Exception) -> JSONResponse:
    return _error_response(status.HTTP_404_NOT_FOUND, "NOT_FOUND", str(exc))


@app.exception_handler(ValueError)
async def handle_value_error(_request: Request, exc: ValueError) -> JSONResponse:
    return _error_response(status.HTTP_422_UNPROCESSABLE_ENTITY, "VALIDATION_ERROR", str(exc))


@app.exception_handler(VersionConflictError)
async def handle_conflict(_request: Request, exc: VersionConflictError) -> JSONResponse:
    return _error_response(status.HTTP_409_CONFLICT, "VERSION_CONFLICT", str(exc))


@app.exception_handler(RequestValidationError)
async def handle_validation(_request: Request, exc: RequestValidationError) -> JSONResponse:
    return _error_response(
        status.HTTP_422_UNPROCESSABLE_ENTITY,
        "VALIDATION_ERROR",
        "Request validation failed.",
        {"errors": exc.errors()},
    )


@app.exception_handler(Exception)
async def handle_unexpected(_request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled server exception: %s", exc)
    return _error_response(
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        "INTERNAL_ERROR",
        "An unexpected internal error occurred.",
    )


@app.get("/health", tags=["System"])
def root_health() -> dict[str, str]:
    """Lightweight liveness check."""
    return {"status": "ok", "service": settings.app_name}


app.include_router(v1_router, prefix=settings.api_v1_prefix)
