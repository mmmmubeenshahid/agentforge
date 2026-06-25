/**
 * useApi — React hooks for AgentForge API calls.
 *
 * Provides typed fetch wrappers with loading/error state
 * for agents, runs, tools, and memory endpoints.
 */

import { useState, useCallback, useRef, useEffect } from "react";

const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

class ApiError extends Error {
  constructor(message, status, body) {
    super(message);
    this.status = status;
    this.body = body;
  }
}

async function apiFetch(path, options = {}) {
  const url = `${API_BASE}${path}`;
  const headers = { "Content-Type": "application/json", ...options.headers };

  const response = await fetch(url, { ...options, headers });

  if (!response.ok) {
    let body = {};
    try {
      body = await response.json();
    } catch {}
    throw new ApiError(
      body.detail || `API error ${response.status}`,
      response.status,
      body
    );
  }

  if (response.status === 204) return null;
  return response.json();
}

// ── Generic hook factory ───────────────────────────────────

function useApiCall() {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const execute = useCallback(async (fn) => {
    setLoading(true);
    setError(null);
    try {
      const result = await fn();
      if (mountedRef.current) setLoading(false);
      return result;
    } catch (err) {
      if (mountedRef.current) {
        setError(err.message || "Unknown error");
        setLoading(false);
      }
      throw err;
    }
  }, []);

  return { loading, error, execute, clearError: () => setError(null) };
}

// ── Agent API ──────────────────────────────────────────────

export function useAgents() {
  const { loading, error, execute, clearError } = useApiCall();
  const [agents, setAgents] = useState([]);
  const [total, setTotal] = useState(0);

  const fetchAgents = useCallback(
    (limit = 50, offset = 0) =>
      execute(async () => {
        const data = await apiFetch(`/api/agents?limit=${limit}&offset=${offset}`);
        setAgents(data.agents);
        setTotal(data.total);
        return data;
      }),
    [execute]
  );

  const createAgent = useCallback(
    (agentData) =>
      execute(async () => {
        const created = await apiFetch("/api/agents", {
          method: "POST",
          body: JSON.stringify(agentData),
        });
        setAgents((prev) => [created, ...prev]);
        setTotal((prev) => prev + 1);
        return created;
      }),
    [execute]
  );

  const updateAgent = useCallback(
    (id, updates) =>
      execute(async () => {
        const updated = await apiFetch(`/api/agents/${id}`, {
          method: "PUT",
          body: JSON.stringify(updates),
        });
        setAgents((prev) => prev.map((a) => (a.id === id ? updated : a)));
        return updated;
      }),
    [execute]
  );

  const deleteAgent = useCallback(
    (id) =>
      execute(async () => {
        await apiFetch(`/api/agents/${id}`, { method: "DELETE" });
        setAgents((prev) => prev.filter((a) => a.id !== id));
        setTotal((prev) => prev - 1);
      }),
    [execute]
  );

  return {
    agents,
    total,
    loading,
    error,
    clearError,
    fetchAgents,
    createAgent,
    updateAgent,
    deleteAgent,
  };
}

// ── Run API ────────────────────────────────────────────────

export function useRuns() {
  const { loading, error, execute, clearError } = useApiCall();
  const [runs, setRuns] = useState([]);
  const [total, setTotal] = useState(0);
  const [currentRun, setCurrentRun] = useState(null);

  const fetchRuns = useCallback(
    (params = {}) =>
      execute(async () => {
        const query = new URLSearchParams();
        if (params.agent_id) query.set("agent_id", params.agent_id);
        if (params.status) query.set("status", params.status);
        if (params.limit) query.set("limit", params.limit);
        const data = await apiFetch(`/api/runs?${query}`);
        setRuns(data.runs);
        setTotal(data.total);
        return data;
      }),
    [execute]
  );

  const fetchRun = useCallback(
    (runId) =>
      execute(async () => {
        const data = await apiFetch(`/api/runs/${runId}?include_steps=true`);
        setCurrentRun(data);
        return data;
      }),
    [execute]
  );

  const startRun = useCallback(
    (agentId, task, stream = false) =>
      execute(async () => {
        const data = await apiFetch("/api/runs", {
          method: "POST",
          body: JSON.stringify({ agent_id: agentId, task, stream }),
        });
        setCurrentRun(data);
        setRuns((prev) => [data, ...prev]);
        return data;
      }),
    [execute]
  );

  const cancelRun = useCallback(
    (runId) =>
      execute(async () => {
        const data = await apiFetch(`/api/runs/${runId}/cancel`, {
          method: "POST",
        });
        return data;
      }),
    [execute]
  );

  return {
    runs,
    total,
    currentRun,
    loading,
    error,
    clearError,
    fetchRuns,
    fetchRun,
    startRun,
    cancelRun,
  };
}

// ── Tool API ───────────────────────────────────────────────

export function useTools() {
  const { loading, error, execute, clearError } = useApiCall();
  const [tools, setTools] = useState([]);

  const fetchTools = useCallback(
    () =>
      execute(async () => {
        const data = await apiFetch("/api/tools");
        setTools(data.tools);
        return data;
      }),
    [execute]
  );

  const testTool = useCallback(
    (toolName, inputData) =>
      execute(async () => {
        return await apiFetch("/api/tools/test", {
          method: "POST",
          body: JSON.stringify({ tool_name: toolName, input_data: inputData }),
        });
      }),
    [execute]
  );

  return { tools, loading, error, clearError, fetchTools, testTool };
}

// ── Memory API ─────────────────────────────────────────────

export function useMemory() {
  const { loading, error, execute, clearError } = useApiCall();
  const [memories, setMemories] = useState([]);

  const fetchMemories = useCallback(
    (agentId, limit = 50) =>
      execute(async () => {
        const data = await apiFetch(`/api/memory/${agentId}?limit=${limit}`);
        setMemories(data.entries);
        return data;
      }),
    [execute]
  );

  const searchMemories = useCallback(
    (agentId, query, limit = 10, threshold = 0.7) =>
      execute(async () => {
        const data = await apiFetch(`/api/memory/${agentId}/search`, {
          method: "POST",
          body: JSON.stringify({ query, limit, threshold }),
        });
        setMemories(data.entries);
        return data;
      }),
    [execute]
  );

  const clearMemories = useCallback(
    (agentId) =>
      execute(async () => {
        await apiFetch(`/api/memory/${agentId}`, { method: "DELETE" });
        setMemories([]);
      }),
    [execute]
  );

  return { memories, loading, error, clearError, fetchMemories, searchMemories, clearMemories };
}

// ── SSE Stream Hook ────────────────────────────────────────

export function useRunStream() {
  const [steps, setSteps] = useState([]);
  const [status, setStatus] = useState(null);
  const [connected, setConnected] = useState(false);
  const eventSourceRef = useRef(null);

  const connect = useCallback((runId) => {
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
    }

    setSteps([]);
    setStatus(null);

    const url = `${API_BASE}/api/runs/${runId}/stream`;
    const es = new EventSource(url);
    eventSourceRef.current = es;

    es.onopen = () => setConnected(true);

    es.addEventListener("step", (e) => {
      const data = JSON.parse(e.data);
      setSteps((prev) => [...prev, data.step]);
    });

    es.addEventListener("status", (e) => {
      const data = JSON.parse(e.data);
      setStatus(data);
    });

    es.addEventListener("done", () => {
      es.close();
      setConnected(false);
    });

    es.onerror = () => {
      es.close();
      setConnected(false);
    };
  }, []);

  const disconnect = useCallback(() => {
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
      eventSourceRef.current = null;
    }
    setConnected(false);
  }, []);

  useEffect(() => {
    return () => {
      if (eventSourceRef.current) {
        eventSourceRef.current.close();
      }
    };
  }, []);

  return { steps, status, connected, connect, disconnect };
}

export { API_BASE, apiFetch, ApiError };
