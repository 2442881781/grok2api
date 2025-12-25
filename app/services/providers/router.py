# app/services/providers/router.py
"""
Model Router - 根据模型名称路由请求到对应的 Provider

Requirements:
- 3.1: 使用 provider/model 命名规范 (如 grok/grok-3, openai/gpt-4)
- 3.2: 模型名称包含 provider 前缀时路由到指定 Provider
- 3.3: 模型名称无前缀时使用可配置的默认 Provider
- 3.4: 模型不存在时返回 "model not found" 错误和可用模型列表
- 3.5: 支持配置常见模型名称的默认 provider 映射
"""

from typing import Dict, Any, AsyncGenerator, Union, Tuple, List
from app.services.providers.registry import provider_registry
from app.core.exception import ProviderException, ProviderErrorCode


class ModelRouter:
    """
    模型路由器 - 根据模型名称路由请求到对应 Provider
    
    支持两种模型ID格式:
    1. provider/model 格式: 明确指定 provider (如 "openai/gpt-4")
    2. 纯模型名格式: 使用默认映射 (如 "gpt-4" -> "openai")
    
    Attributes:
        DEFAULT_MAPPINGS: 默认 Provider 映射配置
    """
    
    # 默认 Provider 映射 (无前缀时使用)
    # 可通过配置文件覆盖
    DEFAULT_MAPPINGS: Dict[str, str] = {
        # OpenAI models
        "gpt-4": "openai",
        "gpt-4-turbo": "openai",
        "gpt-4o": "openai",
        "gpt-4o-mini": "openai",
        "gpt-3.5-turbo": "openai",
        "o1": "openai",
        "o1-mini": "openai",
        # Claude models
        "claude-3-opus": "claude",
        "claude-3-opus-20240229": "claude",
        "claude-3-sonnet": "claude",
        "claude-3-sonnet-20240229": "claude",
        "claude-3-haiku": "claude",
        "claude-3-haiku-20240307": "claude",
        "claude-3.5-sonnet": "claude",
        "claude-3-5-sonnet-20241022": "claude",
        # Gemini models
        "gemini-pro": "gemini",
        "gemini-pro-vision": "gemini",
        "gemini-1.5-pro": "gemini",
        "gemini-1.5-flash": "gemini",
        # Grok models
        "grok-3": "grok",
        "grok-3-vision": "grok",
        "grok-4.1": "grok",
        "grok-4.1-vision": "grok",
        "grok-3-reasoning": "grok",
        "grok-imagine-0.9": "grok",
    }
    
    def __init__(self, custom_mappings: Dict[str, str] = None):
        """
        初始化 Model Router
        
        Args:
            custom_mappings: 自定义的模型到 Provider 映射，会覆盖默认映射
        """
        self._mappings = self.DEFAULT_MAPPINGS.copy()
        if custom_mappings:
            self._mappings.update(custom_mappings)
    
    @classmethod
    def parse_model_id(cls, model_id: str) -> Tuple[str, str]:
        """
        解析模型ID，返回 (provider_name, model_name)
        
        支持两种格式:
        1. "provider/model" -> ("provider", "model")
        2. "model" -> 从默认映射查找 provider
        
        Args:
            model_id: 模型ID字符串
            
        Returns:
            Tuple[str, str]: (provider_name, model_name)
            
        Raises:
            ProviderException: 如果模型ID无效或找不到对应的 Provider
        """
        if not model_id or not model_id.strip():
            raise ProviderException(
                message="Model ID cannot be empty",
                error_code=ProviderErrorCode.INVALID_REQUEST,
            )
        
        model_id = model_id.strip()
        
        # 解析 provider/model 格式
        if "/" in model_id:
            parts = model_id.split("/", 1)
            provider_name = parts[0].strip()
            model_name = parts[1].strip()
            
            if not provider_name:
                raise ProviderException(
                    message=f"Invalid model ID format: {model_id}. Provider name cannot be empty.",
                    error_code=ProviderErrorCode.INVALID_REQUEST,
                )
            
            if not model_name:
                raise ProviderException(
                    message=f"Invalid model ID format: {model_id}. Model name cannot be empty.",
                    error_code=ProviderErrorCode.INVALID_REQUEST,
                )
            
            return provider_name, model_name
        
        # 无前缀，使用默认映射
        provider_name = cls.DEFAULT_MAPPINGS.get(model_id)
        if provider_name:
            return provider_name, model_id
        
        # 尝试在已注册的 Provider 中查找
        for provider in provider_registry.list_providers():
            if provider.supports_model(model_id):
                return provider.name, model_id
        
        # 找不到对应的 Provider
        available_models = cls._get_available_models_list()
        raise ProviderException(
            message=f"Unknown model: {model_id}. Use provider/model format or configure default mapping.",
            error_code=ProviderErrorCode.MODEL_NOT_FOUND,
            details={
                "model": model_id,
                "available_models": available_models,
            },
        )
    
    @classmethod
    def _get_available_models_list(cls) -> List[str]:
        """
        获取所有可用模型的列表
        
        Returns:
            List[str]: 可用模型ID列表 (provider/model 格式)
        """
        models = []
        for provider in provider_registry.list_enabled_providers():
            for model in provider.supported_models:
                models.append(provider.get_full_model_id(model.id))
        return models
    
    @classmethod
    def get_provider_for_model(cls, model_id: str):
        """
        根据模型ID获取对应的 Provider
        
        Args:
            model_id: 模型ID (可以是 provider/model 格式或纯模型名)
            
        Returns:
            BaseProvider: 对应的 Provider 实例
            
        Raises:
            ProviderException: 如果 Provider 不存在或已禁用
        """
        provider_name, _ = cls.parse_model_id(model_id)
        
        provider = provider_registry.get_provider(provider_name)
        if not provider:
            available_providers = provider_registry.get_provider_names()
            raise ProviderException(
                message=f"Provider not found: {provider_name}",
                error_code=ProviderErrorCode.PROVIDER_NOT_FOUND,
                provider=provider_name,
                details={
                    "available_providers": available_providers,
                },
            )
        
        if not provider.is_enabled():
            raise ProviderException(
                message=f"Provider is disabled: {provider_name}",
                error_code=ProviderErrorCode.PROVIDER_DISABLED,
                provider=provider_name,
            )
        
        return provider
    
    @classmethod
    async def route_chat_completion(
        cls,
        request: Dict[str, Any]
    ) -> Union[AsyncGenerator[Dict, None], Dict]:
        """
        路由聊天补全请求到对应的 Provider
        
        Args:
            request: OpenAI 格式的请求体，必须包含 "model" 字段
            
        Returns:
            流式: AsyncGenerator 产生 SSE 格式的响应块
            非流式: Dict 格式的完整响应
            
        Raises:
            ProviderException: 如果模型不存在、Provider 不存在或已禁用
        """
        model_id = request.get("model", "")
        
        # 解析模型ID并获取 Provider
        provider_name, model_name = cls.parse_model_id(model_id)
        provider = cls.get_provider_for_model(model_id)
        
        # 验证 Provider 支持该模型
        if not provider.supports_model(model_name):
            available_models = [m.id for m in provider.supported_models]
            raise ProviderException(
                message=f"Model '{model_name}' is not supported by provider '{provider_name}'",
                error_code=ProviderErrorCode.MODEL_NOT_FOUND,
                provider=provider_name,
                details={
                    "model": model_name,
                    "available_models": available_models,
                },
            )
        
        # 更新请求中的模型名称（去掉 provider 前缀）
        request_copy = request.copy()
        request_copy["model"] = model_name
        request_copy["_provider"] = provider_name
        request_copy["_original_model"] = model_id
        
        stream = request.get("stream", False)
        return await provider.chat_completion(request_copy, stream=stream)
    
    def update_mapping(self, model: str, provider: str) -> None:
        """
        更新模型到 Provider 的映射
        
        Args:
            model: 模型名称
            provider: Provider 名称
        """
        self._mappings[model] = provider
    
    def remove_mapping(self, model: str) -> bool:
        """
        移除模型映射
        
        Args:
            model: 模型名称
            
        Returns:
            bool: 是否成功移除
        """
        if model in self._mappings:
            del self._mappings[model]
            return True
        return False
    
    def get_mapping(self, model: str) -> str:
        """
        获取模型的默认 Provider 映射
        
        Args:
            model: 模型名称
            
        Returns:
            str: Provider 名称，如果没有映射则返回 None
        """
        return self._mappings.get(model)
    
    def list_mappings(self) -> Dict[str, str]:
        """
        列出所有模型映射
        
        Returns:
            Dict[str, str]: 模型到 Provider 的映射字典
        """
        return self._mappings.copy()


# 全局实例
model_router = ModelRouter()
