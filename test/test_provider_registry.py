# test/test_provider_registry.py
"""
Property-Based Tests for Provider Registry Operations

**Property 2: Provider Registry Operations**
*For any* Provider that is registered with the Registry, calling `get_provider(name)` 
SHALL return that Provider, and `list_providers()` SHALL include it in the result.

**Validates: Requirements 2.1, 2.6**
"""

import pytest
from hypothesis import given, strategies as st, settings, assume
from typing import List, Dict, Any, AsyncGenerator, Union

from app.services.providers.base import (
    BaseProvider,
    ProviderCapability,
    ModelInfo,
    ProviderConfig,
)
from app.services.providers.registry import ProviderRegistry


# Concrete implementation of BaseProvider for property testing
class TestProvider(BaseProvider):
    """Concrete test implementation of BaseProvider"""
    
    def __init__(self, name: str, display_name: str, config: ProviderConfig, models: List[ModelInfo] = None):
        # Set class attributes before calling super().__init__
        self.__class__.name = name
        self.__class__.display_name = display_name
        super().__init__(config)
        self._models = models or [
            ModelInfo(
                id="test-model",
                name="Test Model",
                capabilities=[ProviderCapability.CHAT, ProviderCapability.STREAMING],
                max_tokens=4096,
                context_window=8192,
                is_default=True,
            )
        ]
    
    @property
    def supported_models(self) -> List[ModelInfo]:
        return self._models
    
    @property
    def config_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "enabled": {"type": "boolean", "title": "启用", "default": True},
                "api_key": {"type": "string", "title": "API Key"},
            }
        }
    
    async def chat_completion(
        self, 
        request: Dict[str, Any],
        stream: bool = False
    ) -> Union[AsyncGenerator[Dict, None], Dict]:
        if stream:
            async def generate():
                yield {"choices": [{"delta": {"content": "test"}}]}
            return generate()
        return {"choices": [{"message": {"content": "test response"}}]}
    
    async def validate_token(self, token: str) -> bool:
        return len(token) > 0


# Strategies for generating test data
provider_name_strategy = st.text(
    alphabet=st.characters(whitelist_categories=('Ll', 'Lu', 'Nd'), whitelist_characters='_-'),
    min_size=1,
    max_size=30
).filter(lambda x: x and not x[0].isdigit() and x.strip() == x)

display_name_strategy = st.text(min_size=1, max_size=50).filter(lambda x: x.strip())

capability_strategy = st.sampled_from(list(ProviderCapability))

model_id_strategy = st.text(
    alphabet=st.characters(whitelist_categories=('Ll', 'Lu', 'Nd'), whitelist_characters='-_.'),
    min_size=1,
    max_size=30
).filter(lambda x: x.strip() and '/' not in x)

model_info_strategy = st.builds(
    ModelInfo,
    id=model_id_strategy,
    name=st.text(min_size=1, max_size=50).filter(lambda x: x.strip()),
    capabilities=st.lists(capability_strategy, min_size=1, max_size=4, unique=True),
    max_tokens=st.integers(min_value=1, max_value=100000),
    context_window=st.integers(min_value=1, max_value=1000000),
    is_default=st.booleans(),
)

provider_config_strategy = st.builds(
    ProviderConfig,
    enabled=st.booleans(),
    api_key=st.text(max_size=50),
    base_url=st.text(max_size=100),
    proxy_url=st.text(max_size=100),
    timeout=st.integers(min_value=1, max_value=3600),
    max_retries=st.integers(min_value=0, max_value=10),
)


@pytest.fixture
def fresh_registry():
    """Create a fresh registry instance for each test"""
    registry = ProviderRegistry()
    registry.clear()
    yield registry
    registry.clear()


class TestProviderRegistryOperations:
    """
    Property 2: Provider Registry Operations
    
    Feature: multi-provider-architecture
    Property 2: Provider Registry Operations
    
    *For any* Provider that is registered with the Registry, calling `get_provider(name)` 
    SHALL return that Provider, and `list_providers()` SHALL include it in the result.
    
    **Validates: Requirements 2.1, 2.6**
    """
    
    @given(
        name=provider_name_strategy,
        display_name=display_name_strategy,
        config=provider_config_strategy
    )
    @settings(max_examples=100)
    def test_registered_provider_can_be_retrieved(
        self, 
        name: str, 
        display_name: str, 
        config: ProviderConfig
    ):
        """
        For any registered Provider, get_provider(name) SHALL return that Provider
        """
        registry = ProviderRegistry()
        registry.clear()
        
        try:
            provider = TestProvider(name, display_name, config)
            registry.register(provider)
            
            retrieved = registry.get_provider(name)
            assert retrieved is not None
            assert retrieved is provider
            assert retrieved.name == name
        finally:
            registry.clear()
    
    @given(
        name=provider_name_strategy,
        display_name=display_name_strategy,
        config=provider_config_strategy
    )
    @settings(max_examples=100)
    def test_registered_provider_in_list_providers(
        self, 
        name: str, 
        display_name: str, 
        config: ProviderConfig
    ):
        """
        For any registered Provider, list_providers() SHALL include it in the result
        """
        registry = ProviderRegistry()
        registry.clear()
        
        try:
            provider = TestProvider(name, display_name, config)
            registry.register(provider)
            
            providers = registry.list_providers()
            assert provider in providers
            assert len(providers) >= 1
        finally:
            registry.clear()
    
    @given(
        name=provider_name_strategy,
        display_name=display_name_strategy,
        config=provider_config_strategy
    )
    @settings(max_examples=100)
    def test_is_registered_returns_true_for_registered_provider(
        self, 
        name: str, 
        display_name: str, 
        config: ProviderConfig
    ):
        """
        For any registered Provider, is_registered(name) SHALL return True
        """
        registry = ProviderRegistry()
        registry.clear()
        
        try:
            provider = TestProvider(name, display_name, config)
            registry.register(provider)
            
            assert registry.is_registered(name)
            assert name in registry
        finally:
            registry.clear()
    
    @given(
        name=provider_name_strategy,
        display_name=display_name_strategy,
        config=provider_config_strategy
    )
    @settings(max_examples=100)
    def test_unregister_removes_provider(
        self, 
        name: str, 
        display_name: str, 
        config: ProviderConfig
    ):
        """
        For any registered Provider, unregister(name) SHALL remove it from the registry
        """
        registry = ProviderRegistry()
        registry.clear()
        
        try:
            provider = TestProvider(name, display_name, config)
            registry.register(provider)
            
            assert registry.is_registered(name)
            
            result = registry.unregister(name)
            assert result is True
            assert not registry.is_registered(name)
            assert registry.get_provider(name) is None
        finally:
            registry.clear()
    
    @given(name=provider_name_strategy)
    @settings(max_examples=100)
    def test_get_provider_returns_none_for_unregistered(self, name: str):
        """
        For any unregistered name, get_provider(name) SHALL return None
        """
        registry = ProviderRegistry()
        registry.clear()
        
        try:
            assert registry.get_provider(name) is None
        finally:
            registry.clear()
    
    @given(
        name=provider_name_strategy,
        display_name=display_name_strategy,
        config=provider_config_strategy,
        models=st.lists(model_info_strategy, min_size=1, max_size=5)
    )
    @settings(max_examples=100)
    def test_list_all_models_includes_provider_models(
        self, 
        name: str, 
        display_name: str, 
        config: ProviderConfig,
        models: List[ModelInfo]
    ):
        """
        For any enabled Provider, list_all_models() SHALL include all its models
        """
        # Ensure provider is enabled
        config.enabled = True
        
        registry = ProviderRegistry()
        registry.clear()
        
        try:
            provider = TestProvider(name, display_name, config, models)
            registry.register(provider)
            
            all_models = registry.list_all_models()
            
            # All models from the provider should be in the list
            model_ids = [m["id"] for m in all_models]
            for model in models:
                full_id = f"{name}/{model.id}"
                assert full_id in model_ids
        finally:
            registry.clear()
    
    @given(
        name=provider_name_strategy,
        display_name=display_name_strategy,
        config=provider_config_strategy,
        models=st.lists(model_info_strategy, min_size=1, max_size=5)
    )
    @settings(max_examples=100)
    def test_list_all_models_format(
        self, 
        name: str, 
        display_name: str, 
        config: ProviderConfig,
        models: List[ModelInfo]
    ):
        """
        For any model in list_all_models(), it SHALL have provider/model format ID
        """
        config.enabled = True
        
        registry = ProviderRegistry()
        registry.clear()
        
        try:
            provider = TestProvider(name, display_name, config, models)
            registry.register(provider)
            
            all_models = registry.list_all_models()
            
            for model_dict in all_models:
                # ID should be in provider/model format
                assert "/" in model_dict["id"]
                parts = model_dict["id"].split("/", 1)
                assert parts[0] == name
                
                # Should have required fields
                assert "provider" in model_dict
                assert "provider_display" in model_dict
                assert "capabilities" in model_dict
                assert "max_tokens" in model_dict
        finally:
            registry.clear()


class TestProviderRegistrySingleton:
    """Test that ProviderRegistry is a singleton"""
    
    def test_singleton_pattern(self):
        """ProviderRegistry SHALL be a singleton"""
        registry1 = ProviderRegistry()
        registry2 = ProviderRegistry()
        assert registry1 is registry2
    
    def test_singleton_shares_state(self):
        """Singleton instances SHALL share state"""
        registry1 = ProviderRegistry()
        registry1.clear()
        
        try:
            config = ProviderConfig(enabled=True)
            provider = TestProvider("test", "Test", config)
            registry1.register(provider)
            
            registry2 = ProviderRegistry()
            assert registry2.is_registered("test")
            assert registry2.get_provider("test") is provider
        finally:
            registry1.clear()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
