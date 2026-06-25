"""
Run execution API routes.

Supports both synchronous and streaming (SSE) execution modes.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from backend.agents.engine import get_engine
from backend.database import get_database
from backend.schemas import (
    RunCreate,
    RunListResponse,
    RunResponse,
    StepResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/runs", tags=["runs"])


@router.post("", response_model=RunResponse, status_code=201)
async def create_run(data: RunCreate):
    """Start a new agent run.

    If stream=True, returns immediately with the run ID.
    Use GET /api/runs/{id}/stream for SSE events.
    """
    db = await get_database()

    # Validate agent exists
    agent = await db.get_agent(data.agent_id)
    if not agent:
        raise HTTPException(
            status_code=404,
            detail=f"Agent '{data.agent_id}' not found",
        )

    # Create run record
    run = await db.create_run(
        agent_id=data.agent_id,
        task=data.task,
        metadata=data.metadata,
    )

    if data.stream:
        # For streaming, start execution in background and return immediately
        engine = await get_engine()
        asyncio.create_task(
            _run_in_background(
                engine=engine,
                run_id=run["id"],
                agent=agent,
                task=data.task,
            )
        )
        return RunResponse(**run)

    # Synchronous execution
    engine = await get_engine()
    result = await engine.execute(
        run_id=run["id"],
        agent_id=agent["id"],
        task=data.task,
        system_prompt=agent["system_prompt"],
        provider_name=agent["provider"],
        model=agent["model"],
        tool_names=agent["tools"],
        max_steps=agent["max_steps"],
        temperature=agent["temperature"],
    )

    steps = result.pop("steps", [])
    return RunResponse(
        **result,
        steps=[StepResponse(**s) for s in steps],
    )


async def _run_in_background(
    engine,
    run_id: str,
    agent: dict[str, Any],
    task: str,
):
    """Execute a run in the background for streaming mode."""
    try:
        async for _ in engine.execute_stream(
            run_id=run_id,
            agent_id=agent["id"],
            task=task,
            system_prompt=agent["system_prompt"],
            provider_name=agent["provider"],
            model=agent["model"],
            tool_names=agent["tools"],
            max_steps=agent["max_steps"],
            temperature=agent["temperature"],
        ):
            pass  # Events are persisted by engine; SSE reads from DB
    except Exception as e:
        logger.error(f"Background run {run_id} failed: {e}")


@router.get("", response_model=RunListResponse)
async def list_runs(
    agent_id: str | None = None,
    status: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    db = await get_database()
    runs = await db.list_runs(
        agent_id=agent_id,
        status=status,
        limit=limit,
        offset=offset,
    )
    total = await db.count_runs(agent_id=agent_id)
    return RunListResponse(
        runs=[RunResponse(**r) for r in runs],
        total=total,
    )


@router.get("/{run_id}", response_model=RunResponse)
async def get_run(run_id: str, include_steps: bool = True):
    db = await get_database()
    run = await db.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")

    steps = []
    if include_steps:
        raw_steps = await db.get_steps(run_id)
        steps = [StepResponse(**s) for s in raw_steps]

    return RunResponse(**run, steps=steps)


@router.get("/{run_id}/stream")
async def stream_run(run_id: str):
    """Stream run execution events via Server-Sent Events."""
    db = await get_database()
    run = await db.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")

    return StreamingResponse(
        _sse_generator(run_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


async def _sse_generator(run_id: str):
    """Generate SSE events by polling the database for new steps."""
    db = await get_database()
    engine = await get_engine()
    last_step = 0

    while True:
        # Check for new steps
        steps = await db.get_steps(run_id)
        new_steps = [s for s in steps if s["step_number"] > last_step]

        for step in new_steps:
            event_data = json.dumps({
                "event": "step",
                "run_id": run_id,
                "step": step,
            })
            yield f"event: step\ndata: {event_data}\n\n"
            last_step = step["step_number"]

        # Check if run is complete
        run = await db.get_run(run_id)
        if run and run["status"] in ("completed", "failed", "cancelled"):
            status_data = json.dumps({
                "event": "status",
                "run_id": run_id,
                "status": run["status"],
                "result": run.get("result"),
                "error": run.get("error"),
            })
            yield f"event: status\ndata: {status_data}\n\n"
            yield "event: done\ndata: {}\n\n"
            break

        # Still running — poll again shortly
        if not engine.is_running(run_id) and run["status"] == "pending":
            # Run hasn't started yet
            await asyncio.sleep(0.5)
        else:
            await asyncio.sleep(0.3)


@router.post("/{run_id}/cancel", status_code=200)
async def cancel_run(run_id: str):
    db = await get_database()
    run = await db.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")

    engine = await get_engine()
    cancelled = await engine.cancel(run_id)

    if not cancelled:
        if run["status"] in ("completed", "failed", "cancelled"):
            raise HTTPException(
                status_code=400,
                detail=f"Run is already {run['status']}",
            )
        raise HTTPException(
            status_code=400,
            detail="Run is not currently active",
        )

    return {"message": "Run cancellation requested", "run_id": run_id}
