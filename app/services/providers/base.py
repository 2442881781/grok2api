# app/services/providers/base.py
"""Provider 抽象基类 - 定义所有 AI Provider 的统一接口"""

from abc import ABC, abstractmethod
from typing import Dict, List, Any, Optional, AsyncGenerator, Union
from dataclasses import dataclass, field
from enum import Enum


class ProviderCapability(Enum):
    """Provider 能力枚举"""
    CHAT = "chat"
    VISION = "vision"
    IMAGE_GEN = "image_generation"
    VIDEO_GEN = "video_generation"
    REASONING = "reasoning"
    STREAMING = "streaming"


@dataclass
class ModelInfo:
    """模型信息"""
    id: str                          # 模型ID (不含provider前缀)
    name: str                        # 显示名称
    capabilities: List[ProviderCapability]
    max_tokens: int
    context_window: int
    is_default: bool = False
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            "id": self.id,
            "name": self.name,
            "capabilities": [c.value for c in self.capabilities],
            "max_tokens": self.max_tokens,
            "context_window": self.context_window,
            "is_default": self.is_default,
        }


@dataclass
class ProviderConfig:
    """Provider 配置基类"""
    enabled: bool = True
    api_key: str = ""
    base_url: str = ""
    proxy_url: str = ""
    timeout: int = 120
    max_retries: int = 3
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式（隐藏敏感信息）"""
        return {
            "enabled": self.enabled,
            "api_key": "***" if self.api_key else "",
            "base_url": self.base_url,
            "proxy_url": self.proxy_url,
            "timeout": self.timeout,
            "max_retries": self.max_retries,
        }


class BaseProvider(ABC):
    """
    Provider 抽象基类 - 所有 Provider 必须实现此接口
    
    Requirements:
    - 1.1: 定义 chat_completion, list_models, validate_token 抽象方法
    - 1.2: 定义 name, display_name, supported_models, config_schema 属性
    - 1.3: 新 Provider 必须继承并实现所有抽象方法
    - 1.6: 支持流式和非流式响应
    """
    
    # 类属性 - 子类必须定义
    name: str = ""                   # 唯一标识符 (如 "grok", "openai")
    display_name: str = ""           # 显示名称 (如 "Grok", "OpenAI")
    
    def __init__(self, config: ProviderConfig):
        """
        初始化 Provider
        
        Args:
            config: Provider 配置对象
        """
        if not self.name:
            raise ValueError("Provider must define 'name' class attribute")
        if not self.display_name:
            raise ValueError("Provider must define 'display_name' class attribute")
        
        self.config = config
        self._enabled = config.enabled
    
    @property
    @abstractmethod
    def supported_models(self) -> List[ModelInfo]:
        """
        返回支持的模型列表
        
        Returns:
            List[ModelInfo]: 该 Provider 支持的所有模型
        """
        pass
    
    @property
    @abstractmethod
    def config_schema(self) -> Dict[str, Any]:
        """
        返回配置 JSON Schema，用于前端动态渲染表单
        
        Returns:
            Dict[str, Any]: JSON Schema 格式的配置定义
        """
        pass
    
    @abstractmethod
    async def chat_completion(
        self, 
        request: Dict[str, Any],
        stream: bool = False
    ) -> Union[AsyncGenerator[Dict, None], Dict]:
        """
        执行聊天补全请求
        
        Args:
            request: OpenAI 格式的请求体
            stream: 是否使用流式响应
            
        Returns:
            流式: AsyncGenerator 产生 SSE 格式的响应块
            非流式: Dict 格式的完整响应
        """
        pass
    
    @abstractmethod
    async def validate_token(self, token: str) -> bool:
        """
        验证 Token 有效性
        
        Args:
            token: 要验证的 token 字符串
            
        Returns:
            bool: Token 是否有效
        """
        pass
    
    async def test_credential(self, credential: str, credential_type: str) -> Dict[str, Any]:
        """
        测试凭证可用性（详细测试）
        
        与 validate_token 不同，此方法返回详细的测试结果，
        包括成功/失败状态、错误类型、剩余配额等信息。
        
        Args:
            credential: 凭证值（API Key、refresh_token、SSO cookie 等）
            credential_type: 凭证类型（keys、oauth、sso、ssoSuper 等）
            
        Returns:
            Dict 包含:
            - success: bool - 测试是否成功
            - message: str - 结果消息
            - data: Dict - 详细数据
                - valid: bool - 凭证是否有效
                - error_type: str - 错误类型（expired、limited、blocked、unknown）
                - error_code: Any - 错误代码
                - 其他 Provider 特定字段
        """
        # 默认实现：使用 validate_token 进行简单验证
        try:
            is_valid = await self.validate_token(credential)
            if is_valid:
                return {
                    "success": True,
                    "message": "凭证有效",
                    "data": {"valid": True}
                }
            else:
                return {
                    "success": False,
                    "message": "凭证无效",
                    "data": {"valid": False, "error_type": "invalid", "error_code": "VALIDATION_FAILED"}
                }
        except Exception as e:
            return {
                "success": False,
                "message": f"测试失败: {str(e)}",
                "data": {"valid": False, "error_type": "unknown", "error_code": "TEST_ERROR"}
            }
    
    def list_models(self) -> List[Dict[str, Any]]:
        """
        列出所有支持的模型（带 provider 前缀）
        
        Returns:
            List[Dict]: 模型信息列表，包含完整的 provider/model ID
        """
        models = []
        for model in self.supported_models:
            model_dict = model.to_dict()
            model_dict["id"] = self.get_full_model_id(model.id)
            model_dict["provider"] = self.name
            model_dict["provider_display"] = self.display_name
            models.append(model_dict)
        return models
    
    def get_full_model_id(self, model: str) -> str:
        """
        获取完整模型ID (provider/model)
        
        Args:
            model: 模型名称（不含 provider 前缀）
            
        Returns:
            str: 完整的 provider/model 格式 ID
        """
        return f"{self.name}/{model}"
    
    def get_model_info(self, model_id: str) -> Optional[ModelInfo]:
        """
        根据模型ID获取模型信息
        
        Args:
            model_id: 模型ID（可以带或不带 provider 前缀）
            
        Returns:
            ModelInfo 或 None
        """
        # 去掉 provider 前缀（如果有）
        if "/" in model_id:
            _, model_id = model_id.split("/", 1)
        
        for model in self.supported_models:
            if model.id == model_id:
                return model
        return None
    
    def is_enabled(self) -> bool:
        """
        检查 Provider 是否启用
        
        Returns:
            bool: Provider 是否可用
        """
        return self._enabled
    
    def enable(self) -> None:
        """启用 Provider"""
        self._enabled = True
    
    def disable(self) -> None:
        """禁用 Provider"""
        self._enabled = False
    
    def supports_model(self, model_id: str) -> bool:
        """
        检查是否支持指定模型
        
        Args:
            model_id: 模型ID（可以带或不带 provider 前缀）
            
        Returns:
            bool: 是否支持该模型
        """
        return self.get_model_info(model_id) is not None
    
    def get_default_model(self) -> Optional[ModelInfo]:
        """
        获取默认模型
        
        Returns:
            ModelInfo 或 None
        """
        for model in self.supported_models:
            if model.is_default:
                return model
        # 如果没有标记默认，返回第一个
        return self.supported_models[0] if self.supported_models else None
