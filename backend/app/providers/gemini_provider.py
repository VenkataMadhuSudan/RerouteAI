"""Google Gemini native tool-calling provider using the official google-genai SDK."""

from __future__ import annotations

import asyncio
import base64
from typing import Any
from uuid import uuid4

from starlette.concurrency import run_in_threadpool

from app.config import SUPPORTED_GEMINI_MODELS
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


class GeminiProvider:
    """Google Gemini LLMProvider implementation."""

    def __init__(self, api_key: str, model: str = "gemini-2.5-flash") -> None:
        self._api_key = api_key.strip()
        self._model = model.strip() or "gemini-2.5-flash"
        self._client: Any = None
        self._last_status: ProviderAvailabilityStatus = (
            ProviderAvailabilityStatus.CONFIGURED
            if self._api_key
            else ProviderAvailabilityStatus.NOT_CONFIGURED
        )

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return self._model

    def is_configured(self) -> bool:
        return bool(self._api_key)

    def status(self) -> ProviderAvailabilityStatus:
        if not self._api_key:
            return ProviderAvailabilityStatus.NOT_CONFIGURED
        return self._last_status

    @classmethod
    def _sanitize_schema(cls, schema: dict[str, Any]) -> dict[str, Any]:
        """Strip Pydantic v2 $defs/anyOf/default/title keywords unsupported by Gemini FunctionDeclaration."""
        defs = schema.get("$defs", {})

        def _clean(node: Any) -> Any:
            if not isinstance(node, dict):
                return node
            if "$ref" in node:
                ref_name = node["$ref"].split("/")[-1]
                return _clean(dict(defs.get(ref_name, {"type": "string"})))
            if "anyOf" in node:
                non_null = [opt for opt in node["anyOf"] if opt.get("type") != "null"]
                chosen = dict(non_null[0]) if non_null else {"type": "string"}
                if "description" in node and "description" not in chosen:
                    chosen["description"] = node["description"]
                return _clean(chosen)
            out: dict[str, Any] = {}
            for k, v in node.items():
                if k in {"$defs", "default", "title", "additionalProperties"}:
                    continue
                if k == "properties" and isinstance(v, dict):
                    out[k] = {pk: _clean(pv) for pk, pv in v.items()}
                elif k == "items":
                    out[k] = _clean(v)
                else:
                    out[k] = v
            return out

        return _clean(schema)

    def _ensure_client(self) -> Any:
        if not self._api_key:
            raise LLMNotConfiguredError("Gemini API key is not configured.", provider="gemini")
        if self._model not in SUPPORTED_GEMINI_MODELS:
            raise LLMInvalidRequestError(
                f"Unsupported Gemini model '{self._model}'. Supported: {sorted(SUPPORTED_GEMINI_MODELS)}",
                provider="gemini",
            )
        if self._client is None:
            from google import genai

            self._client = genai.Client(api_key=self._api_key)
        return self._client

    async def generate(
        self,
        messages: list[LLMMessage],
        tools: list[LLMToolDeclaration],
        *,
        timeout_seconds: float = 20.0,
    ) -> LLMResponse:
        client = self._ensure_client()
        from google.genai import types

        system_parts: list[str] = []
        contents: list[types.Content] = []

        for msg in messages:
            if msg.role == "system":
                if msg.content:
                    system_parts.append(msg.content)
                continue

            if msg.role == "user":
                contents.append(
                    types.Content(role="user", parts=[types.Part.from_text(text=msg.content or "")])
                )
            elif msg.role == "assistant":
                parts: list[types.Part] = []
                if msg.content:
                    parts.append(types.Part.from_text(text=msg.content))
                for tc in msg.tool_calls:
                    if tc.thought_signature:
                        try:
                            sig_bytes = base64.b64decode(tc.thought_signature)
                        except Exception:
                            sig_bytes = tc.thought_signature.encode("utf-8")
                        parts.append(
                            types.Part(
                                function_call=types.FunctionCall(name=tc.name, args=tc.arguments),
                                thought_signature=sig_bytes,
                            )
                        )
                    else:
                        parts.append(types.Part.from_function_call(name=tc.name, args=tc.arguments))
                if parts:
                    contents.append(types.Content(role="model", parts=parts))
            elif msg.role == "tool":
                resp_dict = {"result": msg.content or "{}"}
                contents.append(
                    types.Content(
                        role="user",
                        parts=[
                            types.Part.from_function_response(
                                name=msg.name or "tool",
                                response=resp_dict,
                            )
                        ],
                    )
                )

        func_decls = [
            types.FunctionDeclaration(
                name=t.name,
                description=t.description,
                parameters_json_schema=self._sanitize_schema(t.parameters_schema),
            )
            for t in tools
        ]
        tool_objs = [types.Tool(function_declarations=func_decls)] if func_decls else None

        config = types.GenerateContentConfig(
            system_instruction="\n\n".join(system_parts) if system_parts else None,
            tools=tool_objs,
            temperature=0.1,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )

        def _call() -> Any:
            return client.models.generate_content(
                model=self._model,
                contents=contents,
                config=config,
            )

        try:
            raw = await asyncio.wait_for(run_in_threadpool(_call), timeout=timeout_seconds)
        except asyncio.TimeoutError as exc:
            self._last_status = ProviderAvailabilityStatus.UNAVAILABLE
            raise LLMTimeoutError(
                f"Gemini request timed out after {timeout_seconds}s.",
                provider="gemini",
                retryable=True,
            ) from exc
        except Exception as exc:
            err_str = str(exc).lower()
            err_name = type(exc).__name__
            if "429" in err_str or "resource_exhausted" in err_str or "quota" in err_str or "rate" in err_str:
                self._last_status = ProviderAvailabilityStatus.RATE_LIMITED
                raise LLMRateLimitError(
                    f"Gemini rate limit or quota exceeded ({err_name}).",
                    provider="gemini",
                    retryable=True,
                ) from exc
            if "401" in err_str or "403" in err_str or "api_key_invalid" in err_str or "permission_denied" in err_str:
                self._last_status = ProviderAvailabilityStatus.UNAVAILABLE
                raise LLMInvalidRequestError(
                    f"Gemini authentication failed ({err_name}).",
                    provider="gemini",
                    allow_fallback=True,
                ) from exc
            if "400" in err_str or "invalid_argument" in err_str or "invalid argument" in err_str:
                raise LLMInvalidRequestError(
                    f"Gemini invalid request or tool schema ({err_name}).",
                    provider="gemini",
                    allow_fallback=True,
                ) from exc
            if "404" in err_str or "not_found" in err_str:
                self._last_status = ProviderAvailabilityStatus.UNAVAILABLE
                raise LLMInvalidRequestError(
                    f"Gemini model '{self._model}' not found ({err_name}).",
                    provider="gemini",
                    allow_fallback=True,
                ) from exc
            self._last_status = ProviderAvailabilityStatus.UNAVAILABLE
            raise LLMUnavailableError(
                f"Gemini transient/network error ({err_name}).",
                provider="gemini",
                retryable=True,
            ) from exc

        self._last_status = ProviderAvailabilityStatus.CONNECTIVITY_VERIFIED

        tool_calls: list[LLMToolCall] = []
        candidates = getattr(raw, "candidates", None) or []
        if candidates and getattr(candidates[0], "content", None) and getattr(candidates[0].content, "parts", None):
            for part in candidates[0].content.parts:
                fc = getattr(part, "function_call", None)
                if fc is None:
                    continue
                raw_sig = getattr(part, "thought_signature", None)
                sig_str: str | None = None
                if isinstance(raw_sig, bytes):
                    sig_str = base64.b64encode(raw_sig).decode("ascii")
                elif isinstance(raw_sig, str) and raw_sig:
                    sig_str = raw_sig
                tool_calls.append(
                    LLMToolCall(
                        id=f"gem_{uuid4().hex[:10]}",
                        name=fc.name,
                        arguments=dict(fc.args) if fc.args else {},
                        thought_signature=sig_str,
                    )
                )
        elif getattr(raw, "function_calls", None):
            for fc in raw.function_calls:
                tool_calls.append(
                    LLMToolCall(
                        id=f"gem_{uuid4().hex[:10]}",
                        name=fc.name,
                        arguments=dict(fc.args) if fc.args else {},
                    )
                )

        text_out = None
        if not tool_calls:
            try:
                text_out = raw.text
            except Exception:
                text_out = None

        usage = None
        um = getattr(raw, "usage_metadata", None)
        if um is not None:
            usage = LLMUsage(
                input_tokens=int(getattr(um, "prompt_token_count", 0) or 0),
                output_tokens=int(getattr(um, "candidates_token_count", 0) or 0),
                total_tokens=int(getattr(um, "total_token_count", 0) or 0),
            )

        return LLMResponse(
            provider="gemini",
            model=self._model,
            text=text_out,
            tool_calls=tool_calls,
            usage=usage,
            finish_reason="tool_calls" if tool_calls else "stop",
        )
