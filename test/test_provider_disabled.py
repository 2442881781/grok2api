# test/test_provider_disabled.py
"""
Property-Based Tests for Disabled Provider Error Handling

**Property 6: Disabled Provider Error Handling**
*For any* Provider that is disabled, routing a request to it SHALL raise a 
ProviderException with error code "PROVIDER_DISABLED".

**Validates: Requirements 2.5, 11.6**
"""

import pytest
from hypothesis import given, strategies as st, settings
from typing import List, Dict, Any, AsyncGenerator, Union

from app.services.providers.base import (
    BaseProvider,
    ProviderCapability,
    ModelInfo,
    ProviderConfig,
)
from app.services.providers.registry import ProviderRegistry
from app.core.exception import ProviderException, ProviderErrorCode


# Concrete implementation of BaseProvider for property testing
class MockProvider(BaseProvider):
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


class TestDisabledProviderErrorHandling:
    """
    Property 6: Disabled Provider Error Handling
    
    Feature: multi-provider-architecture
    Property 6: Disabled Provider Error Handling
    
    *For any* Provider that is disabled, routing a request to it SHALL raise a 
    ProviderException with error code "PROVIDER_DISABLED".
    
    **Validates: Requirements 2.5, 11.6**
    """
    
    @given(
        name=provider_name_strategy,
        display_name=display_name_strategy,
        config=provider_config_strategy
    )
    @settings(max_examples=100)
    def test_disabled_provider_raises_exception_on_get_enabled_provider(
        self, 
        name: str, 
        display_name: str, 
        config: ProviderConfig
    ):
        """
        For any disabled Provider, get_enabled_provider() SHALL raise ProviderException 
        with error code PROVIDER_DISABLED
        """
        registry = ProviderRegistry()
        registry.clear()
        
        try:
            # Create and register provider
            provider = MockProvider(name, display_name, config)
            registry.register(provider)
            
            # Disable the provider
            registry.disable(name)
            assert not registry.is_enabled(name)
            
            # Attempting to get enabled provider should raise exception
            with pytest.raises(ProviderException) as exc_info:
                registry.get_enabled_provider(name)
            
            assert exc_info.value.error_code == ProviderErrorCode.PROVIDER_DISABLED.value
            assert exc_info.value.provider == name
        finally:
            registry.clear()
    
    @given(
        name=provider_name_strategy,
        display_name=display_name_strategy,
        config=provider_config_strategy,
        models=st.lists(model_info_strategy, min_size=1, max_size=3)
    )
    @settings(max_examples=100)
    def test_disabled_provider_raises_exception_on_get_enabled_provider_for_model(
        self, 
        name: str, 
        display_name: str, 
        config: ProviderConfig,
        models: List[ModelInfo]
    ):
        """
        For any disabled Provider, get_enabled_provider_for_model() SHALL raise 
        ProviderException with error code PROVIDER_DISABLED
        """
        registry = ProviderRegistry()
        registry.clear()
        
        try:
            # Create and register provider with models
            provider = MockProvider(name, display_name, config, models)
            registry.register(provider)
            
            # Disable the provider
            registry.disable(name)
            
            # Try to get provider for any of its models
            model_id = f"{name}/{models[0].id}"
            
            with pytest.raises(ProviderException) as exc_info:
                registry.get_enabled_provider_for_model(model_id)
            
            assert exc_info.value.error_code == ProviderErrorCode.PROVIDER_DISABLED.value
            assert exc_info.value.provider == name
        finally:
            registry.clear()
    
    @given(
        name=provider_name_strategy,
        display_name=display_name_strategy,
        config=provider_config_strategy
    )
    @settings(max_examples=100)
    def test_enabled_provider_does_not_raise_exception(
        self, 
        name: str, 
        display_name: str, 
        config: ProviderConfig
    ):
        """
        For any enabled Provider, get_enabled_provider() SHALL return the provider 
        without raising an exception
        """
        registry = ProviderRegistry()
        registry.clear()
        
        try:
            # Create and register provider
            config.enabled = True  # Ensure enabled
            provider = MockProvider(name, display_name, config)
            registry.register(provider)
            
            # Enable explicitly
            registry.enable(name)
            assert registry.is_enabled(name)
            
            # Should not raise exception
            retrieved = registry.get_enabled_provider(name)
            assert retrieved is provider
        finally:
            registry.clear()
    
    @given(
        name=provider_name_strategy,
        display_name=display_name_strategy,
        config=provider_config_strategy
    )
    @settings(max_examples=100)
    def test_disabled_provider_not_in_enabled_list(
        self, 
        name: str, 
        display_name: str, 
        config: ProviderConfig
    ):
        """
        For any disabled Provider, list_enabled_providers() SHALL NOT include it
        """
        registry = ProviderRegistry()
        registry.clear()
        
        try:
            provider = MockProvider(name, display_name, config)
            registry.register(provider)
            
            # Disable the provider
            registry.disable(name)
            
            enabled_providers = registry.list_enabled_providers()
            assert provider not in enabled_providers
        finally:
            registry.clear()
    
    @given(
        name=provider_name_strategy,
        display_name=display_name_strategy,
        config=provider_config_strategy,
        models=st.lists(model_info_strategy, min_size=1, max_size=3)
    )
    @settings(max_examples=100)
    def test_disabled_provider_models_not_in_list_all_models(
        self, 
        name: str, 
        display_name: str, 
        config: ProviderConfig,
        models: List[ModelInfo]
    ):
        """
        For any disabled Provider, list_all_models() SHALL NOT include its models
        """
        registry = ProviderRegistry()
        registry.clear()
        
        try:
            provider = MockProvider(name, display_name, config, models)
            registry.register(provider)
            
            # Disable the provider
            registry.disable(name)
            
            all_models = registry.list_all_models()
            model_ids = [m["id"] for m in all_models]
            
            # None of the provider's models should be in the list
            for model in models:
                full_id = f"{name}/{model.id}"
                assert full_id not in model_ids
        finally:
            registry.clear()
    
    @given(name=provider_name_strategy)
    @settings(max_examples=100)
    def test_nonexistent_provider_raises_not_found(self, name: str):
        """
        For any non-existent Provider name, get_enabled_provider() SHALL raise 
        ProviderException with error code PROVIDER_NOT_FOUND
        """
        registry = ProviderRegistry()
        registry.clear()
        
        try:
            with pytest.raises(ProviderException) as exc_info:
                registry.get_enabled_provider(name)
            
            assert exc_info.value.error_code == ProviderErrorCode.PROVIDER_NOT_FOUND.value
            assert exc_info.value.provider == name
        finally:
            registry.clear()


class TestProviderExceptionFormat:
    """Test that ProviderException has correct format for disabled provider errors"""
    
    @given(
        name=provider_name_strategy,
        display_name=display_name_strategy,
        config=provider_config_strategy
    )
    @settings(max_examples=100)
    def test_exception_to_dict_format(
        self, 
        name: str, 
        display_name: str, 
        config: ProviderConfig
    ):
        """
        ProviderException.to_dict() SHALL return standardized error format
        """
        registry = ProviderRegistry()
        registry.clear()
        
        try:
            provider = MockProvider(name, display_name, config)
            registry.register(provider)
            registry.disable(name)
            
            with pytest.raises(ProviderException) as exc_info:
                registry.get_enabled_provider(name)
            
            error_dict = exc_info.value.to_dict()
            
            # Check structure
            assert "error" in error_dict
            assert "code" in error_dict["error"]
            assert "message" in error_dict["error"]
            assert "type" in error_dict["error"]
            assert "provider" in error_dict["error"]
            
            # Check values
            assert error_dict["error"]["code"] == ProviderErrorCode.PROVIDER_DISABLED.value
            assert error_dict["error"]["provider"] == name
        finally:
            registry.clear()
    
    @given(
        name=provider_name_strategy,
        display_name=display_name_strategy,
        config=provider_config_strategy
    )
    @settings(max_examples=100)
    def test_exception_http_status(
        self, 
        name: str, 
        display_name: str, 
        config: ProviderConfig
    ):
        """
        ProviderException for disabled provider SHALL have HTTP status 503
        """
        registry = ProviderRegistry()
        registry.clear()
        
        try:
            provider = MockProvider(name, display_name, config)
            registry.register(provider)
            registry.disable(name)
            
            with pytest.raises(ProviderException) as exc_info:
                registry.get_enabled_provider(name)
            
            # PROVIDER_DISABLED should map to 503 Service Unavailable
            assert exc_info.value.http_status == 503
        finally:
            registry.clear()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
