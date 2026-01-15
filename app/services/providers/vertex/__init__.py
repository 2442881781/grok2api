# Vertex AI Provider
"""
Vertex AI Provider for Gemini models.
Uses Google Gen AI SDK with Vertex AI backend.
"""

from app.services.providers.vertex.provider import (
    VertexGeminiProvider,
    VertexGeminiConfig,
)

__all__ = [
    "VertexGeminiProvider",
    "VertexGeminiConfig",
]
