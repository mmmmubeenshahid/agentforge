"""
AgentForge database layer.

Async SQLite persistence for agents, runs, steps, and memory entries.
Uses aiosqlite for non-blocking I/O.
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

import aiosqlite

from backend.config import get_settings

logger = logging.getLogger(__name__)


class RunStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class StepType(str, Enum):
    THOUGHT = "thought"
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    OBSERVATION = "observation"
    FINAL_ANSWER = "final_answer"
    ERROR = "error"
    RETRY = "retry"


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS agents (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    system_prompt TEXT NOT NULL DEFAULT '',
    provider TEXT NOT NULL DEFAULT 'mock',
    model TEXT NOT NULL DEFAULT '',
    tools_json TEXT NOT NULL DEFAULT '[]',
    max_steps INTEGER NOT NULL DEFAULT 25,
    temperature REAL NOT NULL DEFAULT 0.7,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    agent_id TEXT NOT NULL,
    task TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    result TEXT,
    error TEXT,
    total_steps INTEGER NOT NULL DEFAULT 0,
    total_tokens INTEGER NOT NULL DEFAULT 0,
    total_cost REAL NOT NULL DEFAULT 0.0,
    duration_ms INTEGER,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    started_at TEXT,
    completed_at TEXT,
    FOREIGN KEY (agent_id) REFERENCES agents(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS steps (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    step_number INTEGER NOT NULL,
    step_type TEXT NOT NULL,
    content TEXT NOT NULL DEFAULT '',
    tool_name TEXT,
    tool_input_json TEXT,
    tool_output TEXT,
    tokens_used INTEGER NOT NULL DEFAULT 0,
    duration_ms INTEGER,
    created_at TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES runs(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS memory_entries (
    id TEXT PRIMARY KEY,
    agent_id TEXT NOT NULL,
    content TEXT NOT NULL,
    embedding_json TEXT,
    entry_type TEXT NOT NULL DEFAULT 'conversation',
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    FOREIGN KEY (agent_id) REFERENCES agents(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_runs_agent_id ON runs(agent_id);
CREATE INDEX IF NOT EXISTS idx_runs_status ON runs(status);
CREATE INDEX IF NOT EXISTS idx_runs_created_at ON runs(created_at);
CREATE INDEX IF NOT EXISTS idx_steps_run_id ON steps(run_id);
CREATE INDEX IF NOT EXISTS idx_steps_step_number ON steps(run_id, step_number);
CREATE INDEX IF NOT EXISTS idx_memory_agent_id ON memory_entries(agent_id);
CREATE INDEX IF NOT EXISTS idx_memory_type ON memory_entries(entry_type);
"""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _gen_id() -> str:
    return uuid.uuid4().hex[:12]


class Database:
    """Async database manager wrapping aiosqlite."""

    def __init__(self, db_path: str | None = None):
        if db_path is None:
            raw_url = get_settings().database.url
            # Strip the SQLAlchemy prefix for raw aiosqlite
            db_path = raw_url.replace("sqlite+aiosqlite:///", "")
        self._db_path = db_path
        self._connection: aiosqlite.Connection | None = None

    async def connect(self):
        self._connection = await aiosqlite.connect(self._db_path)
        self._connection.row_factory = aiosqlite.Row
        await self._connection.execute("PRAGMA journal_mode=WAL")
        await self._connection.execute("PRAGMA foreign_keys=ON")
        await self._connection.executescript(SCHEMA_SQL)
        await self._connection.commit()
        logger.info(f"Database connected: {self._db_path}")

    async def disconnect(self):
        if self._connection:
            await self._connection.close()
            self._connection = None
            logger.info("Database disconnected")

    @property
    def conn(self) -> aiosqlite.Connection:
        if self._connection is None:
            raise RuntimeError("Database not connected. Call connect() first.")
        return self._connection

    # ── Agents ──────────────────────────────────────────────

    async def create_agent(
        self,
        name: str,
        system_prompt: str = "",
        provider: str = "mock",
        model: str = "",
        tools: list[str] | None = None,
        max_steps: int = 25,
        temperature: float = 0.7,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        agent_id = _gen_id()
        now = _now_iso()
        tools = tools or []
        metadata = metadata or {}

        await self.conn.execute(
            """INSERT INTO agents
            (id, name, system_prompt, provider, model, tools_json,
             max_steps, temperature, metadata_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                agent_id, name, system_prompt, provider, model,
                json.dumps(tools), max_steps, temperature,
                json.dumps(metadata), now, now,
            ),
        )
        await self.conn.commit()
        return await self.get_agent(agent_id)

    async def get_agent(self, agent_id: str) -> dict[str, Any] | None:
        cursor = await self.conn.execute(
            "SELECT * FROM agents WHERE id = ?", (agent_id,)
        )
        row = await cursor.fetchone()
        return self._agent_from_row(row) if row else None

    async def list_agents(
        self,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        cursor = await self.conn.execute(
            "SELECT * FROM agents ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (limit, offset),
        )
        rows = await cursor.fetchall()
        return [self._agent_from_row(r) for r in rows]

    async def update_agent(
        self, agent_id: str, updates: dict[str, Any]
    ) -> dict[str, Any] | None:
        agent = await self.get_agent(agent_id)
        if not agent:
            return None

        allowed = {
            "name", "system_prompt", "provider", "model",
            "tools", "max_steps", "temperature", "metadata",
        }
        set_clauses = []
        params = []

        for key, value in updates.items():
            if key not in allowed:
                continue
            if key == "tools":
                set_clauses.append("tools_json = ?")
                params.append(json.dumps(value))
            elif key == "metadata":
                set_clauses.append("metadata_json = ?")
                params.append(json.dumps(value))
            else:
                set_clauses.append(f"{key} = ?")
                params.append(value)

        if not set_clauses:
            return agent

        set_clauses.append("updated_at = ?")
        params.append(_now_iso())
        params.append(agent_id)

        sql = f"UPDATE agents SET {', '.join(set_clauses)} WHERE id = ?"
        await self.conn.execute(sql, params)
        await self.conn.commit()
        return await self.get_agent(agent_id)

    async def delete_agent(self, agent_id: str) -> bool:
        cursor = await self.conn.execute(
            "DELETE FROM agents WHERE id = ?", (agent_id,)
        )
        await self.conn.commit()
        return cursor.rowcount > 0

    async def count_agents(self) -> int:
        cursor = await self.conn.execute("SELECT COUNT(*) FROM agents")
        row = await cursor.fetchone()
        return row[0]

    def _agent_from_row(self, row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "name": row["name"],
            "system_prompt": row["system_prompt"],
            "provider": row["provider"],
            "model": row["model"],
            "tools": json.loads(row["tools_json"]),
            "max_steps": row["max_steps"],
            "temperature": row["temperature"],
            "metadata": json.loads(row["metadata_json"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    # ── Runs ────────────────────────────────────────────────

    async def create_run(
        self,
        agent_id: str,
        task: str,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        run_id = _gen_id()
        now = _now_iso()
        metadata = metadata or {}

        await self.conn.execute(
            """INSERT INTO runs
            (id, agent_id, task, status, metadata_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)""",
            (run_id, agent_id, task, RunStatus.PENDING, json.dumps(metadata), now),
        )
        await self.conn.commit()
        return await self.get_run(run_id)

    async def get_run(self, run_id: str) -> dict[str, Any] | None:
        cursor = await self.conn.execute(
            "SELECT * FROM runs WHERE id = ?", (run_id,)
        )
        row = await cursor.fetchone()
        return self._run_from_row(row) if row else None

    async def list_runs(
        self,
        agent_id: str | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        conditions = []
        params: list[Any] = []

        if agent_id:
            conditions.append("agent_id = ?")
            params.append(agent_id)
        if status:
            conditions.append("status = ?")
            params.append(status)

        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        sql = f"SELECT * FROM runs {where} ORDER BY created_at DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        cursor = await self.conn.execute(sql, params)
        rows = await cursor.fetchall()
        return [self._run_from_row(r) for r in rows]

    async def update_run(
        self, run_id: str, updates: dict[str, Any]
    ) -> dict[str, Any] | None:
        allowed = {
            "status", "result", "error", "total_steps",
            "total_tokens", "total_cost", "duration_ms",
            "started_at", "completed_at", "metadata",
        }
        set_clauses = []
        params = []

        for key, value in updates.items():
            if key not in allowed:
                continue
            if key == "metadata":
                set_clauses.append("metadata_json = ?")
                params.append(json.dumps(value))
            else:
                set_clauses.append(f"{key} = ?")
                params.append(value)

        if not set_clauses:
            return await self.get_run(run_id)

        params.append(run_id)
        sql = f"UPDATE runs SET {', '.join(set_clauses)} WHERE id = ?"
        await self.conn.execute(sql, params)
        await self.conn.commit()
        return await self.get_run(run_id)

    async def count_runs(self, agent_id: str | None = None) -> int:
        if agent_id:
            cursor = await self.conn.execute(
                "SELECT COUNT(*) FROM runs WHERE agent_id = ?", (agent_id,)
            )
        else:
            cursor = await self.conn.execute("SELECT COUNT(*) FROM runs")
        row = await cursor.fetchone()
        return row[0]

    def _run_from_row(self, row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "agent_id": row["agent_id"],
            "task": row["task"],
            "status": row["status"],
            "result": row["result"],
            "error": row["error"],
            "total_steps": row["total_steps"],
            "total_tokens": row["total_tokens"],
            "total_cost": row["total_cost"],
            "duration_ms": row["duration_ms"],
            "metadata": json.loads(row["metadata_json"]),
            "created_at": row["created_at"],
            "started_at": row["started_at"],
            "completed_at": row["completed_at"],
        }

    # ── Steps ───────────────────────────────────────────────

    async def create_step(
        self,
        run_id: str,
        step_number: int,
        step_type: str | StepType,
        content: str = "",
        tool_name: str | None = None,
        tool_input: dict[str, Any] | None = None,
        tool_output: str | None = None,
        tokens_used: int = 0,
        duration_ms: int | None = None,
    ) -> dict[str, Any]:
        step_id = _gen_id()
        now = _now_iso()
        step_type_val = step_type.value if isinstance(step_type, StepType) else step_type

        await self.conn.execute(
            """INSERT INTO steps
            (id, run_id, step_number, step_type, content, tool_name,
             tool_input_json, tool_output, tokens_used, duration_ms, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                step_id, run_id, step_number, step_type_val, content,
                tool_name, json.dumps(tool_input) if tool_input else None,
                tool_output, tokens_used, duration_ms, now,
            ),
        )
        await self.conn.commit()
        return self._step_to_dict(
            step_id, run_id, step_number, step_type_val, content,
            tool_name, tool_input, tool_output, tokens_used, duration_ms, now,
        )

    async def get_steps(self, run_id: str) -> list[dict[str, Any]]:
        cursor = await self.conn.execute(
            "SELECT * FROM steps WHERE run_id = ? ORDER BY step_number ASC",
            (run_id,),
        )
        rows = await cursor.fetchall()
        return [self._step_from_row(r) for r in rows]

    async def get_latest_step(self, run_id: str) -> dict[str, Any] | None:
        cursor = await self.conn.execute(
            "SELECT * FROM steps WHERE run_id = ? ORDER BY step_number DESC LIMIT 1",
            (run_id,),
        )
        row = await cursor.fetchone()
        return self._step_from_row(row) if row else None

    def _step_from_row(self, row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "run_id": row["run_id"],
            "step_number": row["step_number"],
            "step_type": row["step_type"],
            "content": row["content"],
            "tool_name": row["tool_name"],
            "tool_input": json.loads(row["tool_input_json"]) if row["tool_input_json"] else None,
            "tool_output": row["tool_output"],
            "tokens_used": row["tokens_used"],
            "duration_ms": row["duration_ms"],
            "created_at": row["created_at"],
        }

    def _step_to_dict(
        self, step_id, run_id, step_number, step_type, content,
        tool_name, tool_input, tool_output, tokens_used, duration_ms, created_at,
    ) -> dict[str, Any]:
        return {
            "id": step_id,
            "run_id": run_id,
            "step_number": step_number,
            "step_type": step_type,
            "content": content,
            "tool_name": tool_name,
            "tool_input": tool_input,
            "tool_output": tool_output,
            "tokens_used": tokens_used,
            "duration_ms": duration_ms,
            "created_at": created_at,
        }

    # ── Memory ──────────────────────────────────────────────

    async def store_memory(
        self,
        agent_id: str,
        content: str,
        embedding: list[float] | None = None,
        entry_type: str = "conversation",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        entry_id = _gen_id()
        now = _now_iso()
        metadata = metadata or {}

        await self.conn.execute(
            """INSERT INTO memory_entries
            (id, agent_id, content, embedding_json, entry_type, metadata_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                entry_id, agent_id, content,
                json.dumps(embedding) if embedding else None,
                entry_type, json.dumps(metadata), now,
            ),
        )
        await self.conn.commit()
        return {
            "id": entry_id,
            "agent_id": agent_id,
            "content": content,
            "entry_type": entry_type,
            "metadata": metadata,
            "created_at": now,
        }

    async def get_memories(
        self,
        agent_id: str,
        entry_type: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        if entry_type:
            cursor = await self.conn.execute(
                """SELECT * FROM memory_entries
                WHERE agent_id = ? AND entry_type = ?
                ORDER BY created_at DESC LIMIT ?""",
                (agent_id, entry_type, limit),
            )
        else:
            cursor = await self.conn.execute(
                """SELECT * FROM memory_entries
                WHERE agent_id = ?
                ORDER BY created_at DESC LIMIT ?""",
                (agent_id, limit),
            )
        rows = await cursor.fetchall()
        return [self._memory_from_row(r) for r in rows]

    async def search_memories_by_embedding(
        self,
        agent_id: str,
        query_embedding: list[float],
        limit: int = 10,
        threshold: float = 0.7,
    ) -> list[dict[str, Any]]:
        """Brute-force cosine similarity search over stored embeddings."""
        cursor = await self.conn.execute(
            """SELECT * FROM memory_entries
            WHERE agent_id = ? AND embedding_json IS NOT NULL""",
            (agent_id,),
        )
        rows = await cursor.fetchall()

        scored = []
        for row in rows:
            stored_emb = json.loads(row["embedding_json"])
            similarity = self._cosine_similarity(query_embedding, stored_emb)
            if similarity >= threshold:
                entry = self._memory_from_row(row)
                entry["similarity"] = round(similarity, 4)
                scored.append(entry)

        scored.sort(key=lambda x: x["similarity"], reverse=True)
        return scored[:limit]

    async def clear_memories(self, agent_id: str) -> int:
        cursor = await self.conn.execute(
            "DELETE FROM memory_entries WHERE agent_id = ?", (agent_id,)
        )
        await self.conn.commit()
        return cursor.rowcount

    async def count_memories(self, agent_id: str) -> int:
        cursor = await self.conn.execute(
            "SELECT COUNT(*) FROM memory_entries WHERE agent_id = ?", (agent_id,)
        )
        row = await cursor.fetchone()
        return row[0]

    def _memory_from_row(self, row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "agent_id": row["agent_id"],
            "content": row["content"],
            "entry_type": row["entry_type"],
            "metadata": json.loads(row["metadata_json"]),
            "created_at": row["created_at"],
        }

    @staticmethod
    def _cosine_similarity(a: list[float], b: list[float]) -> float:
        if len(a) != len(b):
            return 0.0
        dot = sum(x * y for x, y in zip(a, b))
        norm_a = sum(x * x for x in a) ** 0.5
        norm_b = sum(x * x for x in b) ** 0.5
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return dot / (norm_a * norm_b)

    # ── Stats ───────────────────────────────────────────────

    async def get_stats(self) -> dict[str, Any]:
        agents = await self.count_agents()
        runs = await self.count_runs()

        cursor = await self.conn.execute(
            "SELECT status, COUNT(*) as cnt FROM runs GROUP BY status"
        )
        status_counts = {row["status"]: row["cnt"] for row in await cursor.fetchall()}

        cursor = await self.conn.execute(
            "SELECT SUM(total_tokens) as tokens, SUM(total_cost) as cost FROM runs"
        )
        totals = await cursor.fetchone()

        return {
            "total_agents": agents,
            "total_runs": runs,
            "runs_by_status": status_counts,
            "total_tokens": totals["tokens"] or 0,
            "total_cost": round(totals["cost"] or 0, 4),
        }


# Global singleton
_db: Database | None = None


async def get_database() -> Database:
    global _db
    if _db is None:
        _db = Database()
        await _db.connect()
    return _db


async def close_database():
    global _db
    if _db:
        await _db.disconnect()
        _db = None
