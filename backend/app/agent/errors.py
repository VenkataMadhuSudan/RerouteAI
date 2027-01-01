"""Typed errors for the Agentic AI orchestration layer."""

from __future__ import annotations


class AgentError(Exception):
    """Base error for agent orchestration."""


class ToolNotAllowedError(AgentError):
    """Raised when the model requests a tool not in the strict allowlist."""


class ToolValidationError(AgentError):
    """Raised when model-supplied tool arguments fail Pydantic validation."""


class ToolExecutionError(AgentError):
    """Raised when a backend tool fails during execution."""


class OrchestrationTimeoutError(AgentError):
    """Raised when the total orchestration deadline is exceeded."""
