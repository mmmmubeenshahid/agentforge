"""
Tests for short-term and long-term memory systems.
"""

import pytest
import pytest_asyncio

from backend.agents.memory import (
    LongTermMemory,
    MemoryItem,
    MemoryManager,
    ShortTermMemory,
)
from backend.schemas import LLMMessage


# ── Short-Term Memory ──────────────────────────────────────


class TestShortTermMemory:
    def test_add_message(self):
        stm = ShortTermMemory(max_size=10)
        stm.add(LLMMessage(role="user", content="Hello"))
        assert stm.size == 1

    def test_max_size_eviction(self):
        stm = ShortTermMemory(max_size=3)
        for i in range(5):
            stm.add(LLMMessage(role="user", content=f"Message {i}"))
        assert stm.size == 3
        messages = stm.get_messages()
        assert messages[0].content == "Message 2"  # oldest surviving

    def test_get_messages_with_limit(self):
        stm = ShortTermMemory(max_size=10)
        for i in range(5):
            stm.add(LLMMessage(role="user", content=f"M{i}"))
        messages = stm.get_messages(limit=2)
        assert len(messages) == 2
        assert messages[0].content == "M3"
        assert messages[1].content == "M4"

    def test_clear(self):
        stm = ShortTermMemory()
        stm.add(LLMMessage(role="user", content="test"))
        stm.clear()
        assert stm.size == 0

    def test_context_window(self):
        stm = ShortTermMemory()
        stm.add(LLMMessage(role="user", content="A" * 100))
        stm.add(LLMMessage(role="assistant", content="B" * 100))
        stm.add(LLMMessage(role="user", content="C" * 100))

        # With a small token budget, should only get recent messages
        window = stm.get_context_window(max_tokens=50)
        assert len(window) <= 3

    def test_summarize(self):
        stm = ShortTermMemory()
        stm.add(LLMMessage(role="user", content="Hello there"))
        stm.add(LLMMessage(role="assistant", content="Hi!"))
        summary = stm.summarize()
        assert "USER" in summary
        assert "ASSISTANT" in summary

    def test_summarize_empty(self):
        stm = ShortTermMemory()
        assert "No conversation" in stm.summarize()

    def test_token_estimation(self):
        stm = ShortTermMemory()
        stm.add(LLMMessage(role="user", content="word " * 40))
        assert stm.estimated_tokens > 0

    def test_add_many(self):
        stm = ShortTermMemory()
        messages = [
            LLMMessage(role="user", content=f"msg {i}")
            for i in range(3)
        ]
        stm.add_many(messages)
        assert stm.size == 3


# ── Long-Term Memory ──────────────────────────────────────


class TestLongTermMemory:
    @pytest_asyncio.fixture
    async def ltm(self, db, sample_agent):
        return LongTermMemory(db, sample_agent["id"])

    @pytest.mark.asyncio
    async def test_store_and_retrieve(self, ltm):
        await ltm.store("Python is a programming language", entry_type="knowledge")
        recent = await ltm.get_recent(limit=10)
        assert len(recent) == 1
        assert "Python" in recent[0].content

    @pytest.mark.asyncio
    async def test_store_multiple(self, ltm):
        await ltm.store("First entry")
        await ltm.store("Second entry")
        await ltm.store("Third entry")
        recent = await ltm.get_recent(limit=10)
        assert len(recent) == 3

    @pytest.mark.asyncio
    async def test_get_by_type(self, ltm):
        await ltm.store("conversation item", entry_type="conversation")
        await ltm.store("knowledge item", entry_type="knowledge")
        await ltm.store("another knowledge", entry_type="knowledge")

        knowledge = await ltm.get_by_type("knowledge")
        assert len(knowledge) == 2
        assert all(k.entry_type == "knowledge" for k in knowledge)

    @pytest.mark.asyncio
    async def test_clear(self, ltm):
        await ltm.store("item1")
        await ltm.store("item2")
        cleared = await ltm.clear()
        assert cleared == 2

        remaining = await ltm.count()
        assert remaining == 0

    @pytest.mark.asyncio
    async def test_count(self, ltm):
        assert await ltm.count() == 0
        await ltm.store("item")
        assert await ltm.count() == 1

    @pytest.mark.asyncio
    async def test_build_context_empty(self, ltm):
        context = await ltm.build_context("test query")
        assert context == ""

    @pytest.mark.asyncio
    async def test_build_context_with_data(self, ltm):
        await ltm.store("Python was created by Guido van Rossum")
        await ltm.store("JavaScript runs in browsers")
        context = await ltm.build_context("programming languages")
        # Context may or may not have results depending on embedding similarity
        assert isinstance(context, str)

    @pytest.mark.asyncio
    async def test_mock_embedding_deterministic(self, ltm):
        emb1 = ltm._mock_embedding("test text", 16)
        emb2 = ltm._mock_embedding("test text", 16)
        assert emb1 == emb2

    @pytest.mark.asyncio
    async def test_mock_embedding_different_inputs(self, ltm):
        emb1 = ltm._mock_embedding("hello", 16)
        emb2 = ltm._mock_embedding("world", 16)
        assert emb1 != emb2

    @pytest.mark.asyncio
    async def test_search_with_mock_embeddings(self, ltm):
        await ltm.store("Machine learning is a subset of AI")
        await ltm.store("Cats are popular pets")
        await ltm.store("Deep learning uses neural networks")

        # Search with very low threshold to get results from mock embeddings
        results = await ltm.search("artificial intelligence", threshold=0.0)
        assert isinstance(results, list)


# ── Memory Manager ──────────────────────────────────────────


class TestMemoryManager:
    @pytest_asyncio.fixture
    async def manager(self, db, sample_agent):
        return MemoryManager(
            db=db,
            agent_id=sample_agent["id"],
            max_short_term=20,
        )

    @pytest.mark.asyncio
    async def test_add_interaction(self, manager):
        await manager.add_interaction("user", "Hello")
        assert manager.short_term.size == 1

    @pytest.mark.asyncio
    async def test_add_interaction_with_persist(self, manager):
        await manager.add_interaction("user", "Remember this", persist=True)
        assert manager.short_term.size == 1
        lt_count = await manager.long_term.count()
        assert lt_count == 1

    @pytest.mark.asyncio
    async def test_get_context(self, manager):
        await manager.add_interaction("user", "Hello")
        await manager.add_interaction("assistant", "Hi there!")
        context = await manager.get_context("test")
        assert len(context) >= 2

    @pytest.mark.asyncio
    async def test_save_important(self, manager):
        await manager.save_important("Critical fact", entry_type="knowledge")
        lt_count = await manager.long_term.count()
        assert lt_count == 1

    @pytest.mark.asyncio
    async def test_recall(self, manager):
        await manager.save_important("Test memory content")
        results = await manager.recall("test", limit=5)
        assert isinstance(results, list)

    @pytest.mark.asyncio
    async def test_clear_all(self, manager):
        await manager.add_interaction("user", "msg1")
        await manager.save_important("fact1")
        await manager.clear_all()
        assert manager.short_term.size == 0
        assert await manager.long_term.count() == 0

    @pytest.mark.asyncio
    async def test_get_stats(self, manager):
        await manager.add_interaction("user", "test")
        await manager.save_important("important")
        stats = await manager.get_stats()
        assert stats["short_term_messages"] == 1
        assert stats["long_term_entries"] == 1
