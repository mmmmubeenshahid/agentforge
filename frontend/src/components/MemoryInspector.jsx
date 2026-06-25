/**
 * MemoryInspector — view, search, and manage agent memory stores.
 */

import React, { useState, useEffect } from "react";
import { useAgents, useMemory } from "../hooks/useApi";

const TYPE_COLORS = {
  conversation: "#8b5cf6",
  knowledge: "#06b6d4",
  observation: "#f59e0b",
  tool_result: "#22c55e",
};

function MemoryCard({ entry }) {
  const [expanded, setExpanded] = useState(false);
  const color = TYPE_COLORS[entry.entry_type] || "#a1a1aa";

  return (
    <div
      style={{
        background: "#27273a",
        borderRadius: 8,
        padding: "14px 18px",
        borderLeft: `3px solid ${color}`,
      }}
    >
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          marginBottom: 6,
        }}
      >
        <span
          style={{
            fontSize: 11,
            fontWeight: 600,
            textTransform: "uppercase",
            color: color,
            letterSpacing: "0.05em",
          }}
        >
          {entry.entry_type}
        </span>
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          {entry.similarity != null && (
            <span style={{ color: "#22c55e", fontSize: 11, fontWeight: 600 }}>
              {(entry.similarity * 100).toFixed(0)}% match
            </span>
          )}
          <span style={{ color: "#52525b", fontSize: 11 }}>
            {entry.created_at
              ? new Date(entry.created_at).toLocaleString()
              : ""}
          </span>
        </div>
      </div>

      <pre
        style={{
          color: "#d4d4d8",
          fontSize: 13,
          lineHeight: 1.5,
          whiteSpace: "pre-wrap",
          wordBreak: "break-word",
          margin: 0,
          fontFamily: "inherit",
          maxHeight: expanded ? "none" : 120,
          overflow: "hidden",
        }}
      >
        {entry.content}
      </pre>

      {entry.content.length > 200 && (
        <button
          onClick={() => setExpanded(!expanded)}
          style={{
            background: "none",
            border: "none",
            color: color,
            fontSize: 12,
            cursor: "pointer",
            padding: "4px 0",
            marginTop: 4,
          }}
        >
          {expanded ? "Show less ▲" : "Show more ▼"}
        </button>
      )}

      {expanded && Object.keys(entry.metadata || {}).length > 0 && (
        <div style={{ marginTop: 8 }}>
          <div
            style={{
              color: "#52525b",
              fontSize: 11,
              fontWeight: 600,
              textTransform: "uppercase",
              marginBottom: 4,
            }}
          >
            Metadata
          </div>
          <pre
            style={{
              background: "#1e1e2e",
              borderRadius: 4,
              padding: 8,
              color: "#71717a",
              fontSize: 11,
              fontFamily: "monospace",
              margin: 0,
            }}
          >
            {JSON.stringify(entry.metadata, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
}

export default function MemoryInspector({ onNavigate }) {
  const { agents, fetchAgents } = useAgents();
  const { memories, fetchMemories, searchMemories, clearMemories, loading } =
    useMemory();

  const [selectedAgent, setSelectedAgent] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [isSearchMode, setIsSearchMode] = useState(false);

  useEffect(() => {
    fetchAgents();
  }, []);

  useEffect(() => {
    if (!selectedAgent && agents.length > 0) {
      setSelectedAgent(agents[0].id);
    }
  }, [agents, selectedAgent]);

  useEffect(() => {
    if (selectedAgent) {
      fetchMemories(selectedAgent);
      setIsSearchMode(false);
      setSearchQuery("");
    }
  }, [selectedAgent]);

  const handleSearch = async () => {
    if (!selectedAgent || !searchQuery.trim()) return;
    setIsSearchMode(true);
    await searchMemories(selectedAgent, searchQuery);
  };

  const handleClear = async () => {
    if (
      !selectedAgent ||
      !window.confirm("Clear all memories for this agent?")
    )
      return;
    await clearMemories(selectedAgent);
  };

  const handleShowAll = () => {
    setIsSearchMode(false);
    setSearchQuery("");
    if (selectedAgent) fetchMemories(selectedAgent);
  };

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
          Memory Inspector
        </h1>
      </div>

      {/* Controls */}
      <div
        style={{
          background: "#1e1e2e",
          borderRadius: 12,
          padding: 20,
          marginBottom: 24,
        }}
      >
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "250px 1fr auto",
            gap: 12,
            alignItems: "end",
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
                padding: "8px 12px",
                background: "#27273a",
                border: "1px solid #3f3f50",
                borderRadius: 6,
                color: "#e4e4e7",
                fontSize: 13,
                boxSizing: "border-box",
              }}
            >
              {agents.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </select>
          </div>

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
              Semantic Search
            </label>
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleSearch()}
              placeholder="Search memories by meaning..."
              style={{
                width: "100%",
                padding: "8px 12px",
                background: "#27273a",
                border: "1px solid #3f3f50",
                borderRadius: 6,
                color: "#e4e4e7",
                fontSize: 13,
                boxSizing: "border-box",
              }}
            />
          </div>

          <div style={{ display: "flex", gap: 8 }}>
            <button
              onClick={handleSearch}
              disabled={!searchQuery.trim()}
              style={{
                padding: "8px 16px",
                background: "#06b6d4",
                color: "#fff",
                border: "none",
                borderRadius: 6,
                fontSize: 13,
                fontWeight: 600,
                cursor: searchQuery.trim() ? "pointer" : "not-allowed",
              }}
            >
              Search
            </button>
            {isSearchMode && (
              <button
                onClick={handleShowAll}
                style={{
                  padding: "8px 16px",
                  background: "#27273a",
                  color: "#a1a1aa",
                  border: "1px solid #3f3f50",
                  borderRadius: 6,
                  fontSize: 13,
                  cursor: "pointer",
                }}
              >
                Show All
              </button>
            )}
            <button
              onClick={handleClear}
              style={{
                padding: "8px 16px",
                background: "#3b1118",
                color: "#f87171",
                border: "1px solid #7f1d1d",
                borderRadius: 6,
                fontSize: 13,
                cursor: "pointer",
              }}
            >
              Clear
            </button>
          </div>
        </div>
      </div>

      {/* Results */}
      <div>
        <div
          style={{
            color: "#71717a",
            fontSize: 13,
            marginBottom: 12,
          }}
        >
          {isSearchMode
            ? `${memories.length} results for "${searchQuery}"`
            : `${memories.length} memory entries`}
        </div>

        {memories.length === 0 ? (
          <div
            style={{
              background: "#1e1e2e",
              borderRadius: 12,
              padding: 40,
              textAlign: "center",
              color: "#71717a",
              fontSize: 14,
            }}
          >
            {isSearchMode
              ? "No matching memories found."
              : "No memories stored for this agent."}
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            {memories.map((entry, idx) => (
              <MemoryCard key={entry.id || idx} entry={entry} />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
