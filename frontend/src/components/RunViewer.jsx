/**
 * RunViewer — start runs, watch live execution, and review results.
 */

import React, { useState, useEffect } from "react";
import { useAgents, useRuns, useRunStream } from "../hooks/useApi";
import StepTimeline from "./StepTimeline";

const STATUS_COLORS = {
  completed: "#22c55e",
  running: "#3b82f6",
  failed: "#ef4444",
  cancelled: "#a1a1aa",
  pending: "#f59e0b",
};

export default function RunViewer({ runId, onNavigate }) {
  const { agents, fetchAgents } = useAgents();
  const { currentRun, fetchRun, startRun, cancelRun, loading } = useRuns();
  const { steps: liveSteps, status: liveStatus, connected, connect } =
    useRunStream();

  const [selectedAgent, setSelectedAgent] = useState("");
  const [task, setTask] = useState("");
  const [useStreaming, setUseStreaming] = useState(true);
  const [isStarting, setIsStarting] = useState(false);

  useEffect(() => {
    fetchAgents();
    if (runId) {
      fetchRun(runId);
    }
  }, [runId]);

  // Auto-select first agent
  useEffect(() => {
    if (!selectedAgent && agents.length > 0) {
      setSelectedAgent(agents[0].id);
    }
  }, [agents, selectedAgent]);

  const handleStart = async () => {
    if (!selectedAgent || !task.trim()) return;

    setIsStarting(true);
    try {
      const run = await startRun(selectedAgent, task, useStreaming);
      if (useStreaming) {
        connect(run.id);
      }
    } catch (err) {
      console.error("Failed to start run:", err);
    } finally {
      setIsStarting(false);
    }
  };

  const handleCancel = async () => {
    if (currentRun) {
      await cancelRun(currentRun.id);
    }
  };

  const isRunning =
    connected || currentRun?.status === "running" || currentRun?.status === "pending";

  // Use live steps if streaming, otherwise from the fetched run
  const displaySteps =
    liveSteps.length > 0 ? liveSteps : currentRun?.steps || [];

  const displayStatus =
    liveStatus?.status || currentRun?.status || null;

  return (
    <div style={{ padding: "32px 40px", maxWidth: 900, margin: "0 auto" }}>
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: 16,
          marginBottom: 32,
        }}
      >
        <button
          onClick={() => onNavigate?.("dashboard")}
          style={{
            background: "none",
            border: "none",
            color: "#71717a",
            fontSize: 14,
            cursor: "pointer",
          }}
        >
          ← Back
        </button>
        <h1
          style={{
            fontSize: 24,
            fontWeight: 700,
            color: "#e4e4e7",
            margin: 0,
          }}
        >
          {runId ? "Run Details" : "Run Agent"}
        </h1>
      </div>

      {/* New Run Form */}
      {!runId && (
        <div
          style={{
            background: "#1e1e2e",
            borderRadius: 12,
            padding: 24,
            marginBottom: 24,
          }}
        >
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "1fr 1fr",
              gap: 16,
              marginBottom: 16,
            }}
          >
            <div>
              <label
                style={{
                  display: "block",
                  color: "#a1a1aa",
                  fontSize: 12,
                  fontWeight: 600,
                  textTransform: "uppercase",
                  marginBottom: 6,
                }}
              >
                Agent
              </label>
              <select
                value={selectedAgent}
                onChange={(e) => setSelectedAgent(e.target.value)}
                style={{
                  width: "100%",
                  padding: "10px 14px",
                  background: "#27273a",
                  border: "1px solid #3f3f50",
                  borderRadius: 8,
                  color: "#e4e4e7",
                  fontSize: 14,
                  outline: "none",
                  boxSizing: "border-box",
                }}
              >
                {agents.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name} ({a.provider})
                  </option>
                ))}
              </select>
            </div>

            <div style={{ display: "flex", alignItems: "flex-end", gap: 12 }}>
              <label
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 6,
                  color: "#a1a1aa",
                  fontSize: 13,
                  cursor: "pointer",
                }}
              >
                <input
                  type="checkbox"
                  checked={useStreaming}
                  onChange={(e) => setUseStreaming(e.target.checked)}
                  style={{ accentColor: "#8b5cf6" }}
                />
                Live streaming
              </label>
            </div>
          </div>

          <label
            style={{
              display: "block",
              color: "#a1a1aa",
              fontSize: 12,
              fontWeight: 600,
              textTransform: "uppercase",
              marginBottom: 6,
            }}
          >
            Task
          </label>
          <textarea
            value={task}
            onChange={(e) => setTask(e.target.value)}
            placeholder="Describe the task for the agent..."
            rows={3}
            style={{
              width: "100%",
              padding: "10px 14px",
              background: "#27273a",
              border: "1px solid #3f3f50",
              borderRadius: 8,
              color: "#e4e4e7",
              fontSize: 14,
              outline: "none",
              resize: "vertical",
              fontFamily: "inherit",
              marginBottom: 16,
              boxSizing: "border-box",
            }}
          />

          <div style={{ display: "flex", gap: 12 }}>
            <button
              onClick={handleStart}
              disabled={isStarting || !task.trim() || !selectedAgent}
              style={{
                padding: "10px 24px",
                background: isStarting ? "#4c1d95" : "#8b5cf6",
                color: "#fff",
                border: "none",
                borderRadius: 8,
                fontSize: 14,
                fontWeight: 600,
                cursor:
                  isStarting || !task.trim() ? "not-allowed" : "pointer",
              }}
            >
              {isStarting ? "Starting..." : "▶ Run Agent"}
            </button>
            {isRunning && (
              <button
                onClick={handleCancel}
                style={{
                  padding: "10px 24px",
                  background: "#3b1118",
                  color: "#f87171",
                  border: "1px solid #7f1d1d",
                  borderRadius: 8,
                  fontSize: 14,
                  fontWeight: 600,
                  cursor: "pointer",
                }}
              >
                ■ Cancel
              </button>
            )}
          </div>
        </div>
      )}

      {/* Run Info Header */}
      {currentRun && (
        <div
          style={{
            background: "#1e1e2e",
            borderRadius: 12,
            padding: 20,
            marginBottom: 24,
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: 12,
          }}
        >
          <div>
            <div style={{ color: "#71717a", fontSize: 12, marginBottom: 4 }}>
              Run {currentRun.id}
            </div>
            <div
              style={{
                color: "#e4e4e7",
                fontSize: 15,
                fontWeight: 500,
                maxWidth: 500,
                overflow: "hidden",
                textOverflow: "ellipsis",
                whiteSpace: "nowrap",
              }}
            >
              {currentRun.task}
            </div>
          </div>

          <div style={{ display: "flex", gap: 16, alignItems: "center" }}>
            <span
              style={{
                padding: "4px 12px",
                borderRadius: 999,
                fontSize: 13,
                fontWeight: 600,
                background: `${STATUS_COLORS[displayStatus] || "#a1a1aa"}22`,
                color: STATUS_COLORS[displayStatus] || "#a1a1aa",
                border: `1px solid ${STATUS_COLORS[displayStatus] || "#a1a1aa"}44`,
              }}
            >
              {displayStatus || "unknown"}
            </span>
            {currentRun.duration_ms && (
              <span style={{ color: "#71717a", fontSize: 13 }}>
                {(currentRun.duration_ms / 1000).toFixed(1)}s
              </span>
            )}
            <span style={{ color: "#71717a", fontSize: 13 }}>
              {currentRun.total_tokens} tokens
            </span>
          </div>
        </div>
      )}

      {/* Step Timeline */}
      {(displaySteps.length > 0 || isRunning) && (
        <div
          style={{
            background: "#1e1e2e",
            borderRadius: 12,
            padding: 24,
          }}
        >
          <h2
            style={{
              fontSize: 16,
              fontWeight: 600,
              color: "#e4e4e7",
              margin: "0 0 16px 0",
            }}
          >
            Execution Steps
          </h2>
          <StepTimeline steps={displaySteps} isLive={isRunning} />
        </div>
      )}

      {/* Final Result */}
      {displayStatus === "completed" && currentRun?.result && (
        <div
          style={{
            background: "#052e16",
            border: "1px solid #14532d",
            borderRadius: 12,
            padding: 24,
            marginTop: 24,
          }}
        >
          <h3
            style={{
              color: "#4ade80",
              fontSize: 14,
              fontWeight: 600,
              margin: "0 0 12px 0",
            }}
          >
            ✅ Final Result
          </h3>
          <pre
            style={{
              color: "#d4d4d8",
              fontSize: 14,
              lineHeight: 1.6,
              whiteSpace: "pre-wrap",
              margin: 0,
              fontFamily: "inherit",
            }}
          >
            {currentRun.result}
          </pre>
        </div>
      )}

      {/* Error */}
      {displayStatus === "failed" && currentRun?.error && (
        <div
          style={{
            background: "#3b1118",
            border: "1px solid #7f1d1d",
            borderRadius: 12,
            padding: 24,
            marginTop: 24,
          }}
        >
          <h3
            style={{
              color: "#f87171",
              fontSize: 14,
              fontWeight: 600,
              margin: "0 0 12px 0",
            }}
          >
            ❌ Error
          </h3>
          <pre
            style={{
              color: "#fca5a5",
              fontSize: 13,
              whiteSpace: "pre-wrap",
              margin: 0,
              fontFamily: "monospace",
            }}
          >
            {currentRun.error}
          </pre>
        </div>
      )}
    </div>
  );
}
