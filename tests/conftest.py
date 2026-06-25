"""
Shared fixtures for AgentForge test suite.
"""

import asyncio
import os
import tempfile
from pathlib import Path

import pytest
import pytest_asyncio

# Ensure we use mock provider and in-memory DB
os.environ["AGENTFORGE_CONFIG"] = "/dev/null"


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture
async def db():
    """Create a fresh in-memory database for each test."""
    from backend.database import Database

    database = Database(":memory:")
    await database.connect()
    yield database
    await database.disconnect()


@pytest.fixture
def tool_registry():
    """Fresh tool registry."""
    from backend.tools.registry import ToolRegistry
    return ToolRegistry()


@pytest.fixture
def mock_provider():
    """Mock LLM provider instance."""
    from backend.providers.mock_provider import MockProvider
    return MockProvider(latency=0.0)


@pytest_asyncio.fixture
async def sample_agent(db):
    """Create a sample agent in the database."""
    return await db.create_agent(
        name="Test Agent",
        system_prompt="You are a helpful test agent.",
        provider="mock",
        model="mock-default",
        tools=["calculator", "web_search"],
        max_steps=10,
        temperature=0.5,
    )


@pytest_asyncio.fixture
async def engine(db, tool_registry):
    """Create an agent engine with in-memory DB."""
    from backend.agents.engine import AgentEngine
    return AgentEngine(db=db, tool_registry=tool_registry)


@pytest.fixture
def workspace(tmp_path):
    """Provide a temporary workspace directory for file ops."""
    ws = tmp_path / "workspace"
    ws.mkdir()

    # Override file ops sandbox
    os.environ["AGENTFORGE_WORKSPACE"] = str(ws)
    yield ws


@pytest.fixture
def sample_json_data():
    """Sample JSON data for testing JSON query tool."""
    return {
        "users": [
            {"name": "Alice", "age": 30, "role": "engineer"},
            {"name": "Bob", "age": 25, "role": "designer"},
            {"name": "Charlie", "age": 35, "role": "manager"},
        ],
        "metadata": {
            "count": 3,
            "version": "1.0",
        },
    }
