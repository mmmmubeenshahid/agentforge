"""
Pydantic models for AgentForge API requests and responses.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


# ── Agent Schemas ───────────────────────────────────────────


class AgentCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    system_prompt: str = Field(default="", max_length=50000)
    provider: str = Field(default="mock")
    model: str = Field(default="")
    tools: list[str] = Field(default_factory=list)
    max_steps: int = Field(default=25, ge=1, le=100)
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    metadata: dict[str, Any] = Field(default_factory=dict)


class AgentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    system_prompt: str | None = Field(default=None, max_length=50000)
    provider: str | None = None
    model: str | None = None
    tools: list[str] | None = None
    max_steps: int | None = Field(default=None, ge=1, le=100)
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    metadata: dict[str, Any] | None = None


class AgentResponse(BaseModel):
    id: str
    name: str
    system_prompt: str
    provider: str
    model: str
    tools: list[str]
    max_steps: int
    temperature: float
    metadata: dict[str, Any]
    created_at: str
    updated_at: str


class AgentListResponse(BaseModel):
    agents: list[AgentResponse]
    total: int


# ── Run Schemas ─────────────────────────────────────────────


class RunCreate(BaseModel):
    agent_id: str
    task: str = Field(..., min_length=1, max_length=50000)
    stream: bool = Field(default=False)
    metadata: dict[str, Any] = Field(default_factory=dict)


class StepResponse(BaseModel):
    id: str
    run_id: str
    step_number: int
    step_type: str
    content: str
    tool_name: str | None = None
    tool_input: dict[str, Any] | None = None
    tool_output: str | None = None
    tokens_used: int
    duration_ms: int | None = None
    created_at: str


class RunResponse(BaseModel):
    id: str
    agent_id: str
    task: str
    status: str
    result: str | None = None
    error: str | None = None
    total_steps: int
    total_tokens: int
    total_cost: float
    duration_ms: int | None = None
    metadata: dict[str, Any]
    created_at: str
    started_at: str | None = None
    completed_at: str | None = None
    steps: list[StepResponse] | None = None


class RunListResponse(BaseModel):
    runs: list[RunResponse]
    total: int


# ── Tool Schemas ────────────────────────────────────────────


class ToolInfo(BaseModel):
    name: str
    description: str
    parameters: dict[str, Any]
    category: str = "general"


class ToolTestRequest(BaseModel):
    tool_name: str
    input_data: dict[str, Any] = Field(default_factory=dict)


class ToolTestResponse(BaseModel):
    tool_name: str
    success: bool
    output: str | None = None
    error: str | None = None
    duration_ms: int


class ToolListResponse(BaseModel):
    tools: list[ToolInfo]
    total: int


# ── Memory Schemas ──────────────────────────────────────────


class MemoryEntry(BaseModel):
    id: str
    agent_id: str
    content: str
    entry_type: str
    metadata: dict[str, Any]
    similarity: float | None = None
    created_at: str


class MemoryResponse(BaseModel):
    entries: list[MemoryEntry]
    total: int
    agent_id: str


class MemorySearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=5000)
    limit: int = Field(default=10, ge=1, le=100)
    threshold: float = Field(default=0.7, ge=0.0, le=1.0)


# ── Stats Schemas ───────────────────────────────────────────


class StatsResponse(BaseModel):
    total_agents: int
    total_runs: int
    runs_by_status: dict[str, int]
    total_tokens: int
    total_cost: float


# ── SSE Event Schemas ───────────────────────────────────────


class SSEStepEvent(BaseModel):
    """Sent over SSE during streaming execution."""
    event: str = "step"
    run_id: str
    step: StepResponse


class SSEStatusEvent(BaseModel):
    """Run status change event."""
    event: str = "status"
    run_id: str
    status: str
    result: str | None = None
    error: str | None = None


class SSEErrorEvent(BaseModel):
    """Error event during streaming."""
    event: str = "error"
    run_id: str
    message: str


# ── LLM Message Schemas (internal) ─────────────────────────


class LLMMessage(BaseModel):
    """A message in the LLM conversation."""
    role: str  # system, user, assistant, tool
    content: str
    tool_call_id: str | None = None
    tool_calls: list[LLMToolCall] | None = None


class LLMToolCall(BaseModel):
    """A tool call request from the LLM."""
    id: str
    name: str
    arguments: dict[str, Any]


class LLMResponse(BaseModel):
    """Parsed response from an LLM provider."""
    content: str = ""
    tool_calls: list[LLMToolCall] = Field(default_factory=list)
    finish_reason: str = "stop"
    tokens_used: int = 0
    raw: dict[str, Any] = Field(default_factory=dict)

    @property
    def has_tool_calls(self) -> bool:
        return len(self.tool_calls) > 0


class ProviderUsage(BaseModel):
    """Token usage tracking per provider call."""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    estimated_cost: float = 0.0
