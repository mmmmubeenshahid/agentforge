/**
 * Dashboard — main overview showing agents, recent runs, and system stats.
 */

import React, { useEffect, useState } from "react";
import { useAgents, useRuns, useTools, apiFetch } from "../hooks/useApi";

const STATUS_COLORS = {
  completed: "#22c55e",
  running: "#3b82f6",
  failed: "#ef4444",
  cancelled: "#a1a1aa",
  pending: "#f59e0b",
};

function StatCard({ label, value, color }) {
  return (
    <div
      style={{
        background: "#1e1e2e",
        borderRadius: 12,
        padding: "20px 24px",
        flex: 1,
        minWidth: 180,
      }}
    >
      <div style={{ color: "#a1a1aa", fontSize: 13, marginBottom: 6 }}>
        {label}
      </div>
      <div style={{ color: color || "#e4e4e7", fontSize: 28, fontWeight: 700 }}>
        {value}
      </div>
    </div>
  );
}

function StatusBadge({ status }) {
  const color = STATUS_COLORS[status] || "#a1a1aa";
  return (
    <span
      style={{
        display: "inline-block",
        padding: "2px 10px",
        borderRadius: 999,
        fontSize: 12,
        fontWeight: 600,
        background: `${color}22`,
        color: color,
        border: `1px solid ${color}44`,
      }}
    >
      {status}
    </span>
  );
}

export default function Dashboard({ onNavigate }) {
  const { agents, fetchAgents } = useAgents();
  const { runs, fetchRuns } = useRuns();
  const { tools, fetchTools } = useTools();
  const [stats, setStats] = useState(null);

  useEffect(() => {
    fetchAgents();
    fetchRuns({ limit: 10 });
    fetchTools();
    apiFetch("/health")
      .then((data) => setStats(data.stats))
      .catch(() => {});
  }, []);

  return (
    <div style={{ padding: "32px 40px", maxWidth: 1200, margin: "0 auto" }}>
      <h1
        style={{
          fontSize: 28,
          fontWeight: 700,
          color: "#e4e4e7",
          marginBottom: 8,
        }}
      >
        AgentForge
      </h1>
      <p style={{ color: "#71717a", marginBottom: 32 }}>
        Multi-agent orchestration dashboard
      </p>

      {/* Stats Row */}
      <div style={{ display: "flex", gap: 16, marginBottom: 32, flexWrap: "wrap" }}>
        <StatCard label="Agents" value={agents.length} color="#8b5cf6" />
        <StatCard label="Tools" value={tools.length} color="#06b6d4" />
        <StatCard
          label="Total Runs"
          value={stats?.total_runs ?? "—"}
          color="#3b82f6"
        />
        <StatCard
          label="Tokens Used"
          value={
            stats?.total_tokens
              ? `${(stats.total_tokens / 1000).toFixed(1)}k`
              : "—"
          }
          color="#f59e0b"
        />
      </div>

      {/* Two-column layout */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 24 }}>
        {/* Agents Panel */}
        <div
          style={{
            background: "#1e1e2e",
            borderRadius: 12,
            padding: 24,
          }}
        >
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              marginBottom: 16,
            }}
          >
            <h2
              style={{ fontSize: 18, fontWeight: 600, color: "#e4e4e7", margin: 0 }}
            >
              Agents
            </h2>
            <button
              onClick={() => onNavigate?.("builder")}
              style={{
                background: "#8b5cf6",
                color: "#fff",
                border: "none",
                borderRadius: 8,
                padding: "6px 14px",
                fontSize: 13,
                cursor: "pointer",
              }}
            >
              + New Agent
            </button>
          </div>

          {agents.length === 0 ? (
            <p style={{ color: "#71717a", fontSize: 14 }}>
              No agents configured yet.
            </p>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              {agents.map((agent) => (
                <div
                  key={agent.id}
                  onClick={() => onNavigate?.("builder", agent.id)}
                  style={{
                    padding: "12px 16px",
                    background: "#27273a",
                    borderRadius: 8,
                    cursor: "pointer",
                    transition: "background 0.15s",
                  }}
                  onMouseEnter={(e) =>
                    (e.currentTarget.style.background = "#2e2e44")
                  }
                  onMouseLeave={(e) =>
                    (e.currentTarget.style.background = "#27273a")
                  }
                >
                  <div
                    style={{
                      fontWeight: 600,
                      color: "#e4e4e7",
                      fontSize: 14,
                    }}
                  >
                    {agent.name}
                  </div>
                  <div
                    style={{
                      color: "#71717a",
                      fontSize: 12,
                      marginTop: 4,
                    }}
                  >
                    {agent.provider}/{agent.model || "default"} · {agent.tools.length} tools
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Recent Runs Panel */}
        <div
          style={{
            background: "#1e1e2e",
            borderRadius: 12,
            padding: 24,
          }}
        >
          <h2
            style={{
              fontSize: 18,
              fontWeight: 600,
              color: "#e4e4e7",
              margin: "0 0 16px 0",
            }}
          >
            Recent Runs
          </h2>

          {runs.length === 0 ? (
            <p style={{ color: "#71717a", fontSize: 14 }}>No runs yet.</p>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              {runs.map((run) => (
                <div
                  key={run.id}
                  onClick={() => onNavigate?.("run", run.id)}
                  style={{
                    padding: "12px 16px",
                    background: "#27273a",
                    borderRadius: 8,
                    cursor: "pointer",
                    transition: "background 0.15s",
                  }}
                  onMouseEnter={(e) =>
                    (e.currentTarget.style.background = "#2e2e44")
                  }
                  onMouseLeave={(e) =>
                    (e.currentTarget.style.background = "#27273a")
                  }
                >
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                    }}
                  >
                    <span
                      style={{
                        color: "#e4e4e7",
                        fontSize: 14,
                        fontWeight: 500,
                        overflow: "hidden",
                        textOverflow: "ellipsis",
                        whiteSpace: "nowrap",
                        maxWidth: 280,
                      }}
                    >
                      {run.task}
                    </span>
                    <StatusBadge status={run.status} />
                  </div>
                  <div
                    style={{
                      color: "#71717a",
                      fontSize: 12,
                      marginTop: 4,
                    }}
                  >
                    {run.total_steps} steps · {run.total_tokens} tokens
                    {run.duration_ms ? ` · ${(run.duration_ms / 1000).toFixed(1)}s` : ""}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Available Tools */}
      <div
        style={{
          background: "#1e1e2e",
          borderRadius: 12,
          padding: 24,
          marginTop: 24,
        }}
      >
        <h2
          style={{
            fontSize: 18,
            fontWeight: 600,
            color: "#e4e4e7",
            margin: "0 0 16px 0",
          }}
        >
          Available Tools
        </h2>
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fill, minmax(280, 1fr))",
            gap: 12,
          }}
        >
          {tools.map((tool) => (
            <div
              key={tool.name}
              style={{
                padding: "12px 16px",
                background: "#27273a",
                borderRadius: 8,
              }}
            >
              <div style={{ color: "#06b6d4", fontWeight: 600, fontSize: 14 }}>
                {tool.name}
              </div>
              <div
                style={{
                  color: "#a1a1aa",
                  fontSize: 12,
                  marginTop: 4,
                  lineHeight: 1.4,
                }}
              >
                {tool.description.slice(0, 120)}
                {tool.description.length > 120 ? "..." : ""}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
