# Model Features Configuration Module
"""
模型功能配置模块 - 使用策略模式管理不同模型的可配置功能

设计模式：
- Strategy Pattern: 不同模型族有不同的功能策略
- Registry Pattern: 注册和管理各模型的配置策略
"""

from app.services.model_features.config import ModelFeatureConfig
from app.services.model_features.strategy import (
    BaseFeatureStrategy,
    Gemini3FeatureStrategy,
    DefaultFeatureStrategy,
)
from app.services.model_features.registry import feature_registry

__all__ = [
    "ModelFeatureConfig",
    "BaseFeatureStrategy",
    "Gemini3FeatureStrategy",
    "DefaultFeatureStrategy",
    "feature_registry",
]
