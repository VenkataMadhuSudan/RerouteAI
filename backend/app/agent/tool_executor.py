"""Validated, bounded, idempotent tool executor for allowlisted AI tools."""

from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass, field
from typing import Any
from pydantic import ValidationError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.agent.tool_registry import TOOL_REGISTRY, ToolSideEffectClass

MAX_ARG_BYTES = 16_384
MAX_RESULT_CHARS = 24_000
DEFAULT_TOOL_TIMEOUT_SEC = 10.0


@dataclass
class ToolExecutionRecord:
    tool_name: str
    arguments: dict[str, Any]
    result: dict[str, Any]
    duration_ms: float
    provenance: list[str] = field(default_factory=list)
    side_effect: str = ToolSideEffectClass.READ_ONLY.value
    cached_hit: bool = False
    error: str | None = None


class ToolExecutor:
    """Executes allowlisted backend tools with validation, timeouts, and idempotent caching."""

    def __init__(self, *, timeout_seconds: float = DEFAULT_TOOL_TIMEOUT_SEC) -> None:
        self.timeout_seconds = timeout_seconds
        self._dedup_cache: dict[str, ToolExecutionRecord] = {}

    @staticmethod
    def _cache_key(tool_name: str, args: dict[str, Any]) -> str:
        return f"{tool_name}:{json.dumps(args, sort_keys=True, default=str)}"

    async def execute(
        self,
        db: Session,
        trip_id: str,
        tool_name: str,
        raw_arguments: dict[str, Any],
    ) -> ToolExecutionRecord:
        t0 = time.perf_counter()

        # 1. Strict allowlist check
        if tool_name not in TOOL_REGISTRY:
            return ToolExecutionRecord(
                tool_name=tool_name,
                arguments=raw_arguments,
                result={"error": f"Tool '{tool_name}' is not in the allowlist and cannot be executed."},
                duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                error="TOOL_NOT_ALLOWED",
            )

        # 2. Argument size guard
        raw_json = json.dumps(raw_arguments, default=str)
        if len(raw_json.encode("utf-8")) > MAX_ARG_BYTES:
            return ToolExecutionRecord(
                tool_name=tool_name,
                arguments={},
                result={"error": "Tool arguments exceed maximum allowed size."},
                duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                error="ARGUMENTS_TOO_LARGE",
            )

        # 3. Strip any model-injected trip_id and validate with Pydantic
        sanitized = {k: v for k, v in raw_arguments.items() if k != "trip_id"}
        tool = TOOL_REGISTRY[tool_name]
        try:
            parsed_args = tool.args_model.model_validate(sanitized)
        except ValidationError as exc:
            return ToolExecutionRecord(
                tool_name=tool_name,
                arguments=sanitized,
                result={"error": "Invalid tool arguments.", "validation_errors": exc.errors()},
                duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                side_effect=tool.side_effect.value,
                error="VALIDATION_ERROR",
            )

        # 4. Idempotent dedup check (prevents duplicate proposals/simulations on retries or fallback)
        key = self._cache_key(tool_name, parsed_args.model_dump(mode="json"))
        if key in self._dedup_cache:
            cached = self._dedup_cache[key]
            return ToolExecutionRecord(
                tool_name=cached.tool_name,
                arguments=cached.arguments,
                result=cached.result,
                duration_ms=0.0,
                provenance=list(cached.provenance),
                side_effect=cached.side_effect,
                cached_hit=True,
                error=cached.error,
            )

        # 5. Execute with timeout
        try:
            result_dict = await asyncio.wait_for(
                run_in_threadpool(tool.handler, db, trip_id, parsed_args),
                timeout=self.timeout_seconds,
            )
        except asyncio.TimeoutError:
            return ToolExecutionRecord(
                tool_name=tool_name,
                arguments=parsed_args.model_dump(mode="json"),
                result={"error": f"Tool '{tool_name}' timed out after {self.timeout_seconds}s."},
                duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                side_effect=tool.side_effect.value,
                error="TOOL_TIMEOUT",
            )
        except Exception as exc:
            return ToolExecutionRecord(
                tool_name=tool_name,
                arguments=parsed_args.model_dump(mode="json"),
                result={"error": f"Tool execution failed: {type(exc).__name__}: {exc}"},
                duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                side_effect=tool.side_effect.value,
                error="TOOL_EXECUTION_ERROR",
            )

        # 6. Bound tool result size
        serialized = json.dumps(result_dict, default=str)
        if len(serialized) > MAX_RESULT_CHARS:
            result_dict = {
                "truncated": True,
                "preview": serialized[:MAX_RESULT_CHARS],
                "provenance": result_dict.get("provenance", []),
            }

        prov = result_dict.get("provenance", [])
        if isinstance(prov, str):
            prov = [prov]

        rec = ToolExecutionRecord(
            tool_name=tool_name,
            arguments=parsed_args.model_dump(mode="json"),
            result=result_dict,
            duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            provenance=list(prov),
            side_effect=tool.side_effect.value,
        )
        self._dedup_cache[key] = rec
        return rec
