"""Bounded, grounded, tool-calling Agentic AI Orchestrator."""

from __future__ import annotations

import json
import time
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.context_manager import ContextManager
from app.agent.grounding import GroundingVerifier
from app.agent.memory import ConversationMemory
from app.agent.prompts import SYSTEM_PROMPT
from app.agent.tool_executor import ToolExecutionRecord, ToolExecutor
from app.agent.tool_registry import get_llm_tool_declarations
from app.config import settings
from app.db.models import IdempotencyRecord, Trip
from app.providers.llm_base import (
    LLMError,
    LLMMessage,
    LLMNotConfiguredError,
    LLMRateLimitError,
    LLMTimeoutError,
)
from app.providers.provider_router import ProviderRouter
from app.schemas.agent import ChatRequest, ChatResponse, LatencyBreakdown, ToolExecutionSummary
from app.services.digital_twin import TripNotFoundError


class AgentOrchestrator:
    """Executes the bounded multi-step tool-calling lifecycle with fallback & persistence."""

    def __init__(
        self,
        *,
        router: ProviderRouter | None = None,
        max_iterations: int | None = None,
        total_deadline_seconds: float | None = None,
    ) -> None:
        self.router = router or ProviderRouter.from_settings(settings)
        self.max_iterations = max_iterations or settings.max_tool_iterations
        self.total_deadline_seconds = total_deadline_seconds or (settings.llm_timeout_seconds * 2.5)

    async def handle_chat(
        self,
        db: Session,
        trip_id: str,
        req: ChatRequest,
    ) -> ChatResponse:
        t0 = time.monotonic()
        deadline = t0 + self.total_deadline_seconds

        # 1. Verify trip exists
        trip = db.execute(select(Trip).where(Trip.id == trip_id)).scalar_one_or_none()
        if trip is None:
            raise TripNotFoundError(f"Trip '{trip_id}' not found.")

        # 2. Persistent DB-backed request_id idempotency check (survives restarts & multi-worker)
        idem = db.execute(
            select(IdempotencyRecord).where(
                IdempotencyRecord.trip_id == trip_id,
                IdempotencyRecord.operation == "chat",
                IdempotencyRecord.request_id == req.request_id,
            )
        ).scalar_one_or_none()
        if idem is not None and idem.response_json:
            cached = ChatResponse.model_validate(idem.response_json)
            cached.total_latency_ms = round((time.monotonic() - t0) * 1000.0, 2)
            return cached

        # 3. Resolve conversation & bounded memory
        conv_id = ConversationMemory.ensure_conversation_id(req.conversation_id)
        history, memory_meta = ConversationMemory.load_recent_history(
            db,
            trip_id,
            conv_id,
            current_active_version_id=trip.active_version_id,
        )

        # 4. Build compact relevant trip context
        ctx_dict = ContextManager.build_context(db, trip_id, memory_meta)
        system_msg = LLMMessage(
            role="system",
            content=f"{SYSTEM_PROMPT}\n\nTRUSTED_TRIP_CONTEXT:\n{json.dumps(ctx_dict, indent=2)}",
        )
        messages: list[LLMMessage] = [system_msg, *history, LLMMessage(role="user", content=req.message)]
        tool_decls = get_llm_tool_declarations()

        executor = ToolExecutor()
        executed_records: list[ToolExecutionRecord] = []
        seen_signatures: dict[str, int] = {}
        warnings: list[str] = []
        provider_used: str | None = None
        model_used: str | None = None
        final_answer: str | None = None
        initial_provider_ms = 0.0
        retry_ms = 0.0
        fallback_ms = 0.0
        tool_execution_ms = 0.0
        synthesis_ms = 0.0

        # 5. Bounded tool-calling loop
        try:
            for iteration in range(self.max_iterations):
                if time.monotonic() >= deadline:
                    raise LLMTimeoutError("Total agent orchestration deadline exceeded.", provider=provider_used or "orchestrator")

                call_res = await self.router.generate_with_metrics(messages, tool_decls, deadline_monotonic=deadline)
                llm_resp = call_res.response
                initial_provider_ms += call_res.initial_provider_ms
                retry_ms += call_res.retry_ms
                fallback_ms += call_res.fallback_ms
                provider_used = llm_resp.provider
                model_used = llm_resp.model

                if not llm_resp.tool_calls:
                    synthesis_ms = round(call_res.initial_provider_ms + call_res.fallback_ms, 2)
                    final_answer = (llm_resp.text or "").strip() or "Completed."
                    break

                messages.append(
                    LLMMessage(role="assistant", content=llm_resp.text, tool_calls=llm_resp.tool_calls)
                )

                loop_detected = False
                for tc in llm_resp.tool_calls:
                    sig = f"{tc.name}:{json.dumps(tc.arguments, sort_keys=True, default=str)}"
                    seen_signatures[sig] = seen_signatures.get(sig, 0) + 1
                    if seen_signatures[sig] > 2:
                        warnings.append(f"Repeated identical tool call '{tc.name}' stopped to prevent infinite loop.")
                        loop_detected = True
                        messages.append(
                            LLMMessage(
                                role="tool",
                                tool_call_id=tc.id,
                                name=tc.name,
                                content=json.dumps({"error": "Repeated identical tool call blocked; synthesize final answer from prior results."}),
                            )
                        )
                        continue

                    rec = await executor.execute(db, trip_id, tc.name, tc.arguments)
                    tool_execution_ms += rec.duration_ms
                    executed_records.append(rec)
                    messages.append(
                        LLMMessage(
                            role="tool",
                            tool_call_id=tc.id,
                            name=tc.name,
                            content=json.dumps(rec.result, default=str),
                        )
                    )

                if loop_detected and iteration + 1 >= self.max_iterations:
                    break
            else:
                warnings.append(f"Reached maximum tool iterations ({self.max_iterations}).")
                final_answer = (
                    "Reached the maximum tool-call limit while gathering trip data. "
                    "Please review the structured evidence below or refine your request."
                )

        except LLMNotConfiguredError:
            ai_msg = (
                "AI assistant is currently unavailable because no LLM provider API key is configured. "
                "Deterministic trip planning, optimization, disruption recovery, and What-If simulation "
                "endpoints remain fully operational via the manual workspace."
            )
            resp_id = ConversationMemory.append_turn(
                db,
                trip_id=trip_id,
                conversation_id=conv_id,
                request_id=req.request_id,
                user_message=req.message,
                assistant_message=ai_msg,
                metadata={"ai_available": False, "ai_status": "not_configured"},
            )
            return ChatResponse(
                response_id=resp_id,
                conversation_id=conv_id,
                request_id=req.request_id,
                answer=ai_msg,
                ai_available=False,
                ai_status="not_configured",
                warnings=["No LLM provider configured; deterministic endpoints remain operational."],
                total_latency_ms=round((time.monotonic() - t0) * 1000.0, 2),
            )

        except (LLMRateLimitError, LLMTimeoutError, LLMError) as exc:
            status_code = (
                "rate_limited"
                if isinstance(exc, LLMRateLimitError)
                else "timeout"
                if isinstance(exc, LLMTimeoutError)
                else "unavailable"
            )
            evidence, prov, prop_id, _ = GroundingVerifier.build_evidence(executed_records)
            if executed_records:
                ai_msg = (
                    "I retrieved your verified trip data, though I couldn't complete the full AI summary right now. "
                    "You can review the checked data below or try again."
                )
            elif status_code == "rate_limited":
                ai_msg = (
                    "Your travel assistant is temporarily busy due to rate limits. "
                    "Please wait a moment and try again, or use the workspace tabs directly."
                )
            elif status_code == "timeout":
                ai_msg = (
                    "Your travel assistant took too long to respond. "
                    "Please try again, or use the workspace tabs directly."
                )
            else:
                ai_msg = (
                    "Your travel assistant is temporarily unavailable. "
                    "Please try again, or use the workspace tabs directly."
                )
            resp_id = ConversationMemory.append_turn(
                db,
                trip_id=trip_id,
                conversation_id=conv_id,
                request_id=req.request_id,
                user_message=req.message,
                assistant_message=ai_msg,
                metadata={
                    "ai_available": False,
                    "ai_status": status_code,
                    "provider_used": exc.provider,
                    "evidence": evidence,
                    "provenance": prov,
                    "proposal_id": prop_id,
                    "failed_turn": True,
                },
            )
            return ChatResponse(
                response_id=resp_id,
                conversation_id=conv_id,
                request_id=req.request_id,
                answer=ai_msg,
                provider_used=exc.provider,
                ai_available=False,
                ai_status=status_code,
                tools_executed=[
                    ToolExecutionSummary(
                        tool_name=r.tool_name,
                        duration_ms=r.duration_ms,
                        cached_hit=r.cached_hit,
                        side_effect=r.side_effect,
                        error=r.error,
                    )
                    for r in executed_records
                ],
                evidence=evidence,
                provenance=prov,
                warnings=[str(exc)],
                proposal_id=prop_id,
                requires_user_approval=prop_id is not None,
                active_state_modified=False,
                total_latency_ms=round((time.monotonic() - t0) * 1000.0, 2),
            )

        # 6. Extract grounded evidence & persist conversation turn
        evidence, prov, prop_id, ordered_acts = GroundingVerifier.build_evidence(executed_records)
        tool_summaries = [
            ToolExecutionSummary(
                tool_name=r.tool_name,
                duration_ms=r.duration_ms,
                cached_hit=r.cached_hit,
                side_effect=r.side_effect,
                error=r.error,
            )
            for r in executed_records
        ]

        turn_meta = {
            "provider_used": provider_used,
            "model_used": model_used,
            "ai_available": True,
            "ai_status": "ok",
            "tools_executed": [t.model_dump() for t in tool_summaries],
            "evidence": evidence,
            "provenance": prov,
            "warnings": warnings,
            "proposal_id": prop_id,
            "ordered_activities": ordered_acts,
            "active_version_id": trip.active_version_id,
        }
        resp_id = ConversationMemory.append_turn(
            db,
            trip_id=trip_id,
            conversation_id=conv_id,
            request_id=req.request_id,
            user_message=req.message,
            assistant_message=final_answer or "",
            metadata=turn_meta,
        )

        total_ms = round((time.monotonic() - t0) * 1000.0, 2)
        chat_resp = ChatResponse(
            response_id=resp_id,
            conversation_id=conv_id,
            request_id=req.request_id,
            answer=final_answer or "",
            provider_used=provider_used,
            model_used=model_used,
            ai_available=True,
            ai_status="ok",
            tools_executed=tool_summaries,
            evidence=evidence,
            provenance=prov,
            warnings=warnings,
            proposal_id=prop_id,
            requires_user_approval=prop_id is not None,
            active_state_modified=False,
            total_latency_ms=total_ms,
            latency_breakdown=LatencyBreakdown(
                initial_provider_ms=round(initial_provider_ms, 2),
                retry_ms=round(retry_ms, 2),
                fallback_ms=round(fallback_ms, 2),
                tool_execution_ms=round(tool_execution_ms, 2),
                synthesis_ms=round(synthesis_ms, 2),
                total_latency_ms=total_ms,
            ),
        )
        db.add(
            IdempotencyRecord(
                trip_id=trip_id,
                operation="chat",
                request_id=req.request_id,
                response_json=chat_resp.model_dump(mode="json"),
            )
        )
        db.commit()
        return chat_resp
