/**
 * AgentForge — Root application component.
 *
 * Provides navigation between Dashboard, AgentBuilder,
 * RunViewer, ToolConfigurator, and MemoryInspector.
 */

import React, { useState } from "react";
import Dashboard from "./components/Dashboard";
import AgentBuilder from "./components/AgentBuilder";
import RunViewer from "./components/RunViewer";
import ToolConfigurator from "./components/ToolConfigurator";
import MemoryInspector from "./components/MemoryInspector";

const NAV_ITEMS = [
  { id: "dashboard", label: "Dashboard", icon: "⊞" },
  { id: "run", label: "Run Agent", icon: "▶" },
  { id: "tools", label: "Tools", icon: "🔧" },
  { id: "memory", label: "Memory", icon: "🧠" },
];

function Sidebar({ currentView, onNavigate }) {
  return (
    <div
      style={{
        width: 220,
        background: "#18181b",
        borderRight: "1px solid #27273a",
        padding: "24px 0",
        display: "flex",
        flexDirection: "column",
        flexShrink: 0,
      }}
    >
      {/* Logo */}
      <div
        style={{
          padding: "0 20px",
          marginBottom: 32,
          display: "flex",
          alignItems: "center",
          gap: 10,
        }}
      >
        <span style={{ fontSize: 22 }}>⚡</span>
        <span
          style={{
            color: "#e4e4e7",
            fontSize: 18,
            fontWeight: 700,
            letterSpacing: "-0.02em",
          }}
        >
          AgentForge
        </span>
      </div>

      {/* Nav items */}
      <nav style={{ display: "flex", flexDirection: "column", gap: 2 }}>
        {NAV_ITEMS.map((item) => {
          const active = currentView === item.id;
          return (
            <div
              key={item.id}
              onClick={() => onNavigate(item.id)}
              style={{
                display: "flex",
                alignItems: "center",
                gap: 10,
                padding: "10px 20px",
                cursor: "pointer",
                background: active ? "#27273a" : "transparent",
                borderRight: active ? "2px solid #8b5cf6" : "2px solid transparent",
                transition: "all 0.15s",
                color: active ? "#e4e4e7" : "#71717a",
                fontSize: 14,
                fontWeight: active ? 600 : 400,
              }}
              onMouseEnter={(e) => {
                if (!active) e.currentTarget.style.background = "#1e1e2e";
              }}
              onMouseLeave={(e) => {
                if (!active) e.currentTarget.style.background = "transparent";
              }}
            >
              <span style={{ fontSize: 16, width: 20, textAlign: "center" }}>
                {item.icon}
              </span>
              {item.label}
            </div>
          );
        })}
      </nav>

      {/* Bottom info */}
      <div
        style={{
          marginTop: "auto",
          padding: "16px 20px",
          borderTop: "1px solid #27273a",
        }}
      >
        <div style={{ color: "#52525b", fontSize: 11 }}>AgentForge v0.1.0</div>
        <div style={{ color: "#3f3f46", fontSize: 11, marginTop: 2 }}>
          Multi-Agent Orchestration
        </div>
      </div>
    </div>
  );
}

export default function App() {
  const [view, setView] = useState("dashboard");
  const [viewParams, setViewParams] = useState({});

  const handleNavigate = (target, id) => {
    setView(target);
    setViewParams(id ? { id } : {});
  };

  const renderView = () => {
    switch (view) {
      case "dashboard":
        return <Dashboard onNavigate={handleNavigate} />;
      case "builder":
        return (
          <AgentBuilder
            agentId={viewParams.id}
            onNavigate={handleNavigate}
            onSaved={(agent) => handleNavigate("dashboard")}
          />
        );
      case "run":
        return (
          <RunViewer
            runId={viewParams.id}
            onNavigate={handleNavigate}
          />
        );
      case "tools":
        return <ToolConfigurator onNavigate={handleNavigate} />;
      case "memory":
        return <MemoryInspector onNavigate={handleNavigate} />;
      default:
        return <Dashboard onNavigate={handleNavigate} />;
    }
  };

  return (
    <div
      style={{
        display: "flex",
        height: "100vh",
        background: "#0f0f14",
        color: "#e4e4e7",
        fontFamily:
          '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif',
      }}
    >
      <Sidebar currentView={view} onNavigate={handleNavigate} />
      <main
        style={{
          flex: 1,
          overflow: "auto",
          background: "#0f0f14",
        }}
      >
        {renderView()}
      </main>

      {/* Global pulse animation for live indicator */}
      <style>{`
        @keyframes pulse {
          0%, 100% { opacity: 1; transform: scale(1); }
          50% { opacity: 0.5; transform: scale(1.2); }
        }
      `}</style>
    </div>
  );
}
