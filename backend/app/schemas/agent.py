"""Pydantic v2 schemas for Agentic AI Chat, Conversations, Decisions, and AI Status."""

from __future__ import annotations

from typing import Any
from uuid import uuid4
from pydantic import BaseModel, Field, field_validator


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    conversation_id: str | None = Field(default=None, max_length=64)
    request_id: str = Field(default_factory=lambda: str(uuid4()), min_length=1, max_length=128)

    @field_validator("message")
    @classmethod
    def strip_message(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("message must not be empty or whitespace.")
        return cleaned


class ToolExecutionSummary(BaseModel):
    tool_name: str
    duration_ms: float
    cached_hit: bool = False
    side_effect: str
    error: str | None = None


class LatencyBreakdown(BaseModel):
    initial_provider_ms: float = 0.0
    retry_ms: float = 0.0
    fallback_ms: float = 0.0
    tool_execution_ms: float = 0.0
    synthesis_ms: float = 0.0
    total_latency_ms: float = 0.0


class ChatResponse(BaseModel):
    response_id: str
    conversation_id: str
    request_id: str
    answer: str
    provider_used: str | None = None
    model_used: str | None = None
    ai_available: bool = True
    ai_status: str = "ok"
    tools_executed: list[ToolExecutionSummary] = Field(default_factory=list)
    evidence: dict[str, Any] = Field(default_factory=dict)
    provenance: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    proposal_id: str | None = None
    requires_user_approval: bool = False
    active_state_modified: bool = False
    total_latency_ms: float = 0.0
    latency_breakdown: LatencyBreakdown = Field(default_factory=LatencyBreakdown)


class ConversationSummary(BaseModel):
    conversation_id: str
    trip_id: str
    message_count: int
    created_at: str
    last_message_at: str


class ConversationMessageResponse(BaseModel):
    id: str
    trip_id: str
    conversation_id: str
    role: str
    content: str
    metadata: list[dict[str, Any]] = Field(default_factory=list)
    created_at: str
