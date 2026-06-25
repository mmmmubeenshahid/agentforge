"""
Agent planner — decomposes complex tasks into sub-tasks.

Supports supervisor-based multi-agent delegation where a planner
agent can create sub-plans and delegate to specialized agents.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from backend.schemas import LLMMessage, LLMResponse

logger = logging.getLogger(__name__)


class SubTaskStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class SubTask:
    """A discrete unit of work within a larger plan."""
    id: str
    description: str
    agent_id: str | None = None  # delegate to specific agent
    tools: list[str] = field(default_factory=list)
    dependencies: list[str] = field(default_factory=list)  # sub-task IDs
    status: SubTaskStatus = SubTaskStatus.PENDING
    result: str | None = None
    error: str | None = None
    priority: int = 0  # higher = more important

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "description": self.description,
            "agent_id": self.agent_id,
            "tools": self.tools,
            "dependencies": self.dependencies,
            "status": self.status.value,
            "result": self.result,
            "error": self.error,
            "priority": self.priority,
        }


@dataclass
class Plan:
    """A structured plan for completing a complex task."""
    task: str
    sub_tasks: list[SubTask] = field(default_factory=list)
    context: dict[str, Any] = field(default_factory=dict)

    @property
    def is_complete(self) -> bool:
        return all(
            st.status in (SubTaskStatus.COMPLETED, SubTaskStatus.SKIPPED)
            for st in self.sub_tasks
        )

    @property
    def has_failures(self) -> bool:
        return any(st.status == SubTaskStatus.FAILED for st in self.sub_tasks)

    @property
    def pending_tasks(self) -> list[SubTask]:
        return [st for st in self.sub_tasks if st.status == SubTaskStatus.PENDING]

    @property
    def ready_tasks(self) -> list[SubTask]:
        """Tasks whose dependencies are all completed."""
        completed_ids = {
            st.id for st in self.sub_tasks
            if st.status in (SubTaskStatus.COMPLETED, SubTaskStatus.SKIPPED)
        }
        return [
            st for st in self.sub_tasks
            if st.status == SubTaskStatus.PENDING
            and all(dep in completed_ids for dep in st.dependencies)
        ]

    def get_task(self, task_id: str) -> SubTask | None:
        for st in self.sub_tasks:
            if st.id == task_id:
                return st
        return None

    def update_task(self, task_id: str, status: SubTaskStatus, result: str | None = None, error: str | None = None):
        task = self.get_task(task_id)
        if task:
            task.status = status
            if result:
                task.result = result
            if error:
                task.error = error

    def to_dict(self) -> dict[str, Any]:
        return {
            "task": self.task,
            "sub_tasks": [st.to_dict() for st in self.sub_tasks],
            "context": self.context,
            "is_complete": self.is_complete,
            "has_failures": self.has_failures,
            "progress": self._progress_summary(),
        }

    def _progress_summary(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for st in self.sub_tasks:
            counts[st.status.value] = counts.get(st.status.value, 0) + 1
        counts["total"] = len(self.sub_tasks)
        return counts


PLANNER_SYSTEM_PROMPT = """You are a task planning assistant. Given a complex task,
break it down into concrete, actionable sub-tasks.

Respond with a JSON array of sub-tasks. Each sub-task should have:
- "id": short unique identifier (e.g., "t1", "t2")
- "description": clear, actionable description
- "tools": list of tool names that would be useful (from available tools)
- "dependencies": list of sub-task IDs that must complete first
- "priority": integer 0-10 (higher = more important)

Rules:
- Keep sub-tasks focused and atomic
- Order dependencies logically
- Use 3-8 sub-tasks for most problems
- Each sub-task should be completable in a single agent run

Respond ONLY with the JSON array, no other text."""


class Planner:
    """
    Decomposes complex tasks into structured plans.

    Uses an LLM to analyze a task and break it into sub-tasks with
    dependencies, then manages execution order.
    """

    def __init__(self, provider=None):
        self._provider = provider

    async def create_plan(
        self,
        task: str,
        available_tools: list[str] | None = None,
        available_agents: list[dict[str, Any]] | None = None,
    ) -> Plan:
        """Create a plan by asking the LLM to decompose the task."""
        if self._provider is None:
            # Fallback: create a simple single-task plan
            return self._create_simple_plan(task, available_tools)

        context_parts = [f"Task: {task}"]
        if available_tools:
            context_parts.append(f"Available tools: {', '.join(available_tools)}")
        if available_agents:
            agent_info = [f"- {a['name']} ({a['id']}): {a.get('system_prompt', '')[:100]}"
                          for a in available_agents]
            context_parts.append(f"Available agents:\n" + "\n".join(agent_info))

        messages = [
            LLMMessage(role="system", content=PLANNER_SYSTEM_PROMPT),
            LLMMessage(role="user", content="\n\n".join(context_parts)),
        ]

        try:
            response = await self._provider.complete(
                messages=messages,
                temperature=0.3,
                max_tokens=2000,
            )
            return self._parse_plan(task, response.content, available_tools)
        except Exception as e:
            logger.warning(f"Planning failed, using simple plan: {e}")
            return self._create_simple_plan(task, available_tools)

    def _parse_plan(
        self, task: str, llm_output: str, available_tools: list[str] | None
    ) -> Plan:
        """Parse LLM output into a structured Plan."""
        try:
            # Strip markdown fences if present
            cleaned = llm_output.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.split("\n", 1)[1]
                cleaned = cleaned.rsplit("```", 1)[0]

            sub_task_data = json.loads(cleaned)
            if not isinstance(sub_task_data, list):
                raise ValueError("Expected JSON array")

            sub_tasks = []
            for item in sub_task_data:
                tools = item.get("tools", [])
                if available_tools:
                    tools = [t for t in tools if t in available_tools]

                sub_tasks.append(SubTask(
                    id=item.get("id", f"t{len(sub_tasks)+1}"),
                    description=item.get("description", ""),
                    agent_id=item.get("agent_id"),
                    tools=tools,
                    dependencies=item.get("dependencies", []),
                    priority=item.get("priority", 0),
                ))

            return Plan(task=task, sub_tasks=sub_tasks)

        except (json.JSONDecodeError, ValueError, KeyError) as e:
            logger.warning(f"Failed to parse plan: {e}")
            return self._create_simple_plan(task, available_tools)

    def _create_simple_plan(
        self, task: str, available_tools: list[str] | None
    ) -> Plan:
        """Create a single-step fallback plan."""
        return Plan(
            task=task,
            sub_tasks=[
                SubTask(
                    id="t1",
                    description=task,
                    tools=available_tools or [],
                    priority=5,
                )
            ],
        )

    @staticmethod
    def get_execution_order(plan: Plan) -> list[list[SubTask]]:
        """
        Compute execution order respecting dependencies.

        Returns a list of "waves" — tasks within a wave can run in parallel.
        """
        completed: set[str] = set()
        remaining = list(plan.sub_tasks)
        waves: list[list[SubTask]] = []

        max_iterations = len(remaining) + 1
        for _ in range(max_iterations):
            if not remaining:
                break

            wave = [
                st for st in remaining
                if all(dep in completed for dep in st.dependencies)
            ]

            if not wave:
                # Circular dependency or unresolvable — force remaining
                logger.warning("Unresolvable dependencies detected, forcing remaining tasks")
                waves.append(remaining)
                break

            # Sort wave by priority (highest first)
            wave.sort(key=lambda st: st.priority, reverse=True)
            waves.append(wave)

            for st in wave:
                completed.add(st.id)
                remaining.remove(st)

        return waves
