"""
Abstract base class for LLM providers.

All providers must implement the complete() and get_tool_schema() methods.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import Any

from backend.schemas import LLMMessage, LLMResponse, ProviderUsage

logger = logging.getLogger(__name__)


# Cost per 1M tokens — used for usage estimation
MODEL_COSTS: dict[str, dict[str, float]] = {
    "gpt-4o": {"input": 2.50, "output": 10.00},
    "gpt-4o-mini": {"input": 0.15, "output": 0.60},
    "gpt-4-turbo": {"input": 10.00, "output": 30.00},
    "claude-sonnet-4-6": {"input": 3.00, "output": 15.00},
    "claude-haiku-4-5-20251001": {"input": 0.80, "output": 4.00},
    "claude-opus-4-6": {"input": 15.00, "output": 75.00},
}


class BaseProvider(ABC):
    """Abstract LLM provider interface."""

    def __init__(self, api_key: str = "", default_model: str = "", **kwargs):
        self.api_key = api_key
        self.default_model = default_model
        self.timeout = kwargs.get("timeout", 60)
        self.max_tokens = kwargs.get("max_tokens", 4096)

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Unique provider identifier."""
        ...

    @abstractmethod
    async def complete(
        self,
        messages: list[LLMMessage],
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        tools: list[dict[str, Any]] | None = None,
        stop_sequences: list[str] | None = None,
    ) -> LLMResponse:
        """Send a completion request to the LLM."""
        ...

    @abstractmethod
    def format_tool_schema(self, tool_name: str, tool_spec: dict[str, Any]) -> dict[str, Any]:
        """Format a tool specification for this provider's API."""
        ...

    def estimate_cost(
        self,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
    ) -> float:
        """Estimate cost in USD for a given token count."""
        costs = MODEL_COSTS.get(model, {"input": 0.0, "output": 0.0})
        input_cost = (prompt_tokens / 1_000_000) * costs["input"]
        output_cost = (completion_tokens / 1_000_000) * costs["output"]
        return round(input_cost + output_cost, 6)

    def _resolve_model(self, model: str | None) -> str:
        return model or self.default_model

    def _resolve_max_tokens(self, max_tokens: int | None) -> int:
        return max_tokens or self.max_tokens


class ProviderError(Exception):
    """Raised when a provider API call fails."""

    def __init__(
        self,
        message: str,
        provider: str = "",
        status_code: int | None = None,
        retryable: bool = False,
    ):
        super().__init__(message)
        self.provider = provider
        self.status_code = status_code
        self.retryable = retryable


class RateLimitError(ProviderError):
    """Raised on 429 Too Many Requests."""

    def __init__(self, message: str, provider: str = "", retry_after: float | None = None):
        super().__init__(message, provider=provider, status_code=429, retryable=True)
        self.retry_after = retry_after


class AuthenticationError(ProviderError):
    """Raised on 401/403 authentication failures."""

    def __init__(self, message: str, provider: str = ""):
        super().__init__(message, provider=provider, status_code=401, retryable=False)
