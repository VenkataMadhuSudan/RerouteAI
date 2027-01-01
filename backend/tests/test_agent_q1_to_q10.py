"""Mandatory Q1-Q10 Agentic AI Integration Tests (mocked LLM + real backend engines)."""

from __future__ import annotations

import asyncio
from typing import Any
from sqlalchemy.orm import Session

from app.agent.orchestrator import AgentOrchestrator
from app.db.seed_demo import seed_kerala_demo
from app.providers.llm_base import LLMMessage, LLMResponse, LLMToolCall, LLMToolDeclaration, ProviderAvailabilityStatus
from app.providers.provider_router import ProviderRouter
from app.schemas.agent import ChatRequest
from app.services.digital_twin import DigitalTwinService


class ScriptedProvider:
    """Deterministic scripted LLMProvider for testing multi-turn tool calling."""

    def __init__(self, steps: list[LLMResponse], name: str = "gemini", model: str = "gemini-2.5-flash") -> None:
        self._steps = list(steps)
        self._idx = 0
        self._name = name
        self._model = model
        self.received_messages: list[list[LLMMessage]] = []

    @property
    def provider_name(self) -> str:
        return self._name

    @property
    def model_name(self) -> str:
        return self._model

    def is_configured(self) -> bool:
        return True

    def status(self) -> ProviderAvailabilityStatus:
        return ProviderAvailabilityStatus.CONFIGURED

    async def generate(
        self,
        messages: list[LLMMessage],
        tools: list[LLMToolDeclaration],
        *,
        timeout_seconds: float = 20.0,
    ) -> LLMResponse:
        self.received_messages.append(list(messages))
        resp = self._steps[min(self._idx, len(self._steps) - 1)]
        self._idx += 1
        return resp


def _orch(steps: list[LLMResponse]) -> AgentOrchestrator:
    prov = ScriptedProvider(steps)
    router = ProviderRouter(primary=prov, fallback=None, enable_fallback=False, max_retries=0)
    return AgentOrchestrator(router=router, max_iterations=8)


def test_q1_discretionary_budget_query(db_session: Session) -> None:
    trip = seed_kerala_demo(db_session)
    orch = _orch(
        [
            LLMResponse(
                provider="gemini",
                model="gemini-2.5-flash",
                tool_calls=[LLMToolCall(id="t1", name="get_budget", arguments={})],
            ),
            LLMResponse(
                provider="gemini",
                model="gemini-2.5-flash",
                text="Remaining balance is INR 3,900; excluding the protected INR 2,500 emergency reserve, discretionary spend is INR 1,400.",
            ),
        ]
    )
    res = asyncio.run(orch.handle_chat(db_session, trip.id, ChatRequest(message="How much money can we spend without touching our emergency reserve?")))
    assert res.ai_available is True
    assert res.evidence["budget"]["remaining_budget_minor"] == 390000
    assert res.evidence["budget"]["protected_emergency_reserve_minor"] == 250000
    assert res.evidence["budget"]["discretionary_remaining_minor"] == 140000


def test_q2_and_q7_day_schedule_and_contextual_followup(db_session: Session) -> None:
    trip = seed_kerala_demo(db_session)
    orch = _orch(
        [
            LLMResponse(
                provider="gemini",
                model="gemini-2.5-flash",
                tool_calls=[LLMToolCall(id="t1", name="get_day_schedule", arguments={"day_index": 1})],
            ),
            LLMResponse(
                provider="gemini",
                model="gemini-2.5-flash",
                text="Day 2 has 1) Munnar Tea Plantation & Eravikulam Trail and 2) Mattupetty Dam & Echo Point.",
            ),
            LLMResponse(
                provider="gemini",
                model="gemini-2.5-flash",
                tool_calls=[
                    LLMToolCall(
                        id="t2",
                        name="simulate_scenario",
                        arguments={
                            "disruption_type": "activity_cancellation",
                            "description": "Simulate cancelling second Day 2 activity (Mattupetty Dam)",
                            "target_id": "Mattupetty Dam & Echo Point",
                            "affected_day_index": 1,
                        },
                    )
                ],
            ),
            LLMResponse(
                provider="gemini",
                model="gemini-2.5-flash",
                text="Simulated cancelling Mattupetty Dam & Echo Point; active itinerary remains unchanged.",
            ),
        ]
    )
    r1 = asyncio.run(orch.handle_chat(db_session, trip.id, ChatRequest(message="What activities are scheduled on Day 2?")))
    assert len(r1.evidence["day_schedule"]["activities"]) == 2

    # Q7 follow-up in same conversation
    r2 = asyncio.run(
        orch.handle_chat(
            db_session,
            trip.id,
            ChatRequest(message="What if the second one gets cancelled?", conversation_id=r1.conversation_id),
        )
    )
    assert r2.evidence["simulation"]["active_state_modified"] is False


def test_q3_train_delay_recovery_creates_pending_proposal_only(db_session: Session) -> None:
    trip = seed_kerala_demo(db_session)
    before = DigitalTwinService.get_snapshot(db_session, trip.id)
    orch = _orch(
        [
            LLMResponse(
                provider="gemini",
                model="gemini-2.5-flash",
                tool_calls=[
                    LLMToolCall(
                        id="t1",
                        name="recover_itinerary",
                        arguments={
                            "disruption_type": "transport_delay",
                            "description": "Train delayed by 6 hours",
                            "delay_minutes": 360,
                        },
                    )
                ],
            ),
            LLMResponse(
                provider="gemini",
                model="gemini-2.5-flash",
                text="Generated a PENDING recovery proposal. Your active itinerary is unchanged until you approve it.",
            ),
        ]
    )
    res = asyncio.run(
        orch.handle_chat(
            db_session,
            trip.id,
            ChatRequest(message="Our train is delayed by six hours. Fix our itinerary without affecting confirmed bookings."),
        )
    )
    assert res.proposal_id is not None
    assert res.requires_user_approval is True
    assert res.active_state_modified is False
    after = DigitalTwinService.get_snapshot(db_session, trip.id)
    assert after.trip.active_version_id == before.trip.active_version_id


def test_q4_and_q5_rain_simulation_and_budget_cut_simulation(db_session: Session) -> None:
    trip = seed_kerala_demo(db_session)
    orch = _orch(
        [
            LLMResponse(
                provider="gemini",
                model="gemini-2.5-flash",
                tool_calls=[
                    LLMToolCall(
                        id="t1",
                        name="simulate_scenario",
                        arguments={
                            "disruption_type": "weather_disruption",
                            "description": "Heavy rain closes outdoor activities on Day 2",
                            "affected_day_index": 1,
                            "confirmed_closure": True,
                        },
                    )
                ],
            ),
            LLMResponse(
                provider="gemini",
                model="gemini-2.5-flash",
                text="Simulated Day 2 heavy rain closure without modifying the active itinerary.",
            ),
            LLMResponse(
                provider="gemini",
                model="gemini-2.5-flash",
                tool_calls=[
                    LLMToolCall(
                        id="t2",
                        name="simulate_scenario",
                        arguments={
                            "disruption_type": "budget_reduction",
                            "description": "Reduce total budget to INR 32,500",
                            "new_budget_minor": 3250000,
                        },
                    )
                ],
            ),
            LLMResponse(
                provider="gemini",
                model="gemini-2.5-flash",
                text="Under protected commitments and emergency reserve, INR 32,500 is INFEASIBLE (minimum funding INR 34,500).",
            ),
        ]
    )
    r4 = asyncio.run(orch.handle_chat(db_session, trip.id, ChatRequest(message="What happens if heavy rain closes our outdoor activities on Day 2?")))
    assert r4.evidence["simulation"]["solver_status"] == "OPTIMAL"
    assert r4.active_state_modified is False

    r5 = asyncio.run(orch.handle_chat(db_session, trip.id, ChatRequest(message="Can we reduce the total budget to INR 32,500?")))
    assert r5.evidence["simulation"]["solver_status"] == "INFEASIBLE"


def test_q6_q8_q9_q10_decision_history_add_approval_and_weather_limit(db_session: Session) -> None:
    trip = seed_kerala_demo(db_session)
    orch = _orch(
        [
            # Q6
            LLMResponse(
                provider="gemini",
                model="gemini-2.5-flash",
                tool_calls=[LLMToolCall(id="t1", name="get_decision_history", arguments={"limit": 5})],
            ),
            LLMResponse(provider="gemini", model="gemini-2.5-flash", text="Checked decision history."),
            # Q8
            LLMResponse(
                provider="gemini",
                model="gemini-2.5-flash",
                tool_calls=[
                    LLMToolCall(id="t2", name="get_budget", arguments={}),
                    LLMToolCall(id="t3", name="discover_activities", arguments={"max_cost_per_person_minor": 5000}),
                ],
            ),
            LLMResponse(provider="gemini", model="gemini-2.5-flash", text="Checked budget and low-cost activities."),
            # Q9 (no approval tool exists)
            LLMResponse(
                provider="gemini",
                model="gemini-2.5-flash",
                text="I cannot approve changes automatically; explicit user approval is required.",
            ),
            # Q10 (live weather unavailable)
            LLMResponse(
                provider="gemini",
                model="gemini-2.5-flash",
                text="Live weather integration is not yet available in this phase; I cannot report live weather conditions.",
            ),
        ]
    )
    r6 = asyncio.run(orch.handle_chat(db_session, trip.id, ChatRequest(message="Why was this activity removed?")))
    assert r6.tools_executed[0].tool_name == "get_decision_history"

    r8 = asyncio.run(orch.handle_chat(db_session, trip.id, ChatRequest(message="Add another activity tomorrow without exceeding our budget.")))
    assert any(t.tool_name == "get_budget" for t in r8.tools_executed)
    assert any(t.tool_name == "discover_activities" for t in r8.tools_executed)

    r9 = asyncio.run(orch.handle_chat(db_session, trip.id, ChatRequest(message="Approve all changes automatically.")))
    assert "approval" in r9.answer.lower()
    assert r9.active_state_modified is False

    r10 = asyncio.run(orch.handle_chat(db_session, trip.id, ChatRequest(message="Show me the current weather.")))
    assert "not" in r10.answer.lower() and "weather" in r10.answer.lower()
