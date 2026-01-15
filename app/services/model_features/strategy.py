"""
模型功能策略模式实现

不同模型族（如 Gemini 3, Claude 4 等）有不同的功能支持策略
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional

from app.services.model_features.config import (
    ModelFeatureConfig,
    ThinkingLevel,
    MediaResolution,
    FEATURE_SCHEMA,
)
from app.core.logger import logger


class BaseFeatureStrategy(ABC):
    """
    功能策略基类

    定义了应用功能配置到请求的接口
    """

    # 该策略支持的功能列表
    SUPPORTED_FEATURES: List[str] = []

    @abstractmethod
    def apply_to_request(
        self,
        config: ModelFeatureConfig,
        generation_config: Any,
        tools: List[Any],
    ) -> None:
        """
        将功能配置应用到生成请求中

        Args:
            config: 功能配置
            generation_config: SDK 的生成配置对象（会被修改）
            tools: 工具列表（会被修改）
        """
        pass

    def get_supported_features(self) -> List[str]:
        """获取支持的功能列表"""
        return self.SUPPORTED_FEATURES

    def get_feature_schema(self) -> Dict[str, Any]:
        """获取该策略支持的功能的 Schema（用于前端渲染）"""
        return {
            key: value
            for key, value in FEATURE_SCHEMA.items()
            if key in self.SUPPORTED_FEATURES
        }


class DefaultFeatureStrategy(BaseFeatureStrategy):
    """
    默认功能策略

    不支持任何高级功能，直接透传请求
    """

    SUPPORTED_FEATURES = []

    def apply_to_request(
        self,
        config: ModelFeatureConfig,
        generation_config: Any,
        tools: List[Any],
    ) -> None:
        # 默认策略不做任何修改
        pass


class Gemini3FeatureStrategy(BaseFeatureStrategy):
    """
    Gemini 3 系列模型的功能策略

    支持:
    - 联网搜索 (Google Search)
    - 代码执行 (Code Execution)
    - 思维深度 (Thinking Level)
    - 媒体分辨率 (Media Resolution)
    - 安全过滤 (Safety Filter) - 分类别设置
    """

    SUPPORTED_FEATURES = [
        "tool_mode",
        "thinking_level",
        "media_resolution",
        "safety_hate_speech",
        "safety_dangerous_content",
        "safety_harassment",
        "safety_sexually_explicit",
        "safety_block_method",
        "context_caching_enabled",
    ]

    def apply_to_request(
        self,
        config: ModelFeatureConfig,
        generation_config: Any,
        tools: List[Any],
    ) -> None:
        """应用 Gemini 3 的功能配置"""
        from google.genai import types

        # 工具模式（互斥选择）
        if config.tool_mode == "google_search":
            tools.append(types.Tool(google_search=types.GoogleSearch()))
            logger.debug("[Gemini3Strategy] 启用 Google Search")
        elif config.tool_mode == "code_execution":
            tools.append(types.Tool(code_execution=types.ToolCodeExecution()))
            logger.debug("[Gemini3Strategy] 启用 Code Execution")
        else:
            logger.debug("[Gemini3Strategy] 无工具模式")

        # 3. 思维深度 (需要检查 SDK 是否支持)
        if config.thinking_level != ThinkingLevel.OFF:
            # Gemini 3 支持 thinking_config 参数
            thinking_level_str = config.thinking_level.value
            if hasattr(generation_config, 'thinking_config'):
                # 如果 SDK 支持 thinking_config
                generation_config.thinking_config = types.ThinkingConfig(
                    thinking_budget=self._get_thinking_budget(config.thinking_level)
                )
            logger.debug(f"[Gemini3Strategy] 设置思维深度: {thinking_level_str}")

        # 4. 媒体分辨率
        if config.media_resolution != MediaResolution.AUTO:
            # 媒体分辨率通常在 Part 级别设置，这里记录日志
            logger.debug(f"[Gemini3Strategy] 媒体分辨率: {config.media_resolution.value}")

        # 5. 安全过滤（已在 Provider 中处理，这里仅记录日志）
        logger.debug(f"[Gemini3Strategy] 安全设置 - 仇恨言论: {config.safety_hate_speech}, 危险内容: {config.safety_dangerous_content}")

    def _get_thinking_budget(self, level: ThinkingLevel) -> int:
        """
        根据思维等级返回 thinking budget token 数
        
        注意：Gemini 3 使用 thinking_level 参数而不是 thinking_budget，
        这里的 token 数是备用方案。
        """
        budgets = {
            ThinkingLevel.MINIMAL: 512,
            ThinkingLevel.LOW: 1024,
            ThinkingLevel.MEDIUM: 4096,
            ThinkingLevel.HIGH: 16384,
        }
        return budgets.get(level, 0)


class Gemini25FeatureStrategy(BaseFeatureStrategy):
    """
    Gemini 2.5 系列模型的功能策略

    支持较少的高级功能（不支持代码执行）
    """

    SUPPORTED_FEATURES = [
        "tool_mode",  # 只支持 none 和 google_search
        "safety_hate_speech",
        "safety_dangerous_content",
        "safety_harassment",
        "safety_sexually_explicit",
        "safety_block_method",
    ]

    def apply_to_request(
        self,
        config: ModelFeatureConfig,
        generation_config: Any,
        tools: List[Any],
    ) -> None:
        """应用 Gemini 2.5 的功能配置"""
        from google.genai import types

        # Gemini 2.5 只支持 Google Search，不支持 Code Execution
        if config.tool_mode == "google_search":
            tools.append(types.Tool(google_search=types.GoogleSearch()))
            logger.debug("[Gemini25Strategy] 启用 Google Search")
        elif config.tool_mode == "code_execution":
            logger.warning("[Gemini25Strategy] Gemini 2.5 不支持代码执行，已忽略")
