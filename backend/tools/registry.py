"""
Tool registry — manages available tools and provides lookup by name.
"""

from __future__ import annotations

import logging
from typing import Any

from backend.tools.base import BaseTool, ToolError, ToolResult
from backend.tools.builtin import (
    CalculatorTool,
    CodeExecutorTool,
    FileOpsTool,
    JSONQueryTool,
    WebSearchTool,
)

logger = logging.getLogger(__name__)


class ToolRegistry:
    """Central registry for all available tools."""

    def __init__(self):
        self._tools: dict[str, BaseTool] = {}
        self._register_builtins()

    def _register_builtins(self):
        """Register all built-in tools."""
        builtins = [
            CalculatorTool(),
            WebSearchTool(),
            CodeExecutorTool(),
            FileOpsTool(),
            JSONQueryTool(),
        ]
        for tool in builtins:
            self.register(tool)

    def register(self, tool: BaseTool):
        """Register a tool instance."""
        if tool.name in self._tools:
            logger.warning(f"Overwriting existing tool: {tool.name}")
        self._tools[tool.name] = tool
        logger.debug(f"Registered tool: {tool.name}")

    def unregister(self, name: str) -> bool:
        """Remove a tool by name. Returns True if found and removed."""
        if name in self._tools:
            del self._tools[name]
            return True
        return False

    def get(self, name: str) -> BaseTool:
        """Get a tool by name. Raises ToolError if not found."""
        tool = self._tools.get(name)
        if tool is None:
            available = ", ".join(sorted(self._tools.keys()))
            raise ToolError(
                f"Tool '{name}' not found. Available tools: {available}",
                tool_name=name,
            )
        return tool

    def get_many(self, names: list[str]) -> list[BaseTool]:
        """Get multiple tools by name. Raises on first missing tool."""
        return [self.get(name) for name in names]

    def has(self, name: str) -> bool:
        """Check if a tool is registered."""
        return name in self._tools

    def list_tools(self) -> list[dict[str, Any]]:
        """Return specs for all registered tools."""
        return [
            {
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.parameters,
                "category": tool.category,
            }
            for tool in sorted(self._tools.values(), key=lambda t: t.name)
        ]

    def list_names(self) -> list[str]:
        """Return sorted list of tool names."""
        return sorted(self._tools.keys())

    def get_tools_for_provider(
        self,
        tool_names: list[str],
        provider_name: str,
    ) -> list[dict[str, Any]]:
        """Format tool specs for a specific LLM provider."""
        from backend.providers import create_provider

        provider = create_provider(provider_name)
        formatted = []
        for name in tool_names:
            tool = self.get(name)
            spec = tool.get_spec()
            formatted.append(provider.format_tool_schema(name, spec))
        return formatted

    async def execute_tool(self, name: str, arguments: dict[str, Any]) -> ToolResult:
        """Execute a tool by name with given arguments."""
        tool = self.get(name)
        return await tool.safe_execute(**arguments)

    @property
    def count(self) -> int:
        return len(self._tools)

    def __contains__(self, name: str) -> bool:
        return name in self._tools

    def __len__(self) -> int:
        return len(self._tools)


# Global singleton
_registry: ToolRegistry | None = None


def get_tool_registry() -> ToolRegistry:
    global _registry
    if _registry is None:
        _registry = ToolRegistry()
    return _registry


__all__ = [
    "BaseTool",
    "ToolError",
    "ToolResult",
    "ToolRegistry",
    "get_tool_registry",
    "CalculatorTool",
    "WebSearchTool",
    "CodeExecutorTool",
    "FileOpsTool",
    "JSONQueryTool",
]
