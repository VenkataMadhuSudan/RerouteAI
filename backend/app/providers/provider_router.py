"""Provider router with controlled retry, temporary cooldown, latency tracking, and fallback."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass

from app.config import Settings
from app.providers.gemini_provider import GeminiProvider
from app.providers.groq_provider import GroqProvider
from app.providers.llm_base import (
    LLMError,
    LLMInvalidRequestError,
    LLMMessage,
    LLMNotConfiguredError,
    LLMProvider,
    LLMRateLimitError,
    LLMResponse,
    LLMTimeoutError,
    LLMToolDeclaration,
    LLMUnavailableError,
    ProviderAvailabilityStatus,
)

logger = logging.getLogger("reroute_ai.providers")


@dataclass
class RouterCallResult:
    response: LLMResponse
    initial_provider_ms: float = 0.0
    retry_ms: float = 0.0
    fallback_ms: float = 0.0


class ProviderRouter:
    """Routes LLM calls to primary provider with bounded retries, cooldown, and optional fallback."""

    def __init__(
        self,
        *,
        primary: LLMProvider,
        fallback: LLMProvider | None = None,
        enable_fallback: bool = True,
        max_retries: int = 2,
        timeout_seconds: float = 20.0,
        cooldown_seconds: float = 60.0,
    ) -> None:
        self.primary = primary
        self.fallback = fallback
        self.enable_fallback = enable_fallback
        self.max_retries = max_retries
        self.timeout_seconds = timeout_seconds
        self.cooldown_seconds = cooldown_seconds
        self._cooldown_until: dict[str, float] = {}

    @classmethod
    def from_settings(cls, cfg: Settings) -> ProviderRouter:
        providers: dict[str, LLMProvider] = {
            "gemini": GeminiProvider(api_key=cfg.gemini_api_key, model=cfg.gemini_model),
            "groq": GroqProvider(api_key=cfg.groq_api_key, model=cfg.groq_model),
        }
        primary = providers.get(cfg.llm_provider, providers["gemini"])
        fallback = providers.get(cfg.llm_fallback_provider) if cfg.llm_fallback_provider != cfg.llm_provider else None
        return cls(
            primary=primary,
            fallback=fallback,
            enable_fallback=cfg.enable_llm_fallback,
            max_retries=cfg.llm_max_retries,
            timeout_seconds=cfg.llm_timeout_seconds,
        )

    def _in_cooldown(self, provider_name: str) -> bool:
        until = self._cooldown_until.get(provider_name, 0.0)
        return time.monotonic() < until

    def get_status_summary(self) -> dict[str, object]:
        """Return safe capability & configuration status without exposing credentials."""
        p_status = self.primary.status()
        f_status = self.fallback.status() if self.fallback else ProviderAvailabilityStatus.NOT_CONFIGURED
        any_available = (
            self.primary.is_configured()
            or (self.enable_fallback and self.fallback is not None and self.fallback.is_configured())
        )
        return {
            "ai_available": any_available,
            "fallback_enabled": self.enable_fallback,
            "primary": {
                "provider": self.primary.provider_name,
                "model": self.primary.model_name,
                "configured": self.primary.is_configured(),
                "status": p_status.value,
                "in_cooldown": self._in_cooldown(self.primary.provider_name),
            },
            "fallback": (
                {
                    "provider": self.fallback.provider_name,
                    "model": self.fallback.model_name,
                    "configured": self.fallback.is_configured(),
                    "status": f_status.value,
                    "in_cooldown": self._in_cooldown(self.fallback.provider_name),
                }
                if self.fallback
                else None
            ),
        }

    async def generate_with_metrics(
        self,
        messages: list[LLMMessage],
        tools: list[LLMToolDeclaration],
        *,
        deadline_monotonic: float | None = None,
    ) -> RouterCallResult:
        """Execute LLM generation with bounded retries, cooldown, and latency breakdown."""
        candidates: list[LLMProvider] = [self.primary]
        if self.enable_fallback and self.fallback is not None:
            candidates.append(self.fallback)

        initial_ms = 0.0
        retry_ms = 0.0
        fallback_ms = 0.0
        last_err: LLMError | None = None

        for idx, prov in enumerate(candidates):
            if not prov.is_configured():
                last_err = LLMNotConfiguredError(
                    f"Provider '{prov.provider_name}' is not configured.",
                    provider=prov.provider_name,
                )
                continue

            if idx == 0 and self._in_cooldown(prov.provider_name) and self.enable_fallback and self.fallback is not None and self.fallback.is_configured():
                logger.info("Skipping primary provider '%s' during active cooldown.", prov.provider_name)
                continue

            attempts = 1 + (self.max_retries if idx == 0 else 1)
            for attempt in range(attempts):
                remaining = (
                    deadline_monotonic - time.monotonic()
                    if deadline_monotonic is not None
                    else self.timeout_seconds
                )
                if remaining <= 0.2:
                    raise LLMTimeoutError("Total orchestration deadline exceeded.", provider=prov.provider_name)

                call_timeout = min(self.timeout_seconds, remaining)
                call_start = time.monotonic()
                try:
                    resp = await prov.generate(messages, tools, timeout_seconds=call_timeout)
                    dur_ms = round((time.monotonic() - call_start) * 1000.0, 2)
                    if idx == 0:
                        if attempt == 0:
                            initial_ms += dur_ms
                        else:
                            retry_ms += dur_ms
                    else:
                        fallback_ms += dur_ms
                    self._cooldown_until.pop(prov.provider_name, None)
                    return RouterCallResult(
                        response=resp,
                        initial_provider_ms=round(initial_ms, 2),
                        retry_ms=round(retry_ms, 2),
                        fallback_ms=round(fallback_ms, 2),
                    )
                except LLMInvalidRequestError as exc:
                    dur_ms = round((time.monotonic() - call_start) * 1000.0, 2)
                    if idx == 0:
                        initial_ms += dur_ms
                    else:
                        fallback_ms += dur_ms
                    last_err = exc
                    # If 404 model not found or invalid request on primary, allow fallback if configured,
                    # otherwise raise immediately without retrying the same bad request.
                    if exc.allow_fallback and idx == 0 and self.enable_fallback and self.fallback is not None and self.fallback.is_configured():
                        logger.warning("Primary provider '%s' rejected request (%s); falling back.", prov.provider_name, exc)
                        break
                    raise
                except (LLMRateLimitError, LLMTimeoutError, LLMUnavailableError) as exc:
                    dur_ms = round((time.monotonic() - call_start) * 1000.0, 2)
                    if idx == 0:
                        if attempt == 0:
                            initial_ms += dur_ms
                        else:
                            retry_ms += dur_ms
                    else:
                        fallback_ms += dur_ms
                    last_err = exc
                    logger.warning(
                        "Provider '%s' attempt %d/%d failed (%s); retryable=%s",
                        prov.provider_name,
                        attempt + 1,
                        attempts,
                        type(exc).__name__,
                        exc.retryable,
                    )
                    if isinstance(exc, LLMRateLimitError):
                        self._cooldown_until[prov.provider_name] = time.monotonic() + self.cooldown_seconds
                        break
                    if attempt + 1 < attempts:
                        backoff = min(1.0 * (attempt + 1), max(0.1, remaining - 0.5))
                        if backoff > 0:
                            await asyncio.sleep(backoff)
                            if idx == 0:
                                retry_ms += round(backoff * 1000.0, 2)
                    else:
                        self._cooldown_until[prov.provider_name] = time.monotonic() + self.cooldown_seconds

        if last_err is not None:
            raise last_err
        raise LLMNotConfiguredError("No AI provider is configured.", provider="none")

    async def generate(
        self,
        messages: list[LLMMessage],
        tools: list[LLMToolDeclaration],
        *,
        deadline_monotonic: float | None = None,
    ) -> LLMResponse:
        res = await self.generate_with_metrics(messages, tools, deadline_monotonic=deadline_monotonic)
        return res.response
