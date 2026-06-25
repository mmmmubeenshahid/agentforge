/**
 * ToolConfigurator — browse available tools and test them interactively.
 */

import React, { useState, useEffect } from "react";
import { useTools } from "../hooks/useApi";

export default function ToolConfigurator({ onNavigate }) {
  const { tools, fetchTools, testTool, loading } = useTools();
  const [selectedTool, setSelectedTool] = useState(null);
  const [inputs, setInputs] = useState({});
  const [testResult, setTestResult] = useState(null);
  const [testing, setTesting] = useState(false);

  useEffect(() => {
    fetchTools();
  }, []);

  const handleSelectTool = (tool) => {
    setSelectedTool(tool);
    setInputs({});
    setTestResult(null);
  };

  const handleInputChange = (key, value) => {
    setInputs((prev) => ({ ...prev, [key]: value }));
  };

  const handleTest = async () => {
    if (!selectedTool) return;
    setTesting(true);
    setTestResult(null);

    try {
      const parsed = {};
      for (const [key, val] of Object.entries(inputs)) {
        try {
          parsed[key] = JSON.parse(val);
        } catch {
          parsed[key] = val;
        }
      }

      const result = await testTool(selectedTool.name, parsed);
      setTestResult(result);
    } catch (err) {
      setTestResult({ success: false, error: err.message, duration_ms: 0 });
    } finally {
      setTesting(false);
    }
  };

  return (
    <div style={{ padding: "32px 40px", maxWidth: 1000, margin: "0 auto" }}>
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
          Tool Explorer
        </h1>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "300px 1fr", gap: 24 }}>
        {/* Tool list */}
        <div
          style={{
            background: "#1e1e2e",
            borderRadius: 12,
            padding: 16,
            height: "fit-content",
          }}
        >
          <h3
            style={{
              color: "#a1a1aa",
              fontSize: 12,
              fontWeight: 600,
              textTransform: "uppercase",
              margin: "0 0 12px 0",
            }}
          >
            Available Tools ({tools.length})
          </h3>
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            {tools.map((tool) => (
              <div
                key={tool.name}
                onClick={() => handleSelectTool(tool)}
                style={{
                  padding: "10px 14px",
                  borderRadius: 8,
                  cursor: "pointer",
                  background:
                    selectedTool?.name === tool.name ? "#2e1065" : "#27273a",
                  border: `1px solid ${
                    selectedTool?.name === tool.name ? "#7c3aed" : "transparent"
                  }`,
                  transition: "all 0.15s",
                }}
              >
                <div
                  style={{
                    color:
                      selectedTool?.name === tool.name
                        ? "#c4b5fd"
                        : "#e4e4e7",
                    fontSize: 14,
                    fontWeight: 600,
                  }}
                >
                  {tool.name}
                </div>
                <div style={{ color: "#71717a", fontSize: 11, marginTop: 2 }}>
                  {tool.category}
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Tool detail & test */}
        <div>
          {selectedTool ? (
            <div
              style={{
                background: "#1e1e2e",
                borderRadius: 12,
                padding: 24,
              }}
            >
              <h2
                style={{
                  color: "#06b6d4",
                  fontSize: 20,
                  fontWeight: 700,
                  margin: "0 0 8px 0",
                }}
              >
                {selectedTool.name}
              </h2>
              <p
                style={{
                  color: "#a1a1aa",
                  fontSize: 14,
                  lineHeight: 1.5,
                  marginBottom: 24,
                }}
              >
                {selectedTool.description}
              </p>

              {/* Parameters */}
              <h3
                style={{
                  color: "#a1a1aa",
                  fontSize: 12,
                  fontWeight: 600,
                  textTransform: "uppercase",
                  margin: "0 0 12px 0",
                }}
              >
                Parameters
              </h3>
              <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                {Object.entries(selectedTool.parameters).map(
                  ([key, schema]) => (
                    <div key={key}>
                      <label
                        style={{
                          display: "flex",
                          alignItems: "center",
                          gap: 8,
                          marginBottom: 4,
                        }}
                      >
                        <span
                          style={{
                            color: "#e4e4e7",
                            fontSize: 13,
                            fontWeight: 600,
                          }}
                        >
                          {key}
                        </span>
                        <span
                          style={{
                            color: "#52525b",
                            fontSize: 11,
                            fontFamily: "monospace",
                          }}
                        >
                          {schema.type}
                        </span>
                      </label>
                      {schema.description && (
                        <div
                          style={{
                            color: "#71717a",
                            fontSize: 12,
                            marginBottom: 4,
                          }}
                        >
                          {schema.description}
                        </div>
                      )}
                      {schema.enum ? (
                        <select
                          value={inputs[key] || ""}
                          onChange={(e) =>
                            handleInputChange(key, e.target.value)
                          }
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
                          <option value="">Select...</option>
                          {schema.enum.map((v) => (
                            <option key={v} value={v}>
                              {v}
                            </option>
                          ))}
                        </select>
                      ) : (
                        <input
                          type="text"
                          value={inputs[key] || ""}
                          onChange={(e) =>
                            handleInputChange(key, e.target.value)
                          }
                          placeholder={`Enter ${key}...`}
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
                      )}
                    </div>
                  )
                )}
              </div>

              <button
                onClick={handleTest}
                disabled={testing}
                style={{
                  marginTop: 20,
                  padding: "10px 24px",
                  background: testing ? "#164e63" : "#06b6d4",
                  color: "#fff",
                  border: "none",
                  borderRadius: 8,
                  fontSize: 14,
                  fontWeight: 600,
                  cursor: testing ? "not-allowed" : "pointer",
                }}
              >
                {testing ? "Testing..." : "▶ Test Tool"}
              </button>

              {/* Result */}
              {testResult && (
                <div
                  style={{
                    marginTop: 20,
                    background: testResult.success ? "#052e16" : "#3b1118",
                    border: `1px solid ${
                      testResult.success ? "#14532d" : "#7f1d1d"
                    }`,
                    borderRadius: 8,
                    padding: 16,
                  }}
                >
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      marginBottom: 8,
                    }}
                  >
                    <span
                      style={{
                        color: testResult.success ? "#4ade80" : "#f87171",
                        fontWeight: 600,
                        fontSize: 13,
                      }}
                    >
                      {testResult.success ? "✅ Success" : "❌ Failed"}
                    </span>
                    <span style={{ color: "#71717a", fontSize: 12 }}>
                      {testResult.duration_ms}ms
                    </span>
                  </div>
                  <pre
                    style={{
                      color: "#d4d4d8",
                      fontSize: 12,
                      fontFamily: "monospace",
                      whiteSpace: "pre-wrap",
                      margin: 0,
                      maxHeight: 300,
                      overflow: "auto",
                    }}
                  >
                    {testResult.output || testResult.error || "No output"}
                  </pre>
                </div>
              )}
            </div>
          ) : (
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
              Select a tool from the list to view details and test it.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
