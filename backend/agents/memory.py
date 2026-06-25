"""
Agent memory manager.

Provides short-term (conversation buffer) and long-term (embedding-based)
memory for agents to maintain context across interactions.
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections import deque
from dataclasses import dataclass, field
from typing import Any

from backend.config import get_settings
from backend.database import Database
from backend.schemas import LLMMessage

logger = logging.getLogger(__name__)


@dataclass
class MemoryItem:
    """A single memory entry with optional embedding."""
    content: str
    entry_type: str = "conversation"
    embedding: list[float] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    similarity: float | None = None

    @property
    def content_hash(self) -> str:
        return hashlib.sha256(self.content.encode()).hexdigest()[:16]


class ShortTermMemory:
    """
    Fixed-size conversation buffer.

    Maintains the most recent N messages as context for the agent.
    Oldest messages are evicted when the buffer is full.
    """

    def __init__(self, max_size: int = 50):
        self.max_size = max_size
        self._buffer: deque[LLMMessage] = deque(maxlen=max_size)
        self._token_estimate = 0

    def add(self, message: LLMMessage):
        """Add a message to the buffer."""
        self._buffer.append(message)
        self._token_estimate += self._estimate_tokens(message.content)

    def add_many(self, messages: list[LLMMessage]):
        """Add multiple messages."""
        for msg in messages:
            self.add(msg)

    def get_messages(self, limit: int | None = None) -> list[LLMMessage]:
        """Get messages, optionally limited to the most recent N."""
        messages = list(self._buffer)
        if limit:
            return messages[-limit:]
        return messages

    def get_context_window(self, max_tokens: int = 4000) -> list[LLMMessage]:
        """Get as many recent messages as fit within a token budget."""
        messages = list(self._buffer)
        result = []
        token_count = 0

        for msg in reversed(messages):
            msg_tokens = self._estimate_tokens(msg.content)
            if token_count + msg_tokens > max_tokens:
                break
            result.insert(0, msg)
            token_count += msg_tokens

        return result

    def clear(self):
        """Clear the buffer."""
        self._buffer.clear()
        self._token_estimate = 0

    def summarize(self) -> str:
        """Generate a summary string of the buffer contents."""
        if not self._buffer:
            return "No conversation history."

        parts = []
        for msg in self._buffer:
            role = msg.role.upper()
            content = msg.content[:200]
            if len(msg.content) > 200:
                content += "..."
            parts.append(f"[{role}] {content}")

        return "\n".join(parts)

    @property
    def size(self) -> int:
        return len(self._buffer)

    @property
    def estimated_tokens(self) -> int:
        return self._token_estimate

    @staticmethod
    def _estimate_tokens(text: str) -> int:
        """Rough token estimate (4 chars per token)."""
        return max(1, len(text) // 4)


class LongTermMemory:
    """
    Persistent embedding-based memory with semantic search.

    Stores important information and retrieves it based on
    cosine similarity to a query embedding.
    """

    def __init__(self, db: Database, agent_id: str):
        self.db = db
        self.agent_id = agent_id
        self._settings = get_settings()

    async def store(
        self,
        content: str,
        entry_type: str = "knowledge",
        embedding: list[float] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Store a memory entry with optional embedding."""
        if embedding is None:
            embedding = await self._generate_embedding(content)

        return await self.db.store_memory(
            agent_id=self.agent_id,
            content=content,
            embedding=embedding,
            entry_type=entry_type,
            metadata=metadata or {},
        )

    async def search(
        self,
        query: str,
        limit: int | None = None,
        threshold: float | None = None,
    ) -> list[MemoryItem]:
        """Search memories by semantic similarity."""
        limit = limit or self._settings.memory.max_long_term_results
        threshold = threshold or self._settings.memory.similarity_threshold

        query_embedding = await self._generate_embedding(query)
        if query_embedding is None:
            # Fall back to recency-based retrieval
            return await self.get_recent(limit)

        results = await self.db.search_memories_by_embedding(
            agent_id=self.agent_id,
            query_embedding=query_embedding,
            limit=limit,
            threshold=threshold,
        )

        return [
            MemoryItem(
                content=r["content"],
                entry_type=r["entry_type"],
                metadata=r["metadata"],
                similarity=r.get("similarity"),
            )
            for r in results
        ]

    async def get_recent(self, limit: int = 10) -> list[MemoryItem]:
        """Get the most recent memories."""
        entries = await self.db.get_memories(self.agent_id, limit=limit)
        return [
            MemoryItem(
                content=e["content"],
                entry_type=e["entry_type"],
                metadata=e["metadata"],
            )
            for e in entries
        ]

    async def get_by_type(
        self, entry_type: str, limit: int = 20
    ) -> list[MemoryItem]:
        """Get memories filtered by type."""
        entries = await self.db.get_memories(
            self.agent_id, entry_type=entry_type, limit=limit
        )
        return [
            MemoryItem(
                content=e["content"],
                entry_type=e["entry_type"],
                metadata=e["metadata"],
            )
            for e in entries
        ]

    async def clear(self) -> int:
        """Clear all memories for this agent."""
        return await self.db.clear_memories(self.agent_id)

    async def count(self) -> int:
        """Count total memories for this agent."""
        return await self.db.count_memories(self.agent_id)

    async def build_context(
        self, query: str, max_items: int = 5
    ) -> str:
        """Build a context string from relevant memories for injection into prompts."""
        memories = await self.search(query, limit=max_items)

        if not memories:
            return ""

        parts = ["Relevant information from memory:"]
        for i, mem in enumerate(memories, 1):
            sim = f" (relevance: {mem.similarity:.0%})" if mem.similarity else ""
            parts.append(f"{i}. [{mem.entry_type}]{sim} {mem.content}")

        return "\n".join(parts)

    async def _generate_embedding(self, text: str) -> list[float] | None:
        """Generate an embedding vector for text.

        In production, this calls an embedding API (e.g. OpenAI text-embedding-3-small).
        For development/testing, returns a deterministic pseudo-embedding.
        """
        settings = self._settings

        # Mock embedding for development
        if settings.memory.embedding_provider == "mock" or not settings.providers.get("openai"):
            return self._mock_embedding(text, settings.memory.embedding_dimensions)

        # Real embedding would go here
        try:
            import httpx

            headers = {
                "Authorization": f"Bearer {settings.providers['openai'].api_key}",
                "Content-Type": "application/json",
            }
            payload = {
                "model": settings.memory.embedding_model,
                "input": text[:8000],  # Truncate to model limit
            }

            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.post(
                    "https://api.openai.com/v1/embeddings",
                    json=payload,
                    headers=headers,
                )

            if response.status_code == 200:
                data = response.json()
                return data["data"][0]["embedding"]
            else:
                logger.warning(f"Embedding API returned {response.status_code}")
                return self._mock_embedding(text, settings.memory.embedding_dimensions)

        except Exception as e:
            logger.warning(f"Embedding generation failed: {e}")
            return self._mock_embedding(text, settings.memory.embedding_dimensions)

    @staticmethod
    def _mock_embedding(text: str, dimensions: int = 1536) -> list[float]:
        """Generate a deterministic pseudo-embedding for testing.

        Uses a hash-based approach so the same text always produces
        the same embedding, enabling consistent similarity results.
        """
        import hashlib
        import struct

        hash_bytes = hashlib.sha512(text.encode()).digest()
        # Extend hash to fill dimensions
        extended = hash_bytes
        while len(extended) < dimensions * 4:
            extended += hashlib.sha512(extended).digest()

        # Convert to floats and normalize
        values = []
        for i in range(dimensions):
            raw = struct.unpack("f", extended[i*4:(i+1)*4])[0]
            # Clamp to reasonable range
            val = max(-1.0, min(1.0, raw / 1e10))
            values.append(val)

        # Normalize to unit vector
        norm = sum(v * v for v in values) ** 0.5
        if norm > 0:
            values = [v / norm for v in values]

        return values


class MemoryManager:
    """
    Unified memory interface combining short-term and long-term memory.

    Provides a single API for agents to store and retrieve information.
    """

    def __init__(self, db: Database, agent_id: str, max_short_term: int = 50):
        self.short_term = ShortTermMemory(max_size=max_short_term)
        self.long_term = LongTermMemory(db, agent_id)
        self.agent_id = agent_id

    async def add_interaction(
        self, role: str, content: str, persist: bool = False
    ):
        """Add a message to short-term memory, optionally persisting to long-term."""
        self.short_term.add(LLMMessage(role=role, content=content))

        if persist:
            await self.long_term.store(
                content=f"[{role}] {content}",
                entry_type="conversation",
            )

    async def get_context(
        self,
        current_query: str,
        include_long_term: bool = True,
        max_short_term: int | None = None,
        max_long_term: int = 5,
    ) -> list[LLMMessage]:
        """Build a context-aware message list for the LLM."""
        messages = self.short_term.get_messages(limit=max_short_term)

        if include_long_term:
            memory_context = await self.long_term.build_context(
                current_query, max_items=max_long_term
            )
            if memory_context:
                # Inject memory context as a system-level note
                messages.insert(0, LLMMessage(
                    role="system",
                    content=memory_context,
                ))

        return messages

    async def save_important(self, content: str, entry_type: str = "knowledge"):
        """Explicitly save something to long-term memory."""
        await self.long_term.store(content=content, entry_type=entry_type)

    async def recall(self, query: str, limit: int = 5) -> list[MemoryItem]:
        """Search long-term memory."""
        return await self.long_term.search(query, limit=limit)

    async def clear_all(self):
        """Clear both short and long-term memory."""
        self.short_term.clear()
        await self.long_term.clear()

    async def get_stats(self) -> dict[str, Any]:
        """Get memory statistics."""
        lt_count = await self.long_term.count()
        return {
            "short_term_messages": self.short_term.size,
            "short_term_estimated_tokens": self.short_term.estimated_tokens,
            "long_term_entries": lt_count,
        }
