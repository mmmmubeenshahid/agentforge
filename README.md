# 🔧 AgentForge

**A full-stack multi-agent orchestration framework for building, running, and monitoring LLM-powered autonomous agents.**

AgentForge lets you define agents with tools, memory, and retry policies — then orchestrate them through multi-step workflows with real-time visibility into every decision.

![Python](https://img.shields.io/badge/python-3.11+-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-0.100+-green)
![React](https://img.shields.io/badge/React-18+-61DAFB)
![License](https://img.shields.io/badge/license-MIT-yellow)

---

## Features

- **Agent Engine** — Step-by-step LLM orchestration with tool calling, observation loops, and configurable stop conditions
- **Tool System** — Pluggable tool registry with built-in tools (calculator, web search, code executor, file ops, JSON query) and custom tool support
- **Memory** — Short-term conversation buffer + long-term semantic memory with embedding-based retrieval
- **Multi-Agent** — Delegate subtasks between agents with a supervisor pattern and shared context
- **Retry & Recovery** — Exponential backoff, fallback providers, graceful degradation on tool failures
- **Provider Abstraction** — Swap between OpenAI, Anthropic, and local models with a unified interface
- **Live Execution Viewer** — Watch agent reasoning, tool calls, and observations in real time via SSE
- **CLI** — Run agents from the terminal with TOML config, interactive REPL, or one-shot mode
- **Dashboard** — React frontend for building agents, configuring tools, inspecting memory, and reviewing run history

## Architecture

```
agentforge/
├── backend/
│   ├── agents/          # Core engine, planner, memory manager
│   ├── tools/           # Tool base class, built-ins, registry
│   ├── providers/       # LLM provider abstraction layer
│   ├── routes/          # FastAPI route handlers
│   ├── middleware/       # Logging, rate limiting
│   ├── main.py          # App entrypoint
│   ├── config.py        # Settings & environment
│   ├── database.py      # Async SQLite persistence
│   └── schemas.py       # Pydantic request/response models
├── frontend/
│   └── src/
│       ├── components/  # React UI components
│       ├── hooks/       # Custom hooks (API, WebSocket)
│       └── App.jsx      # Root component
├── cli/
│   └── main.py          # CLI entrypoint (Typer)
├── tests/               # Pytest suite
├── config.example.toml  # Example configuration
├── pyproject.toml        # Python packaging
└── README.md
```

## Quick Start

### Backend

```bash
pip install -e ".[dev]"
cp config.example.toml config.toml  # edit with your API keys
uvicorn backend.main:app --reload
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

### CLI

```bash
# One-shot mode
agentforge run --agent researcher --task "Summarize recent advances in RLHF"

# Interactive REPL
agentforge repl --agent coder

# List available agents and tools
agentforge agents list
agentforge tools list
```

## Configuration

```toml
[server]
host = "0.0.0.0"
port = 8000

[providers.openai]
api_key = "sk-..."
default_model = "gpt-4o"

[providers.anthropic]
api_key = "sk-ant-..."
default_model = "claude-sonnet-4-6"

[memory]
backend = "sqlite"
embedding_model = "text-embedding-3-small"
max_short_term = 50
similarity_threshold = 0.7

[engine]
max_steps = 25
retry_attempts = 3
retry_backoff = 2.0
default_temperature = 0.7
```

## Defining Agents

```toml
[agent.researcher]
name = "Research Assistant"
system_prompt = "You are a thorough research assistant..."
provider = "anthropic"
model = "claude-sonnet-4-6"
tools = ["web_search", "calculator", "json_query"]
max_steps = 15

[agent.coder]
name = "Code Assistant"
system_prompt = "You are an expert programmer..."
provider = "openai"
model = "gpt-4o"
tools = ["code_executor", "file_ops"]
max_steps = 20
```

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/agents` | Create a new agent |
| GET | `/api/agents` | List all agents |
| GET | `/api/agents/{id}` | Get agent details |
| PUT | `/api/agents/{id}` | Update agent config |
| DELETE | `/api/agents/{id}` | Delete an agent |
| POST | `/api/runs` | Start a new agent run |
| GET | `/api/runs` | List runs with filters |
| GET | `/api/runs/{id}` | Get run details + steps |
| GET | `/api/runs/{id}/stream` | SSE stream of live execution |
| POST | `/api/runs/{id}/cancel` | Cancel a running execution |
| GET | `/api/tools` | List available tools |
| POST | `/api/tools/test` | Test a tool invocation |
| GET | `/api/memory/{agent_id}` | Inspect agent memory |
| DELETE | `/api/memory/{agent_id}` | Clear agent memory |

## Testing

```bash
pytest tests/ -v --cov=backend --cov-report=term-missing
```

## License

MIT
