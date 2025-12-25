# Provider abstraction layer
"""
Multi-provider architecture for AI services.
Supports Grok, OpenAI, Claude, Gemini and other providers.
"""

from app.services.providers.base import (
    BaseProvider,
    ProviderCapability,
    ModelInfo,
    ProviderConfig,
)
from app.services.providers.registry import (
    ProviderRegistry,
    provider_registry,
)
from app.services.providers.router import (
    ModelRouter,
    model_router,
)
from app.services.providers.grok import (
    GrokProvider,
    GrokConfig,
)
from app.services.providers.claude import (
    ClaudeProvider,
    ClaudeConfig,
)

__all__ = [
    "BaseProvider",
    "ProviderCapability",
    "ModelInfo",
    "ProviderConfig",
    "ProviderRegistry",
    "provider_registry",
    "ModelRouter",
    "model_router",
    "GrokProvider",
    "GrokConfig",
    "ClaudeProvider",
    "ClaudeConfig",
]
