"""
Anthropic provider implementation.

Supports Claude Sonnet, Haiku, and Opus models with tool use.
"""

from __future__ import annotations

import json
import logging
import uuid
from typing import Any

import httpx

from backend.providers.base import (
    AuthenticationError,
    BaseProvider,
    ProviderError,
    RateLimitError,
)
from backend.schemas import LLMMessage, LLMResponse, LLMToolCall

logger = logging.getLogger(__name__)

ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"


class AnthropicProvider(BaseProvider):

    @property
    def provider_name(self) -> str:
        return "anthropic"

    async def complete(
        self,
        messages: list[LLMMessage],
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        tools: list[dict[str, Any]] | None = None,
        stop_sequences: list[str] | None = None,
    ) -> LLMResponse:
        model = self._resolve_model(model)
        max_tokens = self._resolve_max_tokens(max_tokens)

        system_prompt, api_messages = self._split_system_message(messages)

        payload: dict[str, Any] = {
            "model": model,
            "messages": api_messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }

        if system_prompt:
            payload["system"] = system_prompt

        if tools:
            payload["tools"] = tools

        if stop_sequences:
            payload["stop_sequences"] = stop_sequences

        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": ANTHROPIC_VERSION,
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.post(
                    ANTHROPIC_API_URL, json=payload, headers=headers
                )
            except httpx.TimeoutException:
                raise ProviderError(
                    f"Anthropic request timed out after {self.timeout}s",
                    provider="anthropic",
                    retryable=True,
                )
            except httpx.ConnectError as e:
                raise ProviderError(
                    f"Failed to connect to Anthropic API: {e}",
                    provider="anthropic",
                    retryable=True,
                )

        if response.status_code == 429:
            retry_after = response.headers.get("retry-after")
            raise RateLimitError(
                "Anthropic rate limit exceeded",
                provider="anthropic",
                retry_after=float(retry_after) if retry_after else None,
            )
        elif response.status_code in (401, 403):
            raise AuthenticationError(
                "Anthropic authentication failed — check your API key",
                provider="anthropic",
            )
        elif response.status_code != 200:
            body = response.text
            raise ProviderError(
                f"Anthropic API error {response.status_code}: {body}",
                provider="anthropic",
                status_code=response.status_code,
                retryable=response.status_code >= 500,
            )

        data = response.json()
        return self._parse_response(data, model)

    def format_tool_schema(self, tool_name: str, tool_spec: dict[str, Any]) -> dict[str, Any]:
        """Format tool as Anthropic tool use spec."""
        return {
            "name": tool_name,
            "description": tool_spec.get("description", ""),
            "input_schema": {
                "type": "object",
                "properties": tool_spec.get("parameters", {}),
                "required": tool_spec.get("required", []),
            },
        }

    def _split_system_message(
        self, messages: list[LLMMessage]
    ) -> tuple[str, list[dict[str, Any]]]:
        """Separate system message from conversation messages.

        Anthropic uses a top-level 'system' field instead of a system role message.
        """
        system_prompt = ""
        api_messages = []

        for msg in messages:
            if msg.role == "system":
                system_prompt = msg.content
                continue

            if msg.role == "tool":
                api_messages.append({
                    "role": "user",
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": msg.tool_call_id or "",
                            "content": msg.content,
                        }
                    ],
                })
            elif msg.tool_calls:
                content_blocks = []
                if msg.content:
                    content_blocks.append({"type": "text", "text": msg.content})
                for tc in msg.tool_calls:
                    content_blocks.append({
                        "type": "tool_use",
                        "id": tc.id,
                        "name": tc.name,
                        "input": tc.arguments,
                    })
                api_messages.append({
                    "role": "assistant",
                    "content": content_blocks,
                })
            else:
                api_messages.append({
                    "role": msg.role,
                    "content": msg.content,
                })

        return system_prompt, api_messages

    def _parse_response(self, data: dict[str, Any], model: str) -> LLMResponse:
        content_blocks = data.get("content", [])
        usage = data.get("usage", {})

        prompt_tokens = usage.get("input_tokens", 0)
        completion_tokens = usage.get("output_tokens", 0)
        total_tokens = prompt_tokens + completion_tokens

        text_parts = []
        tool_calls = []

        for block in content_blocks:
            if block["type"] == "text":
                text_parts.append(block["text"])
            elif block["type"] == "tool_use":
                tool_calls.append(
                    LLMToolCall(
                        id=block["id"],
                        name=block["name"],
                        arguments=block.get("input", {}),
                    )
                )

        stop_reason = data.get("stop_reason", "end_turn")
        finish_reason_map = {
            "end_turn": "stop",
            "tool_use": "tool_calls",
            "max_tokens": "length",
            "stop_sequence": "stop",
        }

        return LLMResponse(
            content="\n".join(text_parts),
            tool_calls=tool_calls,
            finish_reason=finish_reason_map.get(stop_reason, stop_reason),
            tokens_used=total_tokens,
            raw={
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "model": model,
                "estimated_cost": self.estimate_cost(model, prompt_tokens, completion_tokens),
            },
        )
