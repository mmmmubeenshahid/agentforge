"""
Tool management API routes.
"""

from __future__ import annotations

import time

from fastapi import APIRouter, HTTPException

from backend.schemas import ToolInfo, ToolListResponse, ToolTestRequest, ToolTestResponse
from backend.tools.registry import get_tool_registry, ToolError

router = APIRouter(prefix="/api/tools", tags=["tools"])


@router.get("", response_model=ToolListResponse)
async def list_tools():
    registry = get_tool_registry()
    tools = registry.list_tools()
    return ToolListResponse(
        tools=[ToolInfo(**t) for t in tools],
        total=len(tools),
    )


@router.get("/{tool_name}", response_model=ToolInfo)
async def get_tool(tool_name: str):
    registry = get_tool_registry()
    try:
        tool = registry.get(tool_name)
    except ToolError:
        raise HTTPException(
            status_code=404,
            detail=f"Tool '{tool_name}' not found. Available: {registry.list_names()}",
        )
    spec = tool.get_spec()
    return ToolInfo(**spec)


@router.post("/test", response_model=ToolTestResponse)
async def test_tool(data: ToolTestRequest):
    """Test a tool invocation with given inputs."""
    registry = get_tool_registry()

    try:
        tool = registry.get(data.tool_name)
    except ToolError:
        raise HTTPException(
            status_code=404,
            detail=f"Tool '{data.tool_name}' not found",
        )

    start = time.monotonic()
    result = await tool.safe_execute(**data.input_data)
    duration = int((time.monotonic() - start) * 1000)

    return ToolTestResponse(
        tool_name=data.tool_name,
        success=result.success,
        output=result.output if result.success else None,
        error=result.error,
        duration_ms=duration,
    )
