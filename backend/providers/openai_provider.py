"""
OpenAI provider implementation.

Supports GPT-4o, GPT-4 Turbo, GPT-4o-mini with function calling.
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

OPENAI_API_URL = "https://api.openai.com/v1/chat/completions"


class OpenAIProvider(BaseProvider):

    @property
    def provider_name(self) -> str:
        return "openai"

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

        payload: dict[str, Any] = {
            "model": model,
            "messages": self._format_messages(messages),
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        if stop_sequences:
            payload["stop"] = stop_sequences

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.post(OPENAI_API_URL, json=payload, headers=headers)
            except httpx.TimeoutException:
                raise ProviderError(
                    f"OpenAI request timed out after {self.timeout}s",
                    provider="openai",
                    retryable=True,
                )
            except httpx.ConnectError as e:
                raise ProviderError(
                    f"Failed to connect to OpenAI API: {e}",
                    provider="openai",
                    retryable=True,
                )

        if response.status_code == 429:
            retry_after = response.headers.get("retry-after")
            raise RateLimitError(
                "OpenAI rate limit exceeded",
                provider="openai",
                retry_after=float(retry_after) if retry_after else None,
            )
        elif response.status_code in (401, 403):
            raise AuthenticationError(
                "OpenAI authentication failed — check your API key",
                provider="openai",
            )
        elif response.status_code != 200:
            body = response.text
            raise ProviderError(
                f"OpenAI API error {response.status_code}: {body}",
                provider="openai",
                status_code=response.status_code,
                retryable=response.status_code >= 500,
            )

        data = response.json()
        return self._parse_response(data, model)

    def format_tool_schema(self, tool_name: str, tool_spec: dict[str, Any]) -> dict[str, Any]:
        """Format tool as OpenAI function calling spec."""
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

    def _format_messages(self, messages: list[LLMMessage]) -> list[dict[str, Any]]:
        formatted = []
        for msg in messages:
            entry: dict[str, Any] = {
                "role": msg.role,
                "content": msg.content,
            }
            if msg.role == "tool" and msg.tool_call_id:
                entry["tool_call_id"] = msg.tool_call_id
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
            formatted.append(entry)
        return formatted

    def _parse_response(self, data: dict[str, Any], model: str) -> LLMResponse:
        choice = data["choices"][0]
        message = choice["message"]
        usage = data.get("usage", {})

        prompt_tokens = usage.get("prompt_tokens", 0)
        completion_tokens = usage.get("completion_tokens", 0)
        total_tokens = prompt_tokens + completion_tokens

        tool_calls = []
        if message.get("tool_calls"):
            for tc in message["tool_calls"]:
                func = tc["function"]
                try:
                    arguments = json.loads(func["arguments"])
                except (json.JSONDecodeError, TypeError):
                    arguments = {"raw": func.get("arguments", "")}

                tool_calls.append(
                    LLMToolCall(
                        id=tc["id"],
                        name=func["name"],
                        arguments=arguments,
                    )
                )

        return LLMResponse(
            content=message.get("content", "") or "",
            tool_calls=tool_calls,
            finish_reason=choice.get("finish_reason", "stop"),
            tokens_used=total_tokens,
            raw={
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "model": model,
                "estimated_cost": self.estimate_cost(model, prompt_tokens, completion_tokens),
            },
        )
