"""
Memory management API routes.

Inspect, search, and manage agent memory stores.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from backend.agents.memory import LongTermMemory
from backend.database import get_database
from backend.schemas import MemoryEntry, MemoryResponse, MemorySearchRequest

router = APIRouter(prefix="/api/memory", tags=["memory"])


@router.get("/{agent_id}", response_model=MemoryResponse)
async def get_memories(
    agent_id: str,
    entry_type: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
):
    """Get memory entries for an agent."""
    db = await get_database()

    # Verify agent exists
    agent = await db.get_agent(agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail=f"Agent '{agent_id}' not found")

    entries = await db.get_memories(agent_id, entry_type=entry_type, limit=limit)
    total = await db.count_memories(agent_id)

    return MemoryResponse(
        entries=[MemoryEntry(**e) for e in entries],
        total=total,
        agent_id=agent_id,
    )


@router.post("/{agent_id}/search", response_model=MemoryResponse)
async def search_memories(agent_id: str, data: MemorySearchRequest):
    """Search agent memories by semantic similarity."""
    db = await get_database()

    agent = await db.get_agent(agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail=f"Agent '{agent_id}' not found")

    ltm = LongTermMemory(db, agent_id)
    results = await ltm.search(
        query=data.query,
        limit=data.limit,
        threshold=data.threshold,
    )

    entries = [
        MemoryEntry(
            id="",
            agent_id=agent_id,
            content=r.content,
            entry_type=r.entry_type,
            metadata=r.metadata,
            similarity=r.similarity,
            created_at="",
        )
        for r in results
    ]

    return MemoryResponse(
        entries=entries,
        total=len(entries),
        agent_id=agent_id,
    )


@router.post("/{agent_id}/store", status_code=201)
async def store_memory(agent_id: str, content: str, entry_type: str = "knowledge"):
    """Manually store a memory entry."""
    db = await get_database()

    agent = await db.get_agent(agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail=f"Agent '{agent_id}' not found")

    ltm = LongTermMemory(db, agent_id)
    entry = await ltm.store(content=content, entry_type=entry_type)
    return entry


@router.delete("/{agent_id}", status_code=200)
async def clear_memories(agent_id: str):
    """Clear all memories for an agent."""
    db = await get_database()

    agent = await db.get_agent(agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail=f"Agent '{agent_id}' not found")

    count = await db.clear_memories(agent_id)
    return {"message": f"Cleared {count} memory entries", "agent_id": agent_id}
