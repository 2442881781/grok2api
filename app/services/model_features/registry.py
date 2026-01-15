"""
功能策略注册表

使用 Registry Pattern 管理不同模型的功能策略
"""

import re
from typing import Dict, Optional, Type, Tuple

from app.services.model_features.strategy import (
    BaseFeatureStrategy,
    DefaultFeatureStrategy,
    Gemini3FeatureStrategy,
    Gemini25FeatureStrategy,
)
from app.core.logger import logger


class FeatureRegistry:
    """
    功能策略注册表

    负责管理和匹配模型与其对应的功能策略
    """

    def __init__(self):
        # 模型匹配规则 -> 策略类
        # 规则格式: (provider_pattern, model_pattern) -> StrategyClass
        self._strategies: Dict[Tuple[str, str], Type[BaseFeatureStrategy]] = {}
        self._default_strategy = DefaultFeatureStrategy()
        
        # 注册默认策略
        self._register_default_strategies()

    def _register_default_strategies(self):
        """注册默认的模型功能策略"""
        
        # Gemini 3 系列 (Vertex AI)
        self.register(
            provider_pattern=r"vertex-gemini",
            model_pattern=r"gemini-3.*",
            strategy_class=Gemini3FeatureStrategy,
        )
        
        # Gemini 2.5 系列 (Vertex AI)
        self.register(
            provider_pattern=r"vertex-gemini",
            model_pattern=r"gemini-2\.5.*",
            strategy_class=Gemini25FeatureStrategy,
        )
        
        logger.info("[FeatureRegistry] 默认功能策略已注册")

    def register(
        self,
        provider_pattern: str,
        model_pattern: str,
        strategy_class: Type[BaseFeatureStrategy],
    ) -> None:
        """
        注册功能策略

        Args:
            provider_pattern: Provider 名称的正则匹配模式
            model_pattern: 模型名称的正则匹配模式
            strategy_class: 策略类
        """
        key = (provider_pattern, model_pattern)
        self._strategies[key] = strategy_class
        logger.debug(f"[FeatureRegistry] 注册策略: {provider_pattern}/{model_pattern} -> {strategy_class.__name__}")

    def get_strategy(self, provider: str, model: str) -> BaseFeatureStrategy:
        """
        根据 Provider 和模型名称获取功能策略

        Args:
            provider: Provider 名称 (如 "vertex-gemini")
            model: 模型名称 (如 "gemini-3-pro-preview")

        Returns:
            匹配的功能策略实例
        """
        # 遍历所有注册的策略，找到匹配的
        for (provider_pattern, model_pattern), strategy_class in self._strategies.items():
            if re.match(provider_pattern, provider) and re.match(model_pattern, model):
                logger.debug(f"[FeatureRegistry] 匹配策略: {provider}/{model} -> {strategy_class.__name__}")
                return strategy_class()
        
        # 没有匹配，返回默认策略
        logger.debug(f"[FeatureRegistry] 使用默认策略: {provider}/{model}")
        return self._default_strategy

    def get_supported_features(self, provider: str, model: str) -> list:
        """
        获取模型支持的功能列表

        Args:
            provider: Provider 名称
            model: 模型名称

        Returns:
            支持的功能 key 列表
        """
        strategy = self.get_strategy(provider, model)
        return strategy.get_supported_features()

    def get_feature_schema(self, provider: str, model: str) -> dict:
        """
        获取模型支持的功能的 Schema

        Args:
            provider: Provider 名称
            model: 模型名称

        Returns:
            功能 Schema 字典（用于前端表单渲染）
        """
        strategy = self.get_strategy(provider, model)
        return strategy.get_feature_schema()

    def has_configurable_features(self, provider: str, model: str) -> bool:
        """
        检查模型是否有可配置的功能

        Args:
            provider: Provider 名称
            model: 模型名称

        Returns:
            是否有可配置功能
        """
        return len(self.get_supported_features(provider, model)) > 0


# 全局单例
feature_registry = FeatureRegistry()
