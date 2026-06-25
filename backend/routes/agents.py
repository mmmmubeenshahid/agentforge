"""
Agent management API routes.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.database import get_database
from backend.schemas import (
    AgentCreate,
    AgentListResponse,
    AgentResponse,
    AgentUpdate,
)

router = APIRouter(prefix="/api/agents", tags=["agents"])


@router.post("", response_model=AgentResponse, status_code=201)
async def create_agent(data: AgentCreate):
    db = await get_database()
    agent = await db.create_agent(
        name=data.name,
        system_prompt=data.system_prompt,
        provider=data.provider,
        model=data.model,
        tools=data.tools,
        max_steps=data.max_steps,
        temperature=data.temperature,
        metadata=data.metadata,
    )
    return AgentResponse(**agent)


@router.get("", response_model=AgentListResponse)
async def list_agents(limit: int = 50, offset: int = 0):
    db = await get_database()
    agents = await db.list_agents(limit=limit, offset=offset)
    total = await db.count_agents()
    return AgentListResponse(
        agents=[AgentResponse(**a) for a in agents],
        total=total,
    )


@router.get("/{agent_id}", response_model=AgentResponse)
async def get_agent(agent_id: str):
    db = await get_database()
    agent = await db.get_agent(agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail=f"Agent '{agent_id}' not found")
    return AgentResponse(**agent)


@router.put("/{agent_id}", response_model=AgentResponse)
async def update_agent(agent_id: str, data: AgentUpdate):
    db = await get_database()
    updates = data.model_dump(exclude_none=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")

    agent = await db.update_agent(agent_id, updates)
    if not agent:
        raise HTTPException(status_code=404, detail=f"Agent '{agent_id}' not found")
    return AgentResponse(**agent)


@router.delete("/{agent_id}", status_code=204)
async def delete_agent(agent_id: str):
    db = await get_database()
    deleted = await db.delete_agent(agent_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Agent '{agent_id}' not found")
