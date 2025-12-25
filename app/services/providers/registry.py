# app/services/providers/registry.py
"""
Provider Registry - 管理所有已注册的 Provider 实例

Requirements:
- 2.1: 维护所有已注册 Provider 实例的字典
- 2.2: 应用启动时自动发现和注册所有可用 Provider
- 2.4: 支持运行时启用/禁用单个 Provider
- 2.5: 禁用的 Provider 收到请求时返回 "provider disabled" 错误
- 2.6: 暴露 get_provider(name), list_providers(), is_enabled(name) 方法
"""

from typing import Dict, Optional, List, Type
from app.services.providers.base import BaseProvider, ModelInfo
from app.core.exception import ProviderException, ProviderErrorCode


class ProviderRegistry:
    """
    Provider 注册中心 - 单例模式
    
    管理所有 AI Provider 的注册、发现和访问。
    
    Attributes:
        _instance: 单例实例
        _providers: 已注册的 Provider 字典 {name: provider}
        _model_mapping: 模型到 Provider 的映射 {full_model_id: provider_name}
    """
    
    _instance: Optional['ProviderRegistry'] = None
    _providers: Dict[str, BaseProvider]
    _model_mapping: Dict[str, str]
    _initialized: bool = False
    
    def __new__(cls) -> 'ProviderRegistry':
        """单例模式实现"""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._providers = {}
            cls._instance._model_mapping = {}
            cls._instance._initialized = True
        return cls._instance
    
    def register(self, provider: BaseProvider) -> None:
        """
        注册 Provider
        
        Args:
            provider: 要注册的 Provider 实例
            
        Raises:
            ValueError: 如果 provider 无效或已存在同名 provider
        """
        if not isinstance(provider, BaseProvider):
            raise ValueError(f"Provider must be an instance of BaseProvider, got {type(provider)}")
        
        if not provider.name:
            raise ValueError("Provider must have a non-empty name")
        
        self._providers[provider.name] = provider
        
        # 更新模型映射
        for model in provider.supported_models:
            full_id = provider.get_full_model_id(model.id)
            self._model_mapping[full_id] = provider.name
    
    def unregister(self, name: str) -> bool:
        """
        注销 Provider
        
        Args:
            name: Provider 名称
            
        Returns:
            bool: 是否成功注销
        """
        if name not in self._providers:
            return False
        
        provider = self._providers[name]
        
        # 移除模型映射
        for model in provider.supported_models:
            full_id = provider.get_full_model_id(model.id)
            if full_id in self._model_mapping:
                del self._model_mapping[full_id]
        
        del self._providers[name]
        return True
    
    def get_provider(self, name: str) -> Optional[BaseProvider]:
        """
        获取 Provider 实例
        
        Args:
            name: Provider 名称
            
        Returns:
            BaseProvider 实例或 None
        """
        return self._providers.get(name)
    
    def get_enabled_provider(self, name: str) -> BaseProvider:
        """
        获取启用的 Provider 实例，如果 Provider 不存在或已禁用则抛出异常
        
        Args:
            name: Provider 名称
            
        Returns:
            BaseProvider 实例
            
        Raises:
            ProviderException: 如果 Provider 不存在或已禁用
        """
        provider = self.get_provider(name)
        
        if provider is None:
            raise ProviderException(
                message=f"Provider not found: {name}",
                error_code=ProviderErrorCode.PROVIDER_NOT_FOUND,
                provider=name,
            )
        
        if not provider.is_enabled():
            raise ProviderException(
                message=f"Provider is disabled: {name}",
                error_code=ProviderErrorCode.PROVIDER_DISABLED,
                provider=name,
            )
        
        return provider
    
    def get_provider_for_model(self, model_id: str) -> Optional[BaseProvider]:
        """
        根据模型ID获取 Provider
        
        Args:
            model_id: 模型ID (可以是 provider/model 格式或纯模型名)
            
        Returns:
            BaseProvider 实例或 None
        """
        # 解析 provider/model 格式
        if "/" in model_id:
            provider_name, _ = model_id.split("/", 1)
            return self.get_provider(provider_name)
        
        # 无前缀时在所有 provider 中查找
        for provider in self._providers.values():
            if provider.supports_model(model_id):
                return provider
        
        return None
    
    def get_enabled_provider_for_model(self, model_id: str) -> BaseProvider:
        """
        根据模型ID获取启用的 Provider，如果 Provider 不存在或已禁用则抛出异常
        
        Args:
            model_id: 模型ID (可以是 provider/model 格式或纯模型名)
            
        Returns:
            BaseProvider 实例
            
        Raises:
            ProviderException: 如果 Provider 不存在或已禁用
        """
        provider = self.get_provider_for_model(model_id)
        
        if provider is None:
            raise ProviderException(
                message=f"No provider found for model: {model_id}",
                error_code=ProviderErrorCode.MODEL_NOT_FOUND,
                details={"model": model_id},
            )
        
        if not provider.is_enabled():
            raise ProviderException(
                message=f"Provider is disabled: {provider.name}",
                error_code=ProviderErrorCode.PROVIDER_DISABLED,
                provider=provider.name,
            )
        
        return provider
    
    def list_providers(self) -> List[BaseProvider]:
        """
        列出所有 Provider
        
        Returns:
            所有已注册的 Provider 列表
        """
        return list(self._providers.values())
    
    def list_enabled_providers(self) -> List[BaseProvider]:
        """
        列出所有启用的 Provider
        
        Returns:
            所有启用的 Provider 列表
        """
        return [p for p in self._providers.values() if p.is_enabled()]
    
    def list_all_models(self) -> List[Dict]:
        """
        列出所有可用模型
        
        Returns:
            所有启用 Provider 的模型列表，包含完整的 provider/model ID
        """
        models = []
        for provider in self.list_enabled_providers():
            for model in provider.supported_models:
                models.append({
                    "id": provider.get_full_model_id(model.id),
                    "object": "model",
                    "provider": provider.name,
                    "provider_display": provider.display_name,
                    "name": model.name,
                    "capabilities": [c.value for c in model.capabilities],
                    "max_tokens": model.max_tokens,
                    "context_window": model.context_window,
                    "is_default": model.is_default,
                })
        return models
    
    def is_registered(self, name: str) -> bool:
        """
        检查 Provider 是否已注册
        
        Args:
            name: Provider 名称
            
        Returns:
            bool: 是否已注册
        """
        return name in self._providers
    
    def is_enabled(self, name: str) -> bool:
        """
        检查 Provider 是否启用
        
        Args:
            name: Provider 名称
            
        Returns:
            bool: 是否启用 (未注册返回 False)
        """
        provider = self.get_provider(name)
        return provider.is_enabled() if provider else False
    
    def enable(self, name: str) -> bool:
        """
        启用 Provider
        
        Args:
            name: Provider 名称
            
        Returns:
            bool: 是否成功启用
        """
        provider = self.get_provider(name)
        if provider:
            provider.enable()
            return True
        return False
    
    def disable(self, name: str) -> bool:
        """
        禁用 Provider
        
        Args:
            name: Provider 名称
            
        Returns:
            bool: 是否成功禁用
        """
        provider = self.get_provider(name)
        if provider:
            provider.disable()
            return True
        return False
    
    def clear(self) -> None:
        """
        清空所有注册的 Provider (主要用于测试)
        """
        self._providers.clear()
        self._model_mapping.clear()
    
    def get_provider_names(self) -> List[str]:
        """
        获取所有已注册的 Provider 名称
        
        Returns:
            Provider 名称列表
        """
        return list(self._providers.keys())
    
    def __len__(self) -> int:
        """返回已注册的 Provider 数量"""
        return len(self._providers)
    
    def __contains__(self, name: str) -> bool:
        """检查 Provider 是否已注册"""
        return name in self._providers


# 全局单例实例
provider_registry = ProviderRegistry()
