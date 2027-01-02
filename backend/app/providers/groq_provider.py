"""Groq native tool-calling provider using the official groq Python SDK."""

from __future__ import annotations

import asyncio
import json
from typing import Any
from uuid import uuid4

from starlette.concurrency import run_in_threadpool

from app.config import SUPPORTED_GROQ_MODELS
from app.providers.llm_base import (
    LLMInvalidRequestError,
    LLMMessage,
    LLMNotConfiguredError,
    LLMRateLimitError,
    LLMResponse,
    LLMTimeoutError,
    LLMToolCall,
    LLMToolDeclaration,
    LLMUnavailableError,
    LLMUsage,
    ProviderAvailabilityStatus,
)


class GroqProvider:
    """Groq LLMProvider implementation (default model: openai/gpt-oss-120b)."""

    def __init__(self, api_key: str, model: str = "openai/gpt-oss-120b") -> None:
        self._api_key = api_key.strip()
        self._model = model.strip() or "openai/gpt-oss-120b"
        self._client: Any = None
        self._last_status: ProviderAvailabilityStatus = (
            ProviderAvailabilityStatus.CONFIGURED
            if self._api_key
            else ProviderAvailabilityStatus.NOT_CONFIGURED
        )

    @property
    def provider_name(self) -> str:
        return "groq"

    @property
    def model_name(self) -> str:
        return self._model

    def is_configured(self) -> bool:
        return bool(self._api_key)

    def status(self) -> ProviderAvailabilityStatus:
        if not self._api_key:
            return ProviderAvailabilityStatus.NOT_CONFIGURED
        return self._last_status

    def _ensure_client(self) -> Any:
        if not self._api_key:
            raise LLMNotConfiguredError("Groq API key is not configured.", provider="groq")
        if self._model not in SUPPORTED_GROQ_MODELS:
            raise LLMInvalidRequestError(
                f"Unsupported Groq model '{self._model}'. Supported: {sorted(SUPPORTED_GROQ_MODELS)}",
                provider="groq",
            )
        if self._client is None:
            from groq import Groq

            self._client = Groq(api_key=self._api_key, max_retries=0)
        return self._client

    async def generate(
        self,
        messages: list[LLMMessage],
        tools: list[LLMToolDeclaration],
        *,
        timeout_seconds: float = 20.0,
    ) -> LLMResponse:
        client = self._ensure_client()

        oai_messages: list[dict[str, Any]] = []
        for msg in messages:
            if msg.role in {"system", "user"}:
                oai_messages.append({"role": msg.role, "content": msg.content or ""})
            elif msg.role == "assistant":
                entry: dict[str, Any] = {"role": "assistant", "content": msg.content or ""}
                if msg.tool_calls:
                    entry["tool_calls"] = [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.name,
                                "arguments": json.dumps(tc.arguments),
                            },
                        }
                        for tc in msg.tool_calls
                    ]
                oai_messages.append(entry)
            elif msg.role == "tool":
                oai_messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": msg.tool_call_id or "call_0",
                        "name": msg.name or "tool",
                        "content": msg.content or "{}",
                    }
                )

        oai_tools = [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.parameters_schema,
                },
            }
            for t in tools
        ]

        def _call() -> Any:
            kwargs: dict[str, Any] = {
                "model": self._model,
                "messages": oai_messages,
                "temperature": 0.1,
            }
            if oai_tools:
                kwargs["tools"] = oai_tools
                kwargs["tool_choice"] = "auto"
            return client.chat.completions.create(**kwargs)

        try:
            raw = await asyncio.wait_for(run_in_threadpool(_call), timeout=timeout_seconds)
        except asyncio.TimeoutError as exc:
            self._last_status = ProviderAvailabilityStatus.UNAVAILABLE
            raise LLMTimeoutError(
                f"Groq request timed out after {timeout_seconds}s.",
                provider="groq",
                retryable=True,
            ) from exc
        except Exception as exc:
            err_str = str(exc).lower()
            if "429" in err_str or "rate_limit" in err_str or "rate limit" in err_str:
                self._last_status = ProviderAvailabilityStatus.RATE_LIMITED
                raise LLMRateLimitError("Groq rate limit exceeded.", provider="groq", retryable=True) from exc
            if "404" in err_str or "not_found" in err_str or "model_not_found" in err_str:
                self._last_status = ProviderAvailabilityStatus.UNAVAILABLE
                raise LLMInvalidRequestError(
                    f"Groq model '{self._model}' unavailable ({type(exc).__name__}).",
                    provider="groq",
                    allow_fallback=True,
                ) from exc
            if "401" in err_str or "403" in err_str or "400" in err_str or "invalid_api_key" in err_str:
                raise LLMInvalidRequestError(
                    f"Groq request rejected: {type(exc).__name__}",
                    provider="groq",
                    allow_fallback=True,
                ) from exc
            self._last_status = ProviderAvailabilityStatus.UNAVAILABLE
            raise LLMUnavailableError(f"Groq provider error: {type(exc).__name__}", provider="groq", retryable=True) from exc

        self._last_status = ProviderAvailabilityStatus.CONNECTIVITY_VERIFIED

        choice = raw.choices[0]
        msg_out = choice.message
        tool_calls: list[LLMToolCall] = []
        if getattr(msg_out, "tool_calls", None):
            for tc in msg_out.tool_calls:
                try:
                    args = json.loads(tc.function.arguments) if tc.function.arguments else {}
                except json.JSONDecodeError:
                    raise LLMUnavailableError("Groq returned malformed JSON tool arguments.", provider="groq", retryable=True)
                tool_calls.append(
                    LLMToolCall(
                        id=tc.id or f"grq_{uuid4().hex[:10]}",
                        name=tc.function.name,
                        arguments=args if isinstance(args, dict) else {},
                    )
                )

        usage = None
        if getattr(raw, "usage", None) is not None:
            usage = LLMUsage(
                input_tokens=int(getattr(raw.usage, "prompt_tokens", 0) or 0),
                output_tokens=int(getattr(raw.usage, "completion_tokens", 0) or 0),
                total_tokens=int(getattr(raw.usage, "total_tokens", 0) or 0),
            )

        return LLMResponse(
            provider="groq",
            model=self._model,
            text=msg_out.content,
            tool_calls=tool_calls,
            usage=usage,
            finish_reason=choice.finish_reason,
        )
