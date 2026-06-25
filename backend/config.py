"""
AgentForge configuration management.

Loads settings from config.toml with environment variable overrides.
Provides typed access to all configuration sections.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import toml


CONFIG_PATH = Path(os.getenv("AGENTFORGE_CONFIG", "config.toml"))
_UNSET = object()


@dataclass
class ServerConfig:
    host: str = "0.0.0.0"
    port: int = 8000
    debug: bool = False
    cors_origins: list[str] = field(default_factory=lambda: ["http://localhost:5173"])


@dataclass
class DatabaseConfig:
    url: str = "sqlite+aiosqlite:///./agentforge.db"
    echo: bool = False


@dataclass
class ProviderConfig:
    api_key: str = ""
    default_model: str = ""
    max_tokens: int = 4096
    temperature: float = 0.7
    timeout: int = 60

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key) and self.api_key != f"sk-your-{self.name}-key"

    def __post_init__(self):
        self.name = ""


@dataclass
class EngineConfig:
    max_steps: int = 25
    retry_attempts: int = 3
    retry_backoff_base: float = 2.0
    retry_max_delay: float = 30.0
    default_temperature: float = 0.7
    step_timeout: int = 120
    enable_streaming: bool = True


@dataclass
class MemoryConfig:
    backend: str = "sqlite"
    embedding_provider: str = "openai"
    embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = 1536
    max_short_term: int = 50
    max_long_term_results: int = 10
    similarity_threshold: float = 0.7


@dataclass
class ToolCodeExecutorConfig:
    timeout: int = 30
    max_output_length: int = 5000
    allowed_languages: list[str] = field(
        default_factory=lambda: ["python", "javascript", "bash"]
    )


@dataclass
class ToolWebSearchConfig:
    provider: str = "mock"
    max_results: int = 5


@dataclass
class ToolFileOpsConfig:
    sandbox_dir: str = "./workspace"
    max_file_size_mb: int = 10


@dataclass
class ToolsConfig:
    code_executor: ToolCodeExecutorConfig = field(default_factory=ToolCodeExecutorConfig)
    web_search: ToolWebSearchConfig = field(default_factory=ToolWebSearchConfig)
    file_ops: ToolFileOpsConfig = field(default_factory=ToolFileOpsConfig)


@dataclass
class LoggingConfig:
    level: str = "INFO"
    format: str = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    file: str = "agentforge.log"


@dataclass
class AgentDefinition:
    """A pre-configured agent loaded from config."""
    name: str = ""
    system_prompt: str = ""
    provider: str = "mock"
    model: str = ""
    tools: list[str] = field(default_factory=list)
    max_steps: int = 25
    temperature: float = 0.7


def _populate_dataclass(cls, data: dict[str, Any]):
    """Create a dataclass instance from a dict, ignoring unknown keys."""
    import dataclasses
    valid_fields = {f.name for f in dataclasses.fields(cls)}
    filtered = {k: v for k, v in data.items() if k in valid_fields}
    return cls(**filtered)


class Settings:
    """Central settings object. Loaded once at startup."""

    def __init__(self, config_path: Path | None = None):
        self._raw: dict[str, Any] = {}
        self._path = config_path or CONFIG_PATH
        self._load()

    def _load(self):
        if self._path.exists():
            self._raw = toml.load(self._path)
        else:
            self._raw = {}

        self.server = _populate_dataclass(
            ServerConfig, self._raw.get("server", {})
        )
        self.database = _populate_dataclass(
            DatabaseConfig, self._raw.get("database", {})
        )
        self.engine = _populate_dataclass(
            EngineConfig, self._raw.get("engine", {})
        )
        self.memory = _populate_dataclass(
            MemoryConfig, self._raw.get("memory", {})
        )
        self.logging = _populate_dataclass(
            LoggingConfig, self._raw.get("logging", {})
        )

        # Providers
        self.providers: dict[str, ProviderConfig] = {}
        for name, pdata in self._raw.get("providers", {}).items():
            provider = _populate_dataclass(ProviderConfig, pdata)
            provider.name = name
            env_key = os.getenv(f"AGENTFORGE_{name.upper()}_API_KEY")
            if env_key:
                provider.api_key = env_key
            self.providers[name] = provider

        # Ensure mock provider always exists
        if "mock" not in self.providers:
            mock = ProviderConfig()
            mock.name = "mock"
            self.providers["mock"] = mock

        # Tools
        tools_raw = self._raw.get("tools", {})
        self.tools = ToolsConfig(
            code_executor=_populate_dataclass(
                ToolCodeExecutorConfig, tools_raw.get("code_executor", {})
            ),
            web_search=_populate_dataclass(
                ToolWebSearchConfig, tools_raw.get("web_search", {})
            ),
            file_ops=_populate_dataclass(
                ToolFileOpsConfig, tools_raw.get("file_ops", {})
            ),
        )

        # Agent definitions from config
        self.agent_definitions: dict[str, AgentDefinition] = {}
        for agent_id, adata in self._raw.get("agents", {}).items():
            agent_def = _populate_dataclass(AgentDefinition, adata)
            self.agent_definitions[agent_id] = agent_def

    def get_provider(self, name: str) -> ProviderConfig:
        if name not in self.providers:
            raise ValueError(
                f"Provider '{name}' not configured. "
                f"Available: {list(self.providers.keys())}"
            )
        return self.providers[name]

    def reload(self):
        self._load()


# Global singleton
_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def reset_settings():
    global _settings
    _settings = None
