"""Provider-agnostic LLM abstraction, message contracts, and typed provider errors."""

from __future__ import annotations

from enum import Enum
from typing import Any, Protocol
from pydantic import BaseModel, Field


class ProviderAvailabilityStatus(str, Enum):
    CONFIGURED = "configured"
    CONNECTIVITY_VERIFIED = "connectivity_verified"
    UNAVAILABLE = "unavailable"
    RATE_LIMITED = "rate_limited"
    NOT_CONFIGURED = "not_configured"


class LLMError(Exception):
    """Base error for LLM provider failures."""

    def __init__(self, message: str, *, provider: str = "unknown", retryable: bool = False, retry_after_sec: float | None = None) -> None:
        super().__init__(message)
        self.provider = provider
        self.retryable = retryable
        self.retry_after_sec = retry_after_sec


class LLMNotConfiguredError(LLMError):
    """Raised when no API key is configured for the requested provider."""


class LLMInvalidRequestError(LLMError):
    """Raised on 400/401/403/404 errors; must NOT be retried."""

    def __init__(self, message: str, *, provider: str = "unknown", allow_fallback: bool = False) -> None:
        super().__init__(message, provider=provider, retryable=False)
        self.allow_fallback = allow_fallback


class LLMTimeoutError(LLMError):
    """Raised when a provider call exceeds its timeout."""


class LLMRateLimitError(LLMError):
    """Raised on 429 rate-limit responses."""


class LLMUnavailableError(LLMError):
    """Raised on transient 5xx or network unavailability."""


class LLMToolCall(BaseModel):
    id: str
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    thought_signature: str | None = None


class LLMMessage(BaseModel):
    role: str = Field(..., pattern="^(system|user|assistant|tool)$")
    content: str | None = None
    tool_calls: list[LLMToolCall] = Field(default_factory=list)
    tool_call_id: str | None = None
    name: str | None = None


class LLMToolDeclaration(BaseModel):
    name: str
    description: str
    parameters_schema: dict[str, Any]


class LLMUsage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0


class LLMResponse(BaseModel):
    provider: str
    model: str
    text: str | None = None
    tool_calls: list[LLMToolCall] = Field(default_factory=list)
    usage: LLMUsage | None = None
    finish_reason: str | None = None


class LLMProvider(Protocol):
    """Typed provider-agnostic interface for native tool-calling LLMs."""

    @property
    def provider_name(self) -> str: ...

    @property
    def model_name(self) -> str: ...

    def is_configured(self) -> bool: ...

    def status(self) -> ProviderAvailabilityStatus: ...

    async def generate(
        self,
        messages: list[LLMMessage],
        tools: list[LLMToolDeclaration],
        *,
        timeout_seconds: float = 20.0,
    ) -> LLMResponse: ...
