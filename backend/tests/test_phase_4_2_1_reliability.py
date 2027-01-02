"""Phase 4.2.1 regression tests for provider ordering, tool lifecycles, fallback, and error isolation."""

from __future__ import annotations

import base64
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.agent.memory import ConversationMemory
from app.agent.orchestrator import AgentOrchestrator
from app.config import Settings
from app.db.seed_demo import seed_kerala_demo
from app.providers.gemini_provider import GeminiProvider
from app.providers.groq_provider import GroqProvider
from app.providers.llm_base import (
    LLMInvalidRequestError,
    LLMMessage,
    LLMRateLimitError,
    LLMResponse,
    LLMToolCall,
    LLMToolDeclaration,
)
from app.providers.provider_router import ProviderRouter
from app.schemas.agent import ChatRequest


def test_effective_provider_ordering_from_settings():
    cfg = Settings(
        llm_provider="groq",
        llm_fallback_provider="gemini",
        groq_api_key="gsk_test_dummy",
        gemini_api_key="AIza_test_dummy",
        groq_model="openai/gpt-oss-120b",
        gemini_model="gemini-3.5-flash-lite",
        enable_llm_fallback=True,
    )
    router = ProviderRouter.from_settings(cfg)
    assert router.primary.provider_name == "groq"
    assert router.primary.model_name == "openai/gpt-oss-120b"
    assert router.fallback is not None
    assert router.fallback.provider_name == "gemini"
    assert router.fallback.model_name == "gemini-3.5-flash-lite"


@pytest.mark.anyio
async def test_gemini_thought_signature_roundtrip():
    prov = GeminiProvider(api_key="AIza_dummy", model="gemini-3.5-flash-lite")
    sig_bytes = b"sig_xyz_123"
    captured_contents: list[object] = []

    def fake_generate_content(*, model, contents, config):
        captured_contents.append(contents)
        if len(captured_contents) == 1:
            part = SimpleNamespace(
                function_call=SimpleNamespace(name="get_budget", args={}),
                thought_signature=sig_bytes,
            )
            return SimpleNamespace(
                candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part]))],
                function_calls=[part.function_call],
                usage_metadata=None,
            )
        return SimpleNamespace(
            candidates=[],
            function_calls=[],
            text="You have ₹1,400 discretionary remaining.",
            usage_metadata=None,
        )

    prov._client = SimpleNamespace(models=SimpleNamespace(generate_content=fake_generate_content))
    tools = [LLMToolDeclaration(name="get_budget", description="Get budget", parameters_schema={"type": "object", "properties": {}})]

    r1 = await prov.generate([LLMMessage(role="user", content="Budget?")], tools)
    assert len(r1.tool_calls) == 1
    assert r1.tool_calls[0].thought_signature == base64.b64encode(sig_bytes).decode("ascii")

    r2 = await prov.generate(
        [
            LLMMessage(role="user", content="Budget?"),
            LLMMessage(role="assistant", tool_calls=r1.tool_calls),
            LLMMessage(role="tool", name="get_budget", tool_call_id=r1.tool_calls[0].id, content='{"discretionary_remaining_inr": 1400}'),
        ],
        tools,
    )
    assert "1,400" in (r2.text or "")
    # Verify thought_signature was re-attached to the model's function_call Part on Turn 2
    model_content = captured_contents[1][1]
    assert model_content.parts[0].thought_signature == sig_bytes


@pytest.mark.anyio
async def test_groq_tool_lifecycle_uses_zero_sdk_retries():
    prov = GroqProvider(api_key="gsk_dummy", model="openai/gpt-oss-120b")
    captured_msgs: list[object] = []

    def fake_create(**kwargs):
        captured_msgs.append(kwargs["messages"])
        if len(captured_msgs) == 1:
            tc = SimpleNamespace(
                id="call_groq_1",
                function=SimpleNamespace(name="get_budget", arguments="{}"),
            )
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=None, tool_calls=[tc]), finish_reason="tool_calls")],
                usage=None,
            )
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="Remaining is ₹1,400.", tool_calls=None), finish_reason="stop")],
            usage=None,
        )

    prov._client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=fake_create)))
    tools = [LLMToolDeclaration(name="get_budget", description="Get budget", parameters_schema={"type": "object", "properties": {}})]

    r1 = await prov.generate([LLMMessage(role="user", content="Budget?")], tools)
    assert r1.tool_calls[0].id == "call_groq_1"

    r2 = await prov.generate(
        [
            LLMMessage(role="user", content="Budget?"),
            LLMMessage(role="assistant", tool_calls=r1.tool_calls),
            LLMMessage(role="tool", name="get_budget", tool_call_id="call_groq_1", content='{"discretionary_remaining_inr": 1400}'),
        ],
        tools,
    )
    assert "1,400" in (r2.text or "")
    assert captured_msgs[1][2]["role"] == "tool"
    assert captured_msgs[1][2]["tool_call_id"] == "call_groq_1"


@pytest.mark.anyio
async def test_fallback_after_tool_execution_and_friendly_error_isolation(db_session):
    trip = seed_kerala_demo(db_session)
    trip_id = trip.id

    class PrimaryRateLimitsOnTurn2:
        provider_name = "groq"
        model_name = "openai/gpt-oss-120b"
        calls = 0

        def is_configured(self): return True
        def status(self): return MagicMock()

        async def generate(self, messages, tools, *, timeout_seconds=20.0):
            self.calls += 1
            if self.calls == 1:
                return LLMResponse(
                    provider="groq",
                    model="openai/gpt-oss-120b",
                    tool_calls=[LLMToolCall(id="c1", name="get_budget", arguments={})],
                )
            raise LLMRateLimitError("Groq rate limit exceeded", provider="groq", retryable=True)

    class FallbackSynthesizes:
        provider_name = "gemini"
        model_name = "gemini-3.5-flash-lite"

        def is_configured(self): return True
        def status(self): return MagicMock()

        async def generate(self, messages, tools, *, timeout_seconds=20.0):
            return LLMResponse(
                provider="gemini",
                model="gemini-3.5-flash-lite",
                text="Grounded answer: ₹1,400 discretionary remaining.",
            )

    router = ProviderRouter(primary=PrimaryRateLimitsOnTurn2(), fallback=FallbackSynthesizes(), enable_fallback=True, max_retries=0)
    orch = AgentOrchestrator(router=router)
    res = await orch.handle_chat(db_session, trip_id, ChatRequest(message="How much can we still spend?", request_id="req_fb_1"))

    assert res.ai_available is True
    assert res.provider_used == "gemini"
    assert len(res.tools_executed) == 1
    assert res.tools_executed[0].tool_name == "get_budget"
    assert res.active_state_modified is False
    assert "1,400" in res.answer

    # Now test complete provider failure: friendly message, no raw ClientError, failed_turn excluded from memory
    class BrokenProvider:
        provider_name = "gemini"
        model_name = "gemini-3.5-flash-lite"
        def is_configured(self): return True
        def status(self): return MagicMock()
        async def generate(self, messages, tools, *, timeout_seconds=20.0):
            raise LLMInvalidRequestError("Gemini invalid request or tool schema (ClientError).", provider="gemini")

    orch_fail = AgentOrchestrator(router=ProviderRouter(primary=BrokenProvider(), fallback=None, enable_fallback=False, max_retries=0))
    fail_res = await orch_fail.handle_chat(
        db_session,
        trip_id,
        ChatRequest(message="Hello?", conversation_id=res.conversation_id, request_id="req_fail_1"),
    )
    assert fail_res.ai_available is False
    assert "ClientError" not in fail_res.answer
    assert "temporarily unavailable" in fail_res.answer.lower()

    history, _ = ConversationMemory.load_recent_history(db_session, trip_id, res.conversation_id, current_active_version_id=trip.active_version_id)
    assert all("temporarily unavailable" not in (m.content or "").lower() for m in history)
