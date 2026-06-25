"""
Mock LLM provider for testing and development.

Returns deterministic responses that simulate realistic agent behavior
including tool calls, multi-step reasoning, and final answers.
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
import uuid
from typing import Any

from backend.providers.base import BaseProvider
from backend.schemas import LLMMessage, LLMResponse, LLMToolCall

logger = logging.getLogger(__name__)


# Pre-defined response patterns for different scenarios
THOUGHT_TEMPLATES = [
    "Let me analyze this step by step. First, I need to understand what's being asked.",
    "I'll break this problem down into smaller parts to tackle it systematically.",
    "Looking at this task, I should start by gathering the necessary information.",
    "This requires a methodical approach. Let me consider the key factors.",
    "To solve this effectively, I need to identify the core requirements first.",
]

TOOL_CALL_PATTERNS: dict[str, list[dict[str, Any]]] = {
    "calculator": [
        {"expression": "42 * 17 + 3.14", "description": "Computing the requested value"},
        {"expression": "sqrt(144) + log(100)", "description": "Mathematical calculation"},
        {"expression": "2**10 - 512", "description": "Power computation with subtraction"},
    ],
    "web_search": [
        {"query": "latest developments in machine learning 2024", "max_results": 3},
        {"query": "best practices for API design", "max_results": 5},
        {"query": "Python async programming patterns", "max_results": 3},
    ],
    "code_executor": [
        {
            "language": "python",
            "code": "import json\ndata = {'result': 42, 'status': 'success'}\nprint(json.dumps(data, indent=2))",
        },
        {
            "language": "python",
            "code": "def fibonacci(n):\n    a, b = 0, 1\n    for _ in range(n):\n        a, b = b, a + b\n    return a\n\nprint(fibonacci(10))",
        },
    ],
    "json_query": [
        {"data_key": "results", "query_path": "$.items[*].name", "description": "Extract names"},
        {"data_key": "config", "query_path": "$.settings.enabled", "description": "Check settings"},
    ],
    "file_ops": [
        {"operation": "read", "path": "./workspace/data.json"},
        {"operation": "write", "path": "./workspace/output.txt", "content": "Analysis complete."},
    ],
}

FINAL_ANSWER_TEMPLATES = [
    "Based on my analysis, here's what I found:\n\n{summary}\n\nKey takeaways:\n1. The data shows a clear pattern of improvement\n2. There are opportunities for optimization in the current approach\n3. I recommend focusing on the identified bottlenecks first",
    "After thorough investigation, I can provide the following answer:\n\n{summary}\n\nThis conclusion is supported by the calculations and research conducted in the previous steps.",
    "Here is the complete solution:\n\n{summary}\n\nI've verified this through multiple approaches and the results are consistent.",
]


class MockProvider(BaseProvider):
    """Mock provider for testing agent workflows without real API calls."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.latency = kwargs.get("latency", 0.1)
        self._call_count = 0
        self._available_tools: list[str] = []

    @property
    def provider_name(self) -> str:
        return "mock"

    async def complete(
        self,
        messages: list[LLMMessage],
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        tools: list[dict[str, Any]] | None = None,
        stop_sequences: list[str] | None = None,
    ) -> LLMResponse:
        # Simulate network latency
        await asyncio.sleep(self.latency)
        self._call_count += 1

        if tools:
            self._available_tools = [
                t.get("function", {}).get("name", t.get("name", ""))
                for t in tools
            ]

        # Determine response strategy based on conversation state
        strategy = self._determine_strategy(messages, tools)

        if strategy == "tool_call":
            return self._generate_tool_call_response(messages)
        elif strategy == "final_answer":
            return self._generate_final_answer(messages)
        else:
            return self._generate_thought_response(messages)

    def format_tool_schema(self, tool_name: str, tool_spec: dict[str, Any]) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": tool_name,
                "description": tool_spec.get("description", ""),
                "parameters": {
                    "type": "object",
                    "properties": tool_spec.get("parameters", {}),
                    "required": tool_spec.get("required", []),
                },
            },
        }

    def _determine_strategy(
        self,
        messages: list[LLMMessage],
        tools: list[dict[str, Any]] | None,
    ) -> str:
        """Decide whether to think, call a tool, or give a final answer."""
        assistant_msgs = [m for m in messages if m.role == "assistant"]
        tool_results = [m for m in messages if m.role == "tool"]

        num_assistant = len(assistant_msgs)
        num_tool_results = len(tool_results)

        # First response: always think
        if num_assistant == 0:
            return "thought"

        # After a thought, make a tool call if tools are available
        if tools and num_assistant == 1 and num_tool_results == 0:
            return "tool_call"

        # After tool result, sometimes call another tool, sometimes conclude
        if num_tool_results > 0 and num_assistant <= 3:
            if random.random() < 0.3 and tools:
                return "tool_call"
            return "final_answer"

        # After multiple rounds, wrap up
        if num_assistant >= 3:
            return "final_answer"

        return "thought"

    def _generate_thought_response(self, messages: list[LLMMessage]) -> LLMResponse:
        task = self._extract_task(messages)
        thought = random.choice(THOUGHT_TEMPLATES)
        thought += f"\n\nThe user is asking: {task[:200]}"

        tokens = len(thought.split()) * 2  # rough estimate
        return LLMResponse(
            content=thought,
            tool_calls=[],
            finish_reason="stop",
            tokens_used=tokens,
            raw={"mock": True, "call_count": self._call_count},
        )

    def _generate_tool_call_response(self, messages: list[LLMMessage]) -> LLMResponse:
        # Pick a tool from available ones
        tool_name = "calculator"
        if self._available_tools:
            tool_name = random.choice(self._available_tools)

        # Get matching arguments or use generic ones
        patterns = TOOL_CALL_PATTERNS.get(tool_name, [])
        if patterns:
            arguments = random.choice(patterns)
        else:
            arguments = {"input": "test_value"}

        tool_call = LLMToolCall(
            id=f"call_{uuid.uuid4().hex[:8]}",
            name=tool_name,
            arguments=arguments,
        )

        thinking = f"I'll use the {tool_name} tool to help with this task."

        return LLMResponse(
            content=thinking,
            tool_calls=[tool_call],
            finish_reason="tool_calls",
            tokens_used=50,
            raw={"mock": True, "call_count": self._call_count},
        )

    def _generate_final_answer(self, messages: list[LLMMessage]) -> LLMResponse:
        task = self._extract_task(messages)
        summary = f"Regarding the task '{task[:100]}...', I've completed the analysis."

        template = random.choice(FINAL_ANSWER_TEMPLATES)
        answer = template.format(summary=summary)

        tokens = len(answer.split()) * 2
        return LLMResponse(
            content=answer,
            tool_calls=[],
            finish_reason="stop",
            tokens_used=tokens,
            raw={"mock": True, "call_count": self._call_count},
        )

    def _extract_task(self, messages: list[LLMMessage]) -> str:
        for msg in messages:
            if msg.role == "user":
                return msg.content
        return "unknown task"

    def reset(self):
        """Reset call counter for testing."""
        self._call_count = 0
        self._available_tools = []
