/**
 * StepTimeline — visual timeline of agent execution steps.
 *
 * Renders each step (thought, tool call, result, final answer)
 * as a vertically connected timeline with icons and details.
 */

import React, { useState } from "react";

const STEP_CONFIG = {
  thought: {
    icon: "💭",
    color: "#8b5cf6",
    label: "Thinking",
    bg: "#2e1065",
  },
  tool_call: {
    icon: "🔧",
    color: "#06b6d4",
    label: "Tool Call",
    bg: "#083344",
  },
  tool_result: {
    icon: "📋",
    color: "#22c55e",
    label: "Tool Result",
    bg: "#052e16",
  },
  observation: {
    icon: "👁",
    color: "#f59e0b",
    label: "Observation",
    bg: "#451a03",
  },
  final_answer: {
    icon: "✅",
    color: "#22c55e",
    label: "Final Answer",
    bg: "#052e16",
  },
  error: {
    icon: "❌",
    color: "#ef4444",
    label: "Error",
    bg: "#450a0a",
  },
  retry: {
    icon: "🔄",
    color: "#f59e0b",
    label: "Retry",
    bg: "#451a03",
  },
};

function StepCard({ step, isLast }) {
  const [expanded, setExpanded] = useState(false);
  const config = STEP_CONFIG[step.step_type] || STEP_CONFIG.observation;

  const hasDetails =
    step.tool_input || (step.content && step.content.length > 200);

  return (
    <div style={{ display: "flex", gap: 16 }}>
      {/* Timeline connector */}
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          width: 40,
          flexShrink: 0,
        }}
      >
        <div
          style={{
            width: 32,
            height: 32,
            borderRadius: "50%",
            background: config.bg,
            border: `2px solid ${config.color}`,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            fontSize: 14,
          }}
        >
          {config.icon}
        </div>
        {!isLast && (
          <div
            style={{
              width: 2,
              flex: 1,
              background: "#3f3f50",
              minHeight: 20,
            }}
          />
        )}
      </div>

      {/* Step content */}
      <div
        style={{
          flex: 1,
          paddingBottom: isLast ? 0 : 16,
          minWidth: 0,
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 8,
            marginBottom: 6,
          }}
        >
          <span
            style={{
              color: config.color,
              fontSize: 12,
              fontWeight: 700,
              textTransform: "uppercase",
              letterSpacing: "0.05em",
            }}
          >
            {config.label}
          </span>
          <span style={{ color: "#52525b", fontSize: 11 }}>
            Step {step.step_number}
          </span>
          {step.duration_ms && (
            <span style={{ color: "#52525b", fontSize: 11 }}>
              · {step.duration_ms}ms
            </span>
          )}
          {step.tokens_used > 0 && (
            <span style={{ color: "#52525b", fontSize: 11 }}>
              · {step.tokens_used} tokens
            </span>
          )}
        </div>

        {/* Tool name */}
        {step.tool_name && (
          <div
            style={{
              display: "inline-block",
              padding: "2px 8px",
              borderRadius: 4,
              background: "#27273a",
              color: "#06b6d4",
              fontSize: 12,
              fontFamily: "monospace",
              marginBottom: 8,
            }}
          >
            {step.tool_name}
          </div>
        )}

        {/* Content */}
        <div
          style={{
            background: "#1e1e2e",
            borderRadius: 8,
            padding: "12px 16px",
            border: `1px solid ${config.color}22`,
          }}
        >
          <pre
            style={{
              color: "#d4d4d8",
              fontSize: 13,
              lineHeight: 1.5,
              margin: 0,
              whiteSpace: "pre-wrap",
              wordBreak: "break-word",
              fontFamily: "inherit",
              maxHeight: expanded ? "none" : 200,
              overflow: "hidden",
            }}
          >
            {step.content}
          </pre>

          {hasDetails && (
            <button
              onClick={() => setExpanded(!expanded)}
              style={{
                background: "none",
                border: "none",
                color: config.color,
                fontSize: 12,
                cursor: "pointer",
                padding: "4px 0",
                marginTop: 4,
              }}
            >
              {expanded ? "Show less ▲" : "Show more ▼"}
            </button>
          )}

          {/* Tool input details */}
          {expanded && step.tool_input && (
            <div style={{ marginTop: 12 }}>
              <div
                style={{
                  color: "#71717a",
                  fontSize: 11,
                  fontWeight: 600,
                  textTransform: "uppercase",
                  marginBottom: 4,
                }}
              >
                Input
              </div>
              <pre
                style={{
                  background: "#27273a",
                  borderRadius: 6,
                  padding: 12,
                  color: "#a1a1aa",
                  fontSize: 12,
                  fontFamily: "monospace",
                  whiteSpace: "pre-wrap",
                  margin: 0,
                  overflow: "auto",
                }}
              >
                {JSON.stringify(step.tool_input, null, 2)}
              </pre>
            </div>
          )}

          {/* Tool output */}
          {expanded && step.tool_output && step.step_type === "tool_result" && (
            <div style={{ marginTop: 12 }}>
              <div
                style={{
                  color: "#71717a",
                  fontSize: 11,
                  fontWeight: 600,
                  textTransform: "uppercase",
                  marginBottom: 4,
                }}
              >
                Output
              </div>
              <pre
                style={{
                  background: "#27273a",
                  borderRadius: 6,
                  padding: 12,
                  color: "#a1a1aa",
                  fontSize: 12,
                  fontFamily: "monospace",
                  whiteSpace: "pre-wrap",
                  margin: 0,
                  maxHeight: 300,
                  overflow: "auto",
                }}
              >
                {step.tool_output}
              </pre>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export default function StepTimeline({ steps, isLive }) {
  if (!steps || steps.length === 0) {
    return (
      <div
        style={{
          color: "#71717a",
          fontSize: 14,
          textAlign: "center",
          padding: 40,
        }}
      >
        {isLive ? "Waiting for steps..." : "No steps recorded."}
      </div>
    );
  }

  return (
    <div style={{ padding: "8px 0" }}>
      {steps.map((step, idx) => (
        <StepCard
          key={step.id || idx}
          step={step}
          isLast={idx === steps.length - 1}
        />
      ))}
      {isLive && (
        <div
          style={{
            display: "flex",
            gap: 16,
            alignItems: "center",
            paddingTop: 8,
          }}
        >
          <div
            style={{
              width: 40,
              display: "flex",
              justifyContent: "center",
            }}
          >
            <div
              style={{
                width: 12,
                height: 12,
                borderRadius: "50%",
                background: "#3b82f6",
                animation: "pulse 1.5s infinite",
              }}
            />
          </div>
          <span style={{ color: "#3b82f6", fontSize: 13 }}>
            Agent is thinking...
          </span>
        </div>
      )}
    </div>
  );
}
