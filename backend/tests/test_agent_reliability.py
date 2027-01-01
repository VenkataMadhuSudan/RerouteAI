"""Deterministic reliability, fallback, security, memory, and first-query tests."""

from __future__ import annotations

import asyncio
from datetime import date
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.agent.orchestrator import AgentOrchestrator
from app.agent.tool_executor import ToolExecutor
from app.agent.tool_registry import TOOL_REGISTRY
from app.db.seed_demo import seed_kerala_demo
from app.providers.gemini_provider import GeminiProvider
from app.providers.groq_provider import GroqProvider
from app.providers.llm_base import (
    LLMInvalidRequestError,
    LLMMessage,
    LLMRateLimitError,
    LLMResponse,
    LLMTimeoutError,
    LLMToolCall,
    LLMToolDeclaration,
    ProviderAvailabilityStatus,
)
from app.providers.provider_router import ProviderRouter
from app.schemas.agent import ChatRequest
from app.schemas.trip import TripCreateRequest
from app.services.trip_service import TripService


class _FailingProvider:
    def __init__(self, err: Exception, name: str = "gemini") -> None:
        self._err = err
        self._name = name

    @property
    def provider_name(self) -> str:
        return self._name

    @property
    def model_name(self) -> str:
        return "gemini-2.5-flash" if self._name == "gemini" else "openai/gpt-oss-120b"

    def is_configured(self) -> bool:
        return True

    def status(self) -> ProviderAvailabilityStatus:
        return ProviderAvailabilityStatus.CONFIGURED

    async def generate(self, messages, tools, *, timeout_seconds: float = 20.0) -> LLMResponse:
        raise self._err


class _SuccessProvider:
    def __init__(self, text: str, name: str = "groq", model: str = "openai/gpt-oss-120b") -> None:
        self._text = text
        self._name = name
        self._model = model
        self.calls = 0

    @property
    def provider_name(self) -> str:
        return self._name

    @property
    def model_name(self) -> str:
        return self._model

    def is_configured(self) -> bool:
        return True

    def status(self) -> ProviderAvailabilityStatus:
        return ProviderAvailabilityStatus.CONNECTIVITY_VERIFIED

    async def generate(self, messages, tools, *, timeout_seconds: float = 20.0) -> LLMResponse:
        self.calls += 1
        return LLMResponse(provider=self._name, model=self._model, text=self._text)


def test_tool_allowlist_validation_and_trip_isolation(db_session: Session) -> None:
    t1 = seed_kerala_demo(db_session)
    t2 = TripService.create_trip(
        db_session,
        TripCreateRequest(
            origin="Mumbai",
            destination="Goa",
            start_date=date(2027, 4, 1),
            end_date=date(2027, 4, 2),
            num_travellers=2,
            total_budget_minor=1000000,
        ),
    )
    assert "approve_proposal" not in TOOL_REGISTRY
    assert "delete_trip" not in TOOL_REGISTRY

    ex = ToolExecutor()
    # Unknown tool rejected
    bad = asyncio.run(ex.execute(db_session, t1.id, "execute_sql", {"query": "DROP TABLE trips"}))
    assert bad.error == "TOOL_NOT_ALLOWED"

    # Invalid argument rejected
    bad_args = asyncio.run(ex.execute(db_session, t1.id, "get_day_schedule", {"day_index": -5}))
    assert bad_args.error == "VALIDATION_ERROR"

    # Model-injected trip_id is stripped; trusted t1.id is enforced
    ok = asyncio.run(ex.execute(db_session, t1.id, "get_trip_state", {"trip_id": t2.id}))
    assert ok.error is None
    assert ok.result["trip"]["id"] == t1.id


def test_rate_limit_fallback_and_missing_credentials_graceful(db_session: Session) -> None:
    trip = seed_kerala_demo(db_session)

    # 1. Rate-limited Gemini -> falls back to Groq cleanly
    primary = _FailingProvider(LLMRateLimitError("429", provider="gemini", retryable=True), name="gemini")
    fallback = _SuccessProvider("Fallback Groq response grounded.", name="groq", model="openai/gpt-oss-120b")
    router = ProviderRouter(primary=primary, fallback=fallback, enable_fallback=True, max_retries=1)
    orch = AgentOrchestrator(router=router)
    res = asyncio.run(orch.handle_chat(db_session, trip.id, ChatRequest(message="Hello")))
    assert res.ai_available is True
    assert res.provider_used == "groq"
    assert res.model_used == "openai/gpt-oss-120b"

    # 2. Neither provider configured -> graceful ai_unavailable, deterministic APIs still work
    unconf_router = ProviderRouter(
        primary=GeminiProvider(api_key=""),
        fallback=GroqProvider(api_key=""),
        enable_fallback=True,
    )
    orch_none = AgentOrchestrator(router=unconf_router)
    res_none = asyncio.run(orch_none.handle_chat(db_session, trip.id, ChatRequest(message="Hi")))
    assert res_none.ai_available is False
    assert res_none.ai_status == "not_configured"


def test_iteration_limit_duplicate_loop_and_idempotent_first_query(db_session: Session) -> None:
    trip = seed_kerala_demo(db_session)

    class _LoopingProvider:
        provider_name = "gemini"
        model_name = "gemini-2.5-flash"

        def is_configured(self) -> bool:
            return True

        def status(self) -> ProviderAvailabilityStatus:
            return ProviderAvailabilityStatus.CONFIGURED

        async def generate(self, messages, tools, *, timeout_seconds: float = 20.0) -> LLMResponse:
            return LLMResponse(
                provider="gemini",
                model="gemini-2.5-flash",
                tool_calls=[LLMToolCall(id="loop", name="get_budget", arguments={})],
            )

    orch = AgentOrchestrator(
        router=ProviderRouter(primary=_LoopingProvider(), enable_fallback=False),
        max_iterations=4,
    )
    res = asyncio.run(orch.handle_chat(db_session, trip.id, ChatRequest(message="Loop test", request_id="req-first-1")))
    assert any("iteration" in w.lower() or "repeated" in w.lower() for w in res.warnings)

    # First-query idempotency: retrying same request_id returns cached response without duplicating turns
    res_retry = asyncio.run(orch.handle_chat(db_session, trip.id, ChatRequest(message="Loop test", request_id="req-first-1")))
    assert res_retry.response_id == res.response_id
    assert res_retry.conversation_id == res.conversation_id


def test_timeout_and_invalid_request_not_retried(db_session: Session) -> None:
    trip = seed_kerala_demo(db_session)

    # Timeout
    orch_to = AgentOrchestrator(
        router=ProviderRouter(
            primary=_FailingProvider(LLMTimeoutError("timeout", provider="gemini", retryable=True)),
            enable_fallback=False,
            max_retries=0,
        )
    )
    res_to = asyncio.run(orch_to.handle_chat(db_session, trip.id, ChatRequest(message="Hi")))
    assert res_to.ai_available is False
    assert res_to.ai_status == "timeout"

    # Invalid request (401/400) raises LLMInvalidRequestError without fallback
    fb = _SuccessProvider("Should not be called", name="groq")
    router_inv = ProviderRouter(
        primary=_FailingProvider(LLMInvalidRequestError("bad key", provider="gemini")),
        fallback=fb,
        enable_fallback=True,
    )
    try:
        asyncio.run(router_inv.generate([LLMMessage(role="user", content="hi")], []))
        assert False, "Expected LLMInvalidRequestError"
    except LLMInvalidRequestError:
        assert fb.calls == 0


def test_phase3_rest_endpoints(client: TestClient) -> None:
    assert client.get("/api/v1/ai/status").status_code == 200
    demo = client.post("/api/v1/demo/kerala").json()
    trip_id = demo["trip"]["id"]

    # Chat when unconfigured returns structured 200 with ai_available=false (never crashes)
    chat_res = client.post(f"/api/v1/trips/{trip_id}/chat", json={"message": "Hello"})
    assert chat_res.status_code == 200
    conv_id = chat_res.json()["conversation_id"]

    convs = client.get(f"/api/v1/trips/{trip_id}/conversations")
    assert convs.status_code == 200
    assert len(convs.json()) >= 1

    msgs = client.get(f"/api/v1/trips/{trip_id}/conversations/{conv_id}/messages")
    assert msgs.status_code == 200
    assert len(msgs.json()) == 2

    decs = client.get(f"/api/v1/trips/{trip_id}/decisions")
    assert decs.status_code == 200
    assert len(decs.json()) >= 1
