"""
Abstract base class for agent tools.

Tools extend agent capabilities by providing structured access to
external systems, computations, and data sources.
"""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from typing import Any

logger = logging.getLogger(__name__)


class ToolError(Exception):
    """Raised when a tool execution fails."""

    def __init__(self, message: str, tool_name: str = "", retryable: bool = False):
        super().__init__(message)
        self.tool_name = tool_name
        self.retryable = retryable


class ToolResult:
    """Structured result from a tool execution."""

    def __init__(
        self,
        output: str,
        success: bool = True,
        error: str | None = None,
        metadata: dict[str, Any] | None = None,
    ):
        self.output = output
        self.success = success
        self.error = error
        self.metadata = metadata or {}

    def to_dict(self) -> dict[str, Any]:
        return {
            "output": self.output,
            "success": self.success,
            "error": self.error,
            "metadata": self.metadata,
        }

    def __str__(self) -> str:
        if self.success:
            return self.output
        return f"Error: {self.error or self.output}"


class BaseTool(ABC):
    """Abstract base for all agent tools."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique tool identifier."""
        ...

    @property
    @abstractmethod
    def description(self) -> str:
        """Human-readable description of what the tool does."""
        ...

    @property
    @abstractmethod
    def parameters(self) -> dict[str, Any]:
        """JSON Schema for tool parameters."""
        ...

    @property
    def required_params(self) -> list[str]:
        """List of required parameter names."""
        return []

    @property
    def category(self) -> str:
        """Tool category for organization."""
        return "general"

    @abstractmethod
    async def execute(self, **kwargs) -> ToolResult:
        """Execute the tool with the given arguments."""
        ...

    async def safe_execute(self, **kwargs) -> ToolResult:
        """Execute with error handling and timing."""
        start = time.monotonic()
        try:
            self._validate_params(kwargs)
            result = await self.execute(**kwargs)
            elapsed_ms = int((time.monotonic() - start) * 1000)
            result.metadata["duration_ms"] = elapsed_ms
            logger.info(
                f"Tool '{self.name}' executed in {elapsed_ms}ms — "
                f"success={result.success}"
            )
            return result
        except ToolError:
            raise
        except Exception as e:
            elapsed_ms = int((time.monotonic() - start) * 1000)
            logger.error(f"Tool '{self.name}' failed after {elapsed_ms}ms: {e}")
            return ToolResult(
                output="",
                success=False,
                error=str(e),
                metadata={"duration_ms": elapsed_ms},
            )

    def _validate_params(self, kwargs: dict[str, Any]):
        """Validate required parameters are present."""
        missing = [p for p in self.required_params if p not in kwargs]
        if missing:
            raise ToolError(
                f"Missing required parameters: {missing}",
                tool_name=self.name,
            )

    def get_spec(self) -> dict[str, Any]:
        """Return the full tool specification."""
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters,
            "required": self.required_params,
            "category": self.category,
        }
