/**
 * AgentBuilder — create and configure agents with tools, prompts, and settings.
 */

import React, { useState, useEffect } from "react";
import { useAgents, useTools } from "../hooks/useApi";

const PROVIDERS = [
  { value: "openai", label: "OpenAI" },
  { value: "anthropic", label: "Anthropic" },
  { value: "mock", label: "Mock (Testing)" },
];

const MODELS = {
  openai: ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo"],
  anthropic: ["claude-sonnet-4-6", "claude-haiku-4-5-20251001", "claude-opus-4-6"],
  mock: ["mock-default"],
};

function FormField({ label, children, hint }) {
  return (
    <div style={{ marginBottom: 20 }}>
      <label
        style={{
          display: "block",
          color: "#a1a1aa",
          fontSize: 13,
          fontWeight: 600,
          marginBottom: 6,
          textTransform: "uppercase",
          letterSpacing: "0.05em",
        }}
      >
        {label}
      </label>
      {children}
      {hint && (
        <div style={{ color: "#52525b", fontSize: 12, marginTop: 4 }}>{hint}</div>
      )}
    </div>
  );
}

function TextInput({ value, onChange, placeholder, ...props }) {
  return (
    <input
      type="text"
      value={value}
      onChange={(e) => onChange(e.target.value)}
      placeholder={placeholder}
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
      {...props}
    />
  );
}

function Select({ value, onChange, options }) {
  return (
    <select
      value={value}
      onChange={(e) => onChange(e.target.value)}
      style={{
        width: "100%",
        padding: "10px 14px",
        background: "#27273a",
        border: "1px solid #3f3f50",
        borderRadius: 8,
        color: "#e4e4e7",
        fontSize: 14,
        outline: "none",
        appearance: "none",
        boxSizing: "border-box",
      }}
    >
      {options.map((opt) => (
        <option key={opt.value} value={opt.value}>
          {opt.label}
        </option>
      ))}
    </select>
  );
}

export default function AgentBuilder({ agentId, onNavigate, onSaved }) {
  const { agents, createAgent, updateAgent, fetchAgents } = useAgents();
  const { tools, fetchTools } = useTools();

  const [form, setForm] = useState({
    name: "",
    system_prompt: "",
    provider: "mock",
    model: "mock-default",
    tools: [],
    max_steps: 25,
    temperature: 0.7,
  });
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState(null);

  useEffect(() => {
    fetchTools();
    if (agentId) {
      fetchAgents().then(() => {});
    }
  }, [agentId]);

  useEffect(() => {
    if (agentId && agents.length > 0) {
      const agent = agents.find((a) => a.id === agentId);
      if (agent) {
        setForm({
          name: agent.name,
          system_prompt: agent.system_prompt,
          provider: agent.provider,
          model: agent.model,
          tools: agent.tools,
          max_steps: agent.max_steps,
          temperature: agent.temperature,
        });
      }
    }
  }, [agentId, agents]);

  const handleToolToggle = (toolName) => {
    setForm((prev) => ({
      ...prev,
      tools: prev.tools.includes(toolName)
        ? prev.tools.filter((t) => t !== toolName)
        : [...prev.tools, toolName],
    }));
  };

  const handleSave = async () => {
    if (!form.name.trim()) {
      setMessage({ type: "error", text: "Agent name is required" });
      return;
    }

    setSaving(true);
    setMessage(null);

    try {
      if (agentId) {
        await updateAgent(agentId, form);
        setMessage({ type: "success", text: "Agent updated" });
      } else {
        const created = await createAgent(form);
        setMessage({ type: "success", text: `Agent "${created.name}" created` });
        onSaved?.(created);
      }
    } catch (err) {
      setMessage({ type: "error", text: err.message });
    } finally {
      setSaving(false);
    }
  };

  const modelOptions = (MODELS[form.provider] || []).map((m) => ({
    value: m,
    label: m,
  }));

  return (
    <div style={{ padding: "32px 40px", maxWidth: 800, margin: "0 auto" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 16, marginBottom: 32 }}>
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
        <h1 style={{ fontSize: 24, fontWeight: 700, color: "#e4e4e7", margin: 0 }}>
          {agentId ? "Edit Agent" : "Create Agent"}
        </h1>
      </div>

      {message && (
        <div
          style={{
            padding: "10px 16px",
            borderRadius: 8,
            marginBottom: 20,
            fontSize: 14,
            background: message.type === "error" ? "#3b1118" : "#0f2a1b",
            color: message.type === "error" ? "#f87171" : "#4ade80",
            border: `1px solid ${message.type === "error" ? "#7f1d1d" : "#14532d"}`,
          }}
        >
          {message.text}
        </div>
      )}

      <div style={{ background: "#1e1e2e", borderRadius: 12, padding: 28 }}>
        <FormField label="Name">
          <TextInput
            value={form.name}
            onChange={(v) => setForm((f) => ({ ...f, name: v }))}
            placeholder="Research Assistant"
          />
        </FormField>

        <FormField label="System Prompt" hint="Instructions for the agent's behavior">
          <textarea
            value={form.system_prompt}
            onChange={(e) =>
              setForm((f) => ({ ...f, system_prompt: e.target.value }))
            }
            placeholder="You are a thorough research assistant..."
            rows={6}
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
              lineHeight: 1.5,
              boxSizing: "border-box",
            }}
          />
        </FormField>

        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
          <FormField label="Provider">
            <Select
              value={form.provider}
              onChange={(v) =>
                setForm((f) => ({
                  ...f,
                  provider: v,
                  model: (MODELS[v] || [""])[0],
                }))
              }
              options={PROVIDERS}
            />
          </FormField>

          <FormField label="Model">
            <Select
              value={form.model}
              onChange={(v) => setForm((f) => ({ ...f, model: v }))}
              options={modelOptions}
            />
          </FormField>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
          <FormField label="Max Steps" hint="Maximum reasoning steps per run">
            <input
              type="number"
              min={1}
              max={100}
              value={form.max_steps}
              onChange={(e) =>
                setForm((f) => ({ ...f, max_steps: parseInt(e.target.value) || 25 }))
              }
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
            />
          </FormField>

          <FormField label="Temperature" hint="0 = deterministic, 2 = creative">
            <input
              type="range"
              min={0}
              max={2}
              step={0.1}
              value={form.temperature}
              onChange={(e) =>
                setForm((f) => ({ ...f, temperature: parseFloat(e.target.value) }))
              }
              style={{ width: "100%", accentColor: "#8b5cf6" }}
            />
            <div style={{ color: "#a1a1aa", fontSize: 13, marginTop: 4 }}>
              {form.temperature}
            </div>
          </FormField>
        </div>

        <FormField label="Tools" hint="Select tools this agent can use">
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fill, minmax(200px, 1fr))",
              gap: 8,
            }}
          >
            {tools.map((tool) => {
              const selected = form.tools.includes(tool.name);
              return (
                <div
                  key={tool.name}
                  onClick={() => handleToolToggle(tool.name)}
                  style={{
                    padding: "10px 14px",
                    borderRadius: 8,
                    cursor: "pointer",
                    background: selected ? "#2e1065" : "#27273a",
                    border: `1px solid ${selected ? "#7c3aed" : "#3f3f50"}`,
                    transition: "all 0.15s",
                  }}
                >
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: 8,
                    }}
                  >
                    <span style={{ fontSize: 16 }}>
                      {selected ? "☑" : "☐"}
                    </span>
                    <span
                      style={{
                        color: selected ? "#c4b5fd" : "#a1a1aa",
                        fontSize: 13,
                        fontWeight: 600,
                      }}
                    >
                      {tool.name}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </FormField>

        <button
          onClick={handleSave}
          disabled={saving}
          style={{
            width: "100%",
            padding: "12px 24px",
            background: saving ? "#4c1d95" : "#8b5cf6",
            color: "#fff",
            border: "none",
            borderRadius: 8,
            fontSize: 15,
            fontWeight: 600,
            cursor: saving ? "not-allowed" : "pointer",
            marginTop: 8,
          }}
        >
          {saving ? "Saving..." : agentId ? "Update Agent" : "Create Agent"}
        </button>
      </div>
    </div>
  );
}
