"""
Core agent execution engine.

Orchestrates multi-step LLM reasoning with tool calling,
observation loops, memory integration, and retry logic.
"""

from __future__ import annotations

import asyncio
import logging
import time
import traceback
from datetime import datetime, timezone
from typing import Any, AsyncGenerator

from backend.config import get_settings
from backend.database import Database, RunStatus, StepType
from backend.providers import BaseProvider, ProviderError, create_provider
from backend.schemas import LLMMessage, LLMResponse, LLMToolCall
from backend.tools.registry import ToolRegistry, ToolResult, get_tool_registry

logger = logging.getLogger(__name__)


class ExecutionError(Exception):
    """Raised when an agent execution fails unrecoverably."""
    pass


class StepEvent:
    """An event emitted during agent execution for streaming."""

    def __init__(
        self,
        step_number: int,
        step_type: str,
        content: str = "",
        tool_name: str | None = None,
        tool_input: dict[str, Any] | None = None,
        tool_output: str | None = None,
        tokens_used: int = 0,
        duration_ms: int | None = None,
    ):
        self.step_number = step_number
        self.step_type = step_type
        self.content = content
        self.tool_name = tool_name
        self.tool_input = tool_input
        self.tool_output = tool_output
        self.tokens_used = tokens_used
        self.duration_ms = duration_ms

    def to_dict(self) -> dict[str, Any]:
        return {
            "step_number": self.step_number,
            "step_type": self.step_type,
            "content": self.content,
            "tool_name": self.tool_name,
            "tool_input": self.tool_input,
            "tool_output": self.tool_output,
            "tokens_used": self.tokens_used,
            "duration_ms": self.duration_ms,
        }


class AgentEngine:
    """
    Core execution engine for running agents.

    Handles the think → act → observe loop:
    1. Send conversation to LLM
    2. If LLM returns tool calls, execute them and feed results back
    3. If LLM returns a final answer, stop
    4. Retry on transient failures with exponential backoff
    """

    def __init__(
        self,
        db: Database,
        tool_registry: ToolRegistry | None = None,
    ):
        self.db = db
        self.tools = tool_registry or get_tool_registry()
        self._active_runs: dict[str, bool] = {}  # run_id -> is_running
        self._settings = get_settings()

    async def execute(
        self,
        run_id: str,
        agent_id: str,
        task: str,
        system_prompt: str,
        provider_name: str,
        model: str,
        tool_names: list[str],
        max_steps: int | None = None,
        temperature: float | None = None,
    ) -> dict[str, Any]:
        """Execute an agent run synchronously (non-streaming)."""
        events = []
        async for event in self.execute_stream(
            run_id=run_id,
            agent_id=agent_id,
            task=task,
            system_prompt=system_prompt,
            provider_name=provider_name,
            model=model,
            tool_names=tool_names,
            max_steps=max_steps,
            temperature=temperature,
        ):
            events.append(event)

        run = await self.db.get_run(run_id)
        run["steps"] = await self.db.get_steps(run_id)
        return run

    async def execute_stream(
        self,
        run_id: str,
        agent_id: str,
        task: str,
        system_prompt: str,
        provider_name: str,
        model: str,
        tool_names: list[str],
        max_steps: int | None = None,
        temperature: float | None = None,
    ) -> AsyncGenerator[StepEvent, None]:
        """Execute an agent run with streaming step events."""
        settings = self._settings
        max_steps = max_steps or settings.engine.max_steps
        temperature = temperature if temperature is not None else settings.engine.default_temperature

        self._active_runs[run_id] = True
        start_time = time.monotonic()

        # Mark run as started
        await self.db.update_run(run_id, {
            "status": RunStatus.RUNNING,
            "started_at": datetime.now(timezone.utc).isoformat(),
        })

        # Build provider and tool schemas
        provider = create_provider(provider_name)
        formatted_tools = self.tools.get_tools_for_provider(tool_names, provider_name) if tool_names else None

        # Initialize conversation
        messages: list[LLMMessage] = [
            LLMMessage(role="system", content=system_prompt),
            LLMMessage(role="user", content=task),
        ]

        total_tokens = 0
        total_cost = 0.0
        step_count = 0
        final_result = None
        error_message = None

        try:
            for step_idx in range(max_steps):
                if not self._active_runs.get(run_id, False):
                    error_message = "Run cancelled by user"
                    await self.db.update_run(run_id, {"status": RunStatus.CANCELLED})
                    break

                step_count = step_idx + 1
                step_start = time.monotonic()

                # Call LLM with retry logic
                response = await self._call_with_retry(
                    provider=provider,
                    messages=messages,
                    model=model,
                    temperature=temperature,
                    tools=formatted_tools,
                )

                step_duration = int((time.monotonic() - step_start) * 1000)
                total_tokens += response.tokens_used
                total_cost += response.raw.get("estimated_cost", 0.0)

                # Process response
                if response.has_tool_calls:
                    # Record the thought/reasoning before tool calls
                    if response.content:
                        thought_event = StepEvent(
                            step_number=step_count,
                            step_type=StepType.THOUGHT,
                            content=response.content,
                            tokens_used=response.tokens_used,
                            duration_ms=step_duration,
                        )
                        await self._persist_step(run_id, thought_event)
                        yield thought_event

                    # Record tool call as assistant message
                    messages.append(LLMMessage(
                        role="assistant",
                        content=response.content,
                        tool_calls=response.tool_calls,
                    ))

                    # Execute each tool call
                    for tc in response.tool_calls:
                        step_count += 1
                        tool_event = await self._execute_tool_call(
                            run_id=run_id,
                            step_number=step_count,
                            tool_call=tc,
                        )
                        yield tool_event

                        # Add tool result to conversation
                        messages.append(LLMMessage(
                            role="tool",
                            content=tool_event.tool_output or "",
                            tool_call_id=tc.id,
                        ))

                else:
                    # No tool calls — this is the final answer
                    final_event = StepEvent(
                        step_number=step_count,
                        step_type=StepType.FINAL_ANSWER,
                        content=response.content,
                        tokens_used=response.tokens_used,
                        duration_ms=step_duration,
                    )
                    await self._persist_step(run_id, final_event)
                    yield final_event

                    final_result = response.content
                    break

            # If we hit max steps without a final answer
            if final_result is None and error_message is None:
                error_message = f"Agent reached maximum step limit ({max_steps})"
                final_result = messages[-1].content if messages else ""

        except ExecutionError as e:
            error_message = str(e)
            logger.error(f"Run {run_id} execution error: {e}")
            error_event = StepEvent(
                step_number=step_count + 1,
                step_type=StepType.ERROR,
                content=str(e),
            )
            await self._persist_step(run_id, error_event)
            yield error_event

        except Exception as e:
            error_message = f"Unexpected error: {e}"
            logger.error(f"Run {run_id} unexpected error: {traceback.format_exc()}")
            error_event = StepEvent(
                step_number=step_count + 1,
                step_type=StepType.ERROR,
                content=error_message,
            )
            await self._persist_step(run_id, error_event)
            yield error_event

        finally:
            self._active_runs.pop(run_id, None)
            elapsed = int((time.monotonic() - start_time) * 1000)
            status = (
                RunStatus.FAILED if error_message
                else RunStatus.COMPLETED
            )

            await self.db.update_run(run_id, {
                "status": status,
                "result": final_result,
                "error": error_message,
                "total_steps": step_count,
                "total_tokens": total_tokens,
                "total_cost": round(total_cost, 6),
                "duration_ms": elapsed,
                "completed_at": datetime.now(timezone.utc).isoformat(),
            })

    async def cancel(self, run_id: str) -> bool:
        """Cancel a running execution."""
        if run_id in self._active_runs:
            self._active_runs[run_id] = False
            return True
        return False

    def is_running(self, run_id: str) -> bool:
        """Check if a run is currently active."""
        return self._active_runs.get(run_id, False)

    # ── Internal Methods ────────────────────────────────────

    async def _call_with_retry(
        self,
        provider: BaseProvider,
        messages: list[LLMMessage],
        model: str,
        temperature: float,
        tools: list[dict[str, Any]] | None,
    ) -> LLMResponse:
        """Call provider with exponential backoff on transient errors."""
        settings = self._settings
        max_attempts = settings.engine.retry_attempts
        backoff_base = settings.engine.retry_backoff_base
        max_delay = settings.engine.retry_max_delay

        last_error = None

        for attempt in range(max_attempts):
            try:
                response = await asyncio.wait_for(
                    provider.complete(
                        messages=messages,
                        model=model,
                        temperature=temperature,
                        tools=tools,
                    ),
                    timeout=settings.engine.step_timeout,
                )
                return response

            except asyncio.TimeoutError:
                last_error = ProviderError(
                    f"LLM call timed out after {settings.engine.step_timeout}s",
                    provider=provider.provider_name,
                    retryable=True,
                )
            except ProviderError as e:
                last_error = e
                if not e.retryable:
                    raise ExecutionError(
                        f"Provider error (non-retryable): {e}"
                    )

            # Exponential backoff
            delay = min(backoff_base ** attempt, max_delay)
            logger.warning(
                f"Retry {attempt + 1}/{max_attempts} after {delay:.1f}s "
                f"(error: {last_error})"
            )
            await asyncio.sleep(delay)

        raise ExecutionError(
            f"All {max_attempts} retry attempts failed. Last error: {last_error}"
        )

    async def _execute_tool_call(
        self,
        run_id: str,
        step_number: int,
        tool_call: LLMToolCall,
    ) -> StepEvent:
        """Execute a single tool call and return the step event."""
        tool_start = time.monotonic()

        # Record the tool call request
        call_event = StepEvent(
            step_number=step_number,
            step_type=StepType.TOOL_CALL,
            content=f"Calling {tool_call.name}",
            tool_name=tool_call.name,
            tool_input=tool_call.arguments,
        )
        await self._persist_step(run_id, call_event)

        # Execute the tool
        try:
            result = await self.tools.execute_tool(
                tool_call.name, tool_call.arguments
            )
            tool_output = result.output if result.success else f"Error: {result.error}"
        except Exception as e:
            logger.error(f"Tool {tool_call.name} failed: {e}")
            tool_output = f"Tool execution failed: {e}"

        tool_duration = int((time.monotonic() - tool_start) * 1000)

        # Record the tool result
        result_event = StepEvent(
            step_number=step_number,
            step_type=StepType.TOOL_RESULT,
            content=tool_output[:5000],  # Truncate very long outputs
            tool_name=tool_call.name,
            tool_input=tool_call.arguments,
            tool_output=tool_output[:5000],
            duration_ms=tool_duration,
        )
        await self._persist_step(run_id, result_event)
        return result_event

    async def _persist_step(self, run_id: str, event: StepEvent):
        """Save a step event to the database."""
        await self.db.create_step(
            run_id=run_id,
            step_number=event.step_number,
            step_type=event.step_type,
            content=event.content,
            tool_name=event.tool_name,
            tool_input=event.tool_input,
            tool_output=event.tool_output,
            tokens_used=event.tokens_used,
            duration_ms=event.duration_ms,
        )


# Global engine singleton
_engine: AgentEngine | None = None


async def get_engine() -> AgentEngine:
    """Get or create the global agent engine."""
    global _engine
    if _engine is None:
        from backend.database import get_database
        db = await get_database()
        _engine = AgentEngine(db)
    return _engine
