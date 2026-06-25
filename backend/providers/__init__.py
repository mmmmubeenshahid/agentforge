"""
Provider registry — maps provider names to implementations.
"""

from __future__ import annotations

from typing import Any

from backend.config import ProviderConfig, get_settings
from backend.providers.base import BaseProvider, ProviderError
from backend.providers.anthropic_provider import AnthropicProvider
from backend.providers.mock_provider import MockProvider
from backend.providers.openai_provider import OpenAIProvider


PROVIDER_CLASSES: dict[str, type[BaseProvider]] = {
    "openai": OpenAIProvider,
    "anthropic": AnthropicProvider,
    "mock": MockProvider,
}


def create_provider(name: str, config: ProviderConfig | None = None) -> BaseProvider:
    """Create a provider instance by name."""
    if config is None:
        config = get_settings().get_provider(name)

    cls = PROVIDER_CLASSES.get(name)
    if cls is None:
        raise ProviderError(
            f"Unknown provider '{name}'. Available: {list(PROVIDER_CLASSES.keys())}",
            provider=name,
        )

    return cls(
        api_key=config.api_key,
        default_model=config.default_model,
        max_tokens=config.max_tokens,
        temperature=config.temperature,
        timeout=config.timeout,
    )


def list_providers() -> list[str]:
    """Return names of all registered providers."""
    return list(PROVIDER_CLASSES.keys())


__all__ = [
    "BaseProvider",
    "ProviderError",
    "OpenAIProvider",
    "AnthropicProvider",
    "MockProvider",
    "create_provider",
    "list_providers",
]
