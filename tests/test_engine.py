"""
Tests for the agent execution engine, planner, and providers.
"""

import json
import pytest
import pytest_asyncio

from backend.agents.engine import AgentEngine, StepEvent, ExecutionError
from backend.agents.planner import Planner, Plan, SubTask, SubTaskStatus
from backend.database import RunStatus
from backend.providers.mock_provider import MockProvider
from backend.schemas import LLMMessage, LLMResponse, LLMToolCall


# ── Mock Provider ───────────────────────────────────────────


class TestMockProvider:
    @pytest.fixture
    def provider(self):
        return MockProvider(latency=0.0)

    @pytest.mark.asyncio
    async def test_basic_completion(self, provider):
        messages = [
            LLMMessage(role="system", content="You are a test agent."),
            LLMMessage(role="user", content="Hello"),
        ]
        response = await provider.complete(messages)
        assert isinstance(response, LLMResponse)
        assert response.content

    @pytest.mark.asyncio
    async def test_with_tools(self, provider):
        messages = [
            LLMMessage(role="system", content="You are a test agent."),
            LLMMessage(role="user", content="Calculate something"),
        ]
        tools = [
            {
                "type": "function",
                "function": {
                    "name": "calculator",
                    "description": "Math",
                    "parameters": {},
                },
            }
        ]

        # First call: should think
        r1 = await provider.complete(messages, tools=tools)
        assert r1.content  # Should have thought

    @pytest.mark.asyncio
    async def test_format_tool_schema(self, provider):
        schema = provider.format_tool_schema("test", {
            "description": "A test tool",
            "parameters": {"x": {"type": "string"}},
            "required": ["x"],
        })
        assert schema["type"] == "function"
        assert schema["function"]["name"] == "test"

    @pytest.mark.asyncio
    async def test_provider_name(self, provider):
        assert provider.provider_name == "mock"

    def test_reset(self, provider):
        provider._call_count = 5
        provider.reset()
        assert provider._call_count == 0


# ── Planner ─────────────────────────────────────────────────


class TestPlanner:
    def test_simple_plan_fallback(self):
        planner = Planner()
        plan = planner._create_simple_plan("Do something", ["calculator"])
        assert len(plan.sub_tasks) == 1
        assert plan.sub_tasks[0].description == "Do something"

    @pytest.mark.asyncio
    async def test_create_plan_without_provider(self):
        planner = Planner(provider=None)
        plan = await planner.create_plan("Complex task")
        assert isinstance(plan, Plan)
        assert len(plan.sub_tasks) >= 1

    def test_plan_is_complete(self):
        plan = Plan(task="test", sub_tasks=[
            SubTask(id="t1", description="Step 1", status=SubTaskStatus.COMPLETED),
            SubTask(id="t2", description="Step 2", status=SubTaskStatus.COMPLETED),
        ])
        assert plan.is_complete

    def test_plan_not_complete(self):
        plan = Plan(task="test", sub_tasks=[
            SubTask(id="t1", description="Step 1", status=SubTaskStatus.COMPLETED),
            SubTask(id="t2", description="Step 2", status=SubTaskStatus.PENDING),
        ])
        assert not plan.is_complete

    def test_plan_has_failures(self):
        plan = Plan(task="test", sub_tasks=[
            SubTask(id="t1", description="Step 1", status=SubTaskStatus.FAILED),
        ])
        assert plan.has_failures

    def test_ready_tasks(self):
        plan = Plan(task="test", sub_tasks=[
            SubTask(id="t1", description="Step 1"),
            SubTask(id="t2", description="Step 2", dependencies=["t1"]),
            SubTask(id="t3", description="Step 3"),
        ])
        ready = plan.ready_tasks
        assert len(ready) == 2
        assert any(t.id == "t1" for t in ready)
        assert any(t.id == "t3" for t in ready)

    def test_update_task(self):
        plan = Plan(task="test", sub_tasks=[
            SubTask(id="t1", description="Step 1"),
        ])
        plan.update_task("t1", SubTaskStatus.COMPLETED, result="Done!")
        assert plan.sub_tasks[0].status == SubTaskStatus.COMPLETED
        assert plan.sub_tasks[0].result == "Done!"

    def test_execution_order(self):
        plan = Plan(task="test", sub_tasks=[
            SubTask(id="t1", description="First"),
            SubTask(id="t2", description="Second", dependencies=["t1"]),
            SubTask(id="t3", description="Parallel with t1"),
            SubTask(id="t4", description="Depends on t2 and t3", dependencies=["t2", "t3"]),
        ])
        waves = Planner.get_execution_order(plan)
        assert len(waves) == 3  # [t1, t3], [t2], [t4]
        wave1_ids = {t.id for t in waves[0]}
        assert "t1" in wave1_ids
        assert "t3" in wave1_ids

    def test_execution_order_single_task(self):
        plan = Plan(task="test", sub_tasks=[
            SubTask(id="t1", description="Only one"),
        ])
        waves = Planner.get_execution_order(plan)
        assert len(waves) == 1
        assert waves[0][0].id == "t1"

    def test_plan_to_dict(self):
        plan = Plan(task="test", sub_tasks=[
            SubTask(id="t1", description="Step 1"),
        ])
        d = plan.to_dict()
        assert d["task"] == "test"
        assert len(d["sub_tasks"]) == 1
        assert "progress" in d

    def test_parse_plan_from_json(self):
        planner = Planner()
        json_output = json.dumps([
            {"id": "t1", "description": "Research topic", "tools": ["web_search"], "dependencies": [], "priority": 5},
            {"id": "t2", "description": "Summarize findings", "tools": ["calculator"], "dependencies": ["t1"], "priority": 3},
        ])
        plan = planner._parse_plan("test task", json_output, ["web_search", "calculator"])
        assert len(plan.sub_tasks) == 2
        assert plan.sub_tasks[1].dependencies == ["t1"]

    def test_parse_plan_invalid_json(self):
        planner = Planner()
        plan = planner._parse_plan("test", "not json", None)
        assert len(plan.sub_tasks) == 1  # Falls back to simple plan


# ── Engine ──────────────────────────────────────────────────


class TestAgentEngine:
    @pytest.mark.asyncio
    async def test_engine_creation(self, engine):
        assert isinstance(engine, AgentEngine)

    @pytest.mark.asyncio
    async def test_execute_basic_run(self, engine, db, sample_agent):
        run = await db.create_run(
            agent_id=sample_agent["id"],
            task="Calculate 2 + 2",
        )

        result = await engine.execute(
            run_id=run["id"],
            agent_id=sample_agent["id"],
            task="Calculate 2 + 2",
            system_prompt="You are a test agent.",
            provider_name="mock",
            model="mock-default",
            tool_names=["calculator"],
            max_steps=5,
        )

        assert result["status"] in ("completed", "failed")
        assert result["total_steps"] > 0

    @pytest.mark.asyncio
    async def test_execute_stream(self, engine, db, sample_agent):
        run = await db.create_run(
            agent_id=sample_agent["id"],
            task="Search for information",
        )

        events = []
        async for event in engine.execute_stream(
            run_id=run["id"],
            agent_id=sample_agent["id"],
            task="Search for information",
            system_prompt="You are a test agent.",
            provider_name="mock",
            model="mock-default",
            tool_names=["web_search"],
            max_steps=5,
        ):
            events.append(event)
            assert isinstance(event, StepEvent)

        assert len(events) > 0

    @pytest.mark.asyncio
    async def test_cancel_run(self, engine, db, sample_agent):
        run = await db.create_run(
            agent_id=sample_agent["id"],
            task="Long running task",
        )

        # Mark as running
        engine._active_runs[run["id"]] = True
        assert engine.is_running(run["id"])

        cancelled = await engine.cancel(run["id"])
        assert cancelled
        assert not engine._active_runs.get(run["id"], True)

    @pytest.mark.asyncio
    async def test_cancel_nonexistent_run(self, engine):
        cancelled = await engine.cancel("nonexistent")
        assert not cancelled

    @pytest.mark.asyncio
    async def test_run_persists_steps(self, engine, db, sample_agent):
        run = await db.create_run(
            agent_id=sample_agent["id"],
            task="Test persistence",
        )

        await engine.execute(
            run_id=run["id"],
            agent_id=sample_agent["id"],
            task="Test persistence",
            system_prompt="Test agent.",
            provider_name="mock",
            model="mock-default",
            tool_names=[],
            max_steps=3,
        )

        steps = await db.get_steps(run["id"])
        assert len(steps) > 0

    @pytest.mark.asyncio
    async def test_run_without_tools(self, engine, db, sample_agent):
        run = await db.create_run(
            agent_id=sample_agent["id"],
            task="Simple question",
        )

        result = await engine.execute(
            run_id=run["id"],
            agent_id=sample_agent["id"],
            task="Simple question no tools needed",
            system_prompt="Answer directly.",
            provider_name="mock",
            model="mock-default",
            tool_names=[],
            max_steps=5,
        )

        assert result["status"] in ("completed", "failed")


# ── Database Integration ────────────────────────────────────


class TestDatabaseIntegration:
    @pytest.mark.asyncio
    async def test_create_and_get_agent(self, db):
        agent = await db.create_agent(
            name="DB Test Agent",
            system_prompt="Test prompt",
            provider="mock",
            tools=["calculator"],
        )
        assert agent["name"] == "DB Test Agent"

        fetched = await db.get_agent(agent["id"])
        assert fetched is not None
        assert fetched["name"] == "DB Test Agent"
        assert fetched["tools"] == ["calculator"]

    @pytest.mark.asyncio
    async def test_update_agent(self, db):
        agent = await db.create_agent(name="Original", provider="mock")
        updated = await db.update_agent(agent["id"], {"name": "Updated"})
        assert updated["name"] == "Updated"

    @pytest.mark.asyncio
    async def test_delete_agent(self, db):
        agent = await db.create_agent(name="ToDelete", provider="mock")
        assert await db.delete_agent(agent["id"])
        assert await db.get_agent(agent["id"]) is None

    @pytest.mark.asyncio
    async def test_list_agents(self, db):
        await db.create_agent(name="A1", provider="mock")
        await db.create_agent(name="A2", provider="mock")
        agents = await db.list_agents()
        assert len(agents) >= 2

    @pytest.mark.asyncio
    async def test_run_lifecycle(self, db, sample_agent):
        run = await db.create_run(
            agent_id=sample_agent["id"],
            task="Test task",
        )
        assert run["status"] == "pending"

        updated = await db.update_run(run["id"], {
            "status": "running",
            "started_at": "2024-01-01T00:00:00Z",
        })
        assert updated["status"] == "running"

    @pytest.mark.asyncio
    async def test_steps_ordered(self, db, sample_agent):
        run = await db.create_run(
            agent_id=sample_agent["id"], task="test"
        )

        await db.create_step(run["id"], 1, "thought", content="First")
        await db.create_step(run["id"], 2, "tool_call", content="Second")
        await db.create_step(run["id"], 3, "final_answer", content="Third")

        steps = await db.get_steps(run["id"])
        assert len(steps) == 3
        assert steps[0]["step_number"] == 1
        assert steps[2]["step_number"] == 3

    @pytest.mark.asyncio
    async def test_get_stats(self, db, sample_agent):
        stats = await db.get_stats()
        assert "total_agents" in stats
        assert "total_runs" in stats

    @pytest.mark.asyncio
    async def test_memory_crud(self, db, sample_agent):
        agent_id = sample_agent["id"]

        entry = await db.store_memory(agent_id, "Test memory", entry_type="knowledge")
        assert entry["content"] == "Test memory"

        memories = await db.get_memories(agent_id)
        assert len(memories) == 1

        count = await db.count_memories(agent_id)
        assert count == 1

        cleared = await db.clear_memories(agent_id)
        assert cleared == 1
