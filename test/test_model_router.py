# test/test_model_router.py
"""
Property-Based Tests for Model Router

**Property 3: Model Routing with Provider Prefix**
*For any* model ID in `provider/model` format, the Model_Router SHALL correctly parse it 
and route to the specified Provider. The parsed provider name SHALL match the prefix, 
and the model name SHALL match the suffix.

**Property 4: Model Routing Default Fallback**
*For any* model ID without a provider prefix that exists in the default mappings, 
the Model_Router SHALL route to the configured default Provider for that model.

**Validates: Requirements 3.1, 3.2, 3.3, 3.5**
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
from app.services.providers.registry import provider_registry
from app.services.providers.router import ModelRouter, model_router
from app.core.exception import ProviderException, ProviderErrorCode


# Concrete implementation of BaseProvider for testing
class TestProvider(BaseProvider):
    """Concrete test implementation of BaseProvider"""
    
    def __init__(self, name: str, display_name: str, config: ProviderConfig, models: List[ModelInfo] = None):
        # Set class attributes before calling super().__init__
        self.__class__.name = name
        self.__class__.display_name = display_name
        super().__init__(config)
        self._models = models or []
    
    @property
    def supported_models(self) -> List[ModelInfo]:
        return self._models
    
    @property
    def config_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "enabled": {"type": "boolean", "default": True},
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
# Provider names: alphanumeric with underscores/hyphens, not starting with digit
provider_name_strategy = st.text(
    alphabet=st.characters(whitelist_categories=('Ll',), whitelist_characters='_-'),
    min_size=2,
    max_size=20
).filter(lambda x: x and x[0].isalpha() and x.strip() == x)

# Model names: alphanumeric with hyphens/dots/underscores, no slashes
model_name_strategy = st.text(
    alphabet=st.characters(whitelist_categories=('Ll', 'Lu', 'Nd'), whitelist_characters='-_.'),
    min_size=2,
    max_size=30
).filter(lambda x: x and x.strip() == x and '/' not in x and x[0].isalpha())


@pytest.fixture(autouse=True)
def clear_registry():
    """Clear the provider registry before and after each test"""
    provider_registry.clear()
    yield
    provider_registry.clear()


class TestModelRoutingWithProviderPrefix:
    """
    Property 3: Model Routing with Provider Prefix
    
    Feature: multi-provider-architecture
    Property 3: Model Routing with Provider Prefix
    
    *For any* model ID in `provider/model` format, the Model_Router SHALL correctly parse it 
    and route to the specified Provider. The parsed provider name SHALL match the prefix, 
    and the model name SHALL match the suffix.
    
    **Validates: Requirements 3.1, 3.2**
    """
    
    @given(
        provider_name=provider_name_strategy,
        model_name=model_name_strategy
    )
    @settings(max_examples=100)
    def test_parse_model_id_with_provider_prefix(self, provider_name: str, model_name: str):
        """
        For any model ID in provider/model format, parse_model_id SHALL return 
        the correct provider name and model name.
        """
        # Skip if names are empty after filtering
        assume(provider_name and model_name)
        
        # Create a provider and register it
        config = ProviderConfig(enabled=True)
        models = [ModelInfo(
            id=model_name,
            name=f"Test {model_name}",
            capabilities=[ProviderCapability.CHAT],
            max_tokens=4096,
            context_window=8192,
        )]
        
        # Create a unique provider class for this test
        class UniqueTestProvider(BaseProvider):
            name = provider_name
            display_name = f"Test {provider_name}"
            
            def __init__(self, config, models):
                super().__init__(config)
                self._models = models
            
            @property
            def supported_models(self):
                return self._models
            
            @property
            def config_schema(self):
                return {"type": "object", "properties": {}}
            
            async def chat_completion(self, request, stream=False):
                return {}
            
            async def validate_token(self, token):
                return True
        
        provider = UniqueTestProvider(config, models)
        provider_registry.register(provider)
        
        # Test parsing
        model_id = f"{provider_name}/{model_name}"
        parsed_provider, parsed_model = ModelRouter.parse_model_id(model_id)
        
        assert parsed_provider == provider_name, f"Provider name mismatch: expected {provider_name}, got {parsed_provider}"
        assert parsed_model == model_name, f"Model name mismatch: expected {model_name}, got {parsed_model}"
    
    @given(
        provider_name=provider_name_strategy,
        model_name=model_name_strategy
    )
    @settings(max_examples=100)
    def test_get_provider_for_model_with_prefix(self, provider_name: str, model_name: str):
        """
        For any model ID in provider/model format with a registered and enabled provider,
        get_provider_for_model SHALL return the correct provider.
        """
        assume(provider_name and model_name)
        
        config = ProviderConfig(enabled=True)
        models = [ModelInfo(
            id=model_name,
            name=f"Test {model_name}",
            capabilities=[ProviderCapability.CHAT],
            max_tokens=4096,
            context_window=8192,
        )]
        
        class UniqueTestProvider(BaseProvider):
            name = provider_name
            display_name = f"Test {provider_name}"
            
            def __init__(self, config, models):
                super().__init__(config)
                self._models = models
            
            @property
            def supported_models(self):
                return self._models
            
            @property
            def config_schema(self):
                return {"type": "object", "properties": {}}
            
            async def chat_completion(self, request, stream=False):
                return {}
            
            async def validate_token(self, token):
                return True
        
        provider = UniqueTestProvider(config, models)
        provider_registry.register(provider)
        
        model_id = f"{provider_name}/{model_name}"
        retrieved_provider = ModelRouter.get_provider_for_model(model_id)
        
        assert retrieved_provider is not None
        assert retrieved_provider.name == provider_name


class TestModelRoutingDefaultFallback:
    """
    Property 4: Model Routing Default Fallback
    
    Feature: multi-provider-architecture
    Property 4: Model Routing Default Fallback
    
    *For any* model ID without a provider prefix that exists in the default mappings, 
    the Model_Router SHALL route to the configured default Provider for that model.
    
    **Validates: Requirements 3.3, 3.5**
    """
    
    def test_default_mapping_for_openai_models(self):
        """
        For OpenAI models in default mappings, parse_model_id SHALL return 'openai' as provider.
        """
        openai_models = ["gpt-4", "gpt-4-turbo", "gpt-4o", "gpt-4o-mini", "gpt-3.5-turbo", "o1", "o1-mini"]
        
        for model in openai_models:
            if model in ModelRouter.DEFAULT_MAPPINGS:
                provider, parsed_model = ModelRouter.parse_model_id(model)
                assert provider == "openai", f"Expected 'openai' for {model}, got {provider}"
                assert parsed_model == model
    
    def test_default_mapping_for_claude_models(self):
        """
        For Claude models in default mappings, parse_model_id SHALL return 'claude' as provider.
        """
        claude_models = ["claude-3-opus", "claude-3-sonnet", "claude-3.5-sonnet"]
        
        for model in claude_models:
            if model in ModelRouter.DEFAULT_MAPPINGS:
                provider, parsed_model = ModelRouter.parse_model_id(model)
                assert provider == "claude", f"Expected 'claude' for {model}, got {provider}"
                assert parsed_model == model
    
    def test_default_mapping_for_gemini_models(self):
        """
        For Gemini models in default mappings, parse_model_id SHALL return 'gemini' as provider.
        """
        gemini_models = ["gemini-pro", "gemini-1.5-pro", "gemini-1.5-flash"]
        
        for model in gemini_models:
            if model in ModelRouter.DEFAULT_MAPPINGS:
                provider, parsed_model = ModelRouter.parse_model_id(model)
                assert provider == "gemini", f"Expected 'gemini' for {model}, got {provider}"
                assert parsed_model == model
    
    def test_default_mapping_for_grok_models(self):
        """
        For Grok models in default mappings, parse_model_id SHALL return 'grok' as provider.
        """
        grok_models = ["grok-3", "grok-3-vision", "grok-4.1", "grok-4.1-vision"]
        
        for model in grok_models:
            if model in ModelRouter.DEFAULT_MAPPINGS:
                provider, parsed_model = ModelRouter.parse_model_id(model)
                assert provider == "grok", f"Expected 'grok' for {model}, got {provider}"
                assert parsed_model == model
    
    @given(model_name=st.sampled_from(list(ModelRouter.DEFAULT_MAPPINGS.keys())))
    @settings(max_examples=100)
    def test_all_default_mappings_parse_correctly(self, model_name: str):
        """
        For any model in DEFAULT_MAPPINGS, parse_model_id SHALL return the mapped provider.
        """
        expected_provider = ModelRouter.DEFAULT_MAPPINGS[model_name]
        provider, parsed_model = ModelRouter.parse_model_id(model_name)
        
        assert provider == expected_provider, f"Expected {expected_provider} for {model_name}, got {provider}"
        assert parsed_model == model_name
    
    def test_fallback_to_registered_provider_when_no_default_mapping(self):
        """
        For a model without default mapping but supported by a registered provider,
        parse_model_id SHALL find the provider.
        """
        config = ProviderConfig(enabled=True)
        custom_model = "custom-unique-model-xyz"
        models = [ModelInfo(
            id=custom_model,
            name="Custom Model",
            capabilities=[ProviderCapability.CHAT],
            max_tokens=4096,
            context_window=8192,
        )]
        
        class CustomProvider(BaseProvider):
            name = "custom"
            display_name = "Custom Provider"
            
            def __init__(self, config, models):
                super().__init__(config)
                self._models = models
            
            @property
            def supported_models(self):
                return self._models
            
            @property
            def config_schema(self):
                return {"type": "object", "properties": {}}
            
            async def chat_completion(self, request, stream=False):
                return {}
            
            async def validate_token(self, token):
                return True
        
        provider = CustomProvider(config, models)
        provider_registry.register(provider)
        
        # Model not in default mappings but supported by registered provider
        parsed_provider, parsed_model = ModelRouter.parse_model_id(custom_model)
        
        assert parsed_provider == "custom"
        assert parsed_model == custom_model


class TestModelRouterEdgeCases:
    """Test edge cases for Model Router"""
    
    def test_empty_model_id_raises_exception(self):
        """Empty model ID SHALL raise ProviderException"""
        with pytest.raises(ProviderException) as exc_info:
            ModelRouter.parse_model_id("")
        
        assert exc_info.value.error_code == ProviderErrorCode.INVALID_REQUEST.value
    
    def test_whitespace_only_model_id_raises_exception(self):
        """Whitespace-only model ID SHALL raise ProviderException"""
        with pytest.raises(ProviderException) as exc_info:
            ModelRouter.parse_model_id("   ")
        
        assert exc_info.value.error_code == ProviderErrorCode.INVALID_REQUEST.value
    
    def test_empty_provider_in_prefix_raises_exception(self):
        """Model ID with empty provider prefix SHALL raise ProviderException"""
        with pytest.raises(ProviderException) as exc_info:
            ModelRouter.parse_model_id("/model-name")
        
        assert exc_info.value.error_code == ProviderErrorCode.INVALID_REQUEST.value
    
    def test_empty_model_in_prefix_raises_exception(self):
        """Model ID with empty model suffix SHALL raise ProviderException"""
        with pytest.raises(ProviderException) as exc_info:
            ModelRouter.parse_model_id("provider/")
        
        assert exc_info.value.error_code == ProviderErrorCode.INVALID_REQUEST.value
    
    def test_model_id_with_multiple_slashes(self):
        """Model ID with multiple slashes SHALL only split on first slash"""
        config = ProviderConfig(enabled=True)
        models = [ModelInfo(
            id="model/with/slashes",
            name="Model With Slashes",
            capabilities=[ProviderCapability.CHAT],
            max_tokens=4096,
            context_window=8192,
        )]
        
        class SlashProvider(BaseProvider):
            name = "testprovider"
            display_name = "Test Provider"
            
            def __init__(self, config, models):
                super().__init__(config)
                self._models = models
            
            @property
            def supported_models(self):
                return self._models
            
            @property
            def config_schema(self):
                return {"type": "object", "properties": {}}
            
            async def chat_completion(self, request, stream=False):
                return {}
            
            async def validate_token(self, token):
                return True
        
        provider = SlashProvider(config, models)
        provider_registry.register(provider)
        
        parsed_provider, parsed_model = ModelRouter.parse_model_id("testprovider/model/with/slashes")
        
        assert parsed_provider == "testprovider"
        assert parsed_model == "model/with/slashes"


class TestModelRouterMappingOperations:
    """Test ModelRouter mapping operations"""
    
    def test_update_mapping(self):
        """update_mapping SHALL add or update a model mapping"""
        router = ModelRouter()
        router.update_mapping("new-model", "new-provider")
        
        assert router.get_mapping("new-model") == "new-provider"
    
    def test_remove_mapping(self):
        """remove_mapping SHALL remove an existing mapping"""
        router = ModelRouter({"test-model": "test-provider"})
        
        assert router.get_mapping("test-model") == "test-provider"
        
        result = router.remove_mapping("test-model")
        
        assert result is True
        assert router.get_mapping("test-model") is None
    
    def test_remove_nonexistent_mapping(self):
        """remove_mapping SHALL return False for nonexistent mapping"""
        router = ModelRouter()
        result = router.remove_mapping("nonexistent-model")
        
        assert result is False
    
    def test_list_mappings(self):
        """list_mappings SHALL return a copy of all mappings"""
        router = ModelRouter({"custom-model": "custom-provider"})
        mappings = router.list_mappings()
        
        assert "custom-model" in mappings
        assert mappings["custom-model"] == "custom-provider"
        
        # Verify it's a copy
        mappings["another-model"] = "another-provider"
        assert "another-model" not in router.list_mappings()
    
    def test_custom_mappings_override_defaults(self):
        """Custom mappings SHALL override default mappings"""
        router = ModelRouter({"gpt-4": "custom-openai"})
        
        assert router.get_mapping("gpt-4") == "custom-openai"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])



class TestUnknownModelErrorHandling:
    """
    Property 5: Unknown Model Error Handling
    
    Feature: multi-provider-architecture
    Property 5: Unknown Model Error Handling
    
    *For any* model ID that does not exist in any enabled Provider and has no default mapping, 
    the Model_Router SHALL raise a ProviderException with error code "MODEL_NOT_FOUND".
    
    **Validates: Requirements 3.4**
    """
    
    # Strategy for generating unknown model names that won't match any default mappings
    unknown_model_strategy = st.text(
        alphabet=st.characters(whitelist_categories=('Ll', 'Nd'), whitelist_characters='-_'),
        min_size=10,
        max_size=30
    ).filter(
        lambda x: x and x.strip() == x and '/' not in x and x[0].isalpha()
    ).filter(
        lambda x: x not in ModelRouter.DEFAULT_MAPPINGS
    ).map(
        lambda x: f"unknown-{x}-xyz"  # Prefix to ensure uniqueness
    )
    
    @given(unknown_model=unknown_model_strategy)
    @settings(max_examples=100)
    def test_unknown_model_raises_model_not_found(self, unknown_model: str):
        """
        For any model ID not in default mappings and not supported by any provider,
        parse_model_id SHALL raise ProviderException with MODEL_NOT_FOUND error code.
        """
        # Ensure the model is not in default mappings
        assume(unknown_model not in ModelRouter.DEFAULT_MAPPINGS)
        
        with pytest.raises(ProviderException) as exc_info:
            ModelRouter.parse_model_id(unknown_model)
        
        assert exc_info.value.error_code == ProviderErrorCode.MODEL_NOT_FOUND.value
        assert "model" in exc_info.value.details
        assert exc_info.value.details["model"] == unknown_model
    
    @given(unknown_model=unknown_model_strategy)
    @settings(max_examples=100)
    def test_unknown_model_error_includes_available_models(self, unknown_model: str):
        """
        For any unknown model error, the exception SHALL include available_models in details.
        """
        assume(unknown_model not in ModelRouter.DEFAULT_MAPPINGS)
        
        with pytest.raises(ProviderException) as exc_info:
            ModelRouter.parse_model_id(unknown_model)
        
        assert "available_models" in exc_info.value.details
        assert isinstance(exc_info.value.details["available_models"], list)
    
    def test_unknown_model_with_registered_providers_shows_their_models(self):
        """
        When providers are registered, unknown model error SHALL include their models.
        """
        # Register a provider with some models
        config = ProviderConfig(enabled=True)
        models = [
            ModelInfo(
                id="registered-model-1",
                name="Registered Model 1",
                capabilities=[ProviderCapability.CHAT],
                max_tokens=4096,
                context_window=8192,
            ),
            ModelInfo(
                id="registered-model-2",
                name="Registered Model 2",
                capabilities=[ProviderCapability.CHAT],
                max_tokens=4096,
                context_window=8192,
            ),
        ]
        
        class AvailableProvider(BaseProvider):
            name = "available"
            display_name = "Available Provider"
            
            def __init__(self, config, models):
                super().__init__(config)
                self._models = models
            
            @property
            def supported_models(self):
                return self._models
            
            @property
            def config_schema(self):
                return {"type": "object", "properties": {}}
            
            async def chat_completion(self, request, stream=False):
                return {}
            
            async def validate_token(self, token):
                return True
        
        provider = AvailableProvider(config, models)
        provider_registry.register(provider)
        
        with pytest.raises(ProviderException) as exc_info:
            ModelRouter.parse_model_id("completely-unknown-model-xyz")
        
        available_models = exc_info.value.details["available_models"]
        assert "available/registered-model-1" in available_models
        assert "available/registered-model-2" in available_models
    
    def test_unknown_provider_in_prefix_format_raises_provider_not_found(self):
        """
        For model ID with unknown provider prefix, get_provider_for_model SHALL raise 
        PROVIDER_NOT_FOUND error.
        """
        with pytest.raises(ProviderException) as exc_info:
            ModelRouter.get_provider_for_model("unknown-provider/some-model")
        
        assert exc_info.value.error_code == ProviderErrorCode.PROVIDER_NOT_FOUND.value
        assert exc_info.value.provider == "unknown-provider"
    
    def test_unknown_provider_error_includes_available_providers(self):
        """
        For unknown provider error, the exception SHALL include available_providers in details.
        """
        # Register a provider first
        config = ProviderConfig(enabled=True)
        models = [ModelInfo(
            id="test-model",
            name="Test Model",
            capabilities=[ProviderCapability.CHAT],
            max_tokens=4096,
            context_window=8192,
        )]
        
        class KnownProvider(BaseProvider):
            name = "known"
            display_name = "Known Provider"
            
            def __init__(self, config, models):
                super().__init__(config)
                self._models = models
            
            @property
            def supported_models(self):
                return self._models
            
            @property
            def config_schema(self):
                return {"type": "object", "properties": {}}
            
            async def chat_completion(self, request, stream=False):
                return {}
            
            async def validate_token(self, token):
                return True
        
        provider = KnownProvider(config, models)
        provider_registry.register(provider)
        
        with pytest.raises(ProviderException) as exc_info:
            ModelRouter.get_provider_for_model("unknown-provider/some-model")
        
        assert "available_providers" in exc_info.value.details
        assert "known" in exc_info.value.details["available_providers"]
    
    @given(
        provider_name=provider_name_strategy,
        unknown_model=st.text(
            alphabet=st.characters(whitelist_categories=('Ll', 'Nd'), whitelist_characters='-_'),
            min_size=5,
            max_size=20
        ).filter(lambda x: x and x.strip() == x and '/' not in x and x[0].isalpha())
    )
    @settings(max_examples=100)
    def test_model_not_supported_by_provider_raises_error(self, provider_name: str, unknown_model: str):
        """
        For a model ID with valid provider prefix but unsupported model,
        route_chat_completion SHALL raise MODEL_NOT_FOUND error.
        """
        assume(provider_name and unknown_model)
        
        # Register a provider with specific models
        config = ProviderConfig(enabled=True)
        supported_model = "supported-model-only"
        models = [ModelInfo(
            id=supported_model,
            name="Supported Model",
            capabilities=[ProviderCapability.CHAT],
            max_tokens=4096,
            context_window=8192,
        )]
        
        class LimitedProvider(BaseProvider):
            name = provider_name
            display_name = f"Limited {provider_name}"
            
            def __init__(self, config, models):
                super().__init__(config)
                self._models = models
            
            @property
            def supported_models(self):
                return self._models
            
            @property
            def config_schema(self):
                return {"type": "object", "properties": {}}
            
            async def chat_completion(self, request, stream=False):
                return {}
            
            async def validate_token(self, token):
                return True
        
        provider = LimitedProvider(config, models)
        provider_registry.register(provider)
        
        # Try to use an unsupported model
        assume(unknown_model != supported_model)
        
        with pytest.raises(ProviderException) as exc_info:
            import asyncio
            asyncio.get_event_loop().run_until_complete(
                ModelRouter.route_chat_completion({"model": f"{provider_name}/{unknown_model}"})
            )
        
        assert exc_info.value.error_code == ProviderErrorCode.MODEL_NOT_FOUND.value
        assert exc_info.value.provider == provider_name
        assert "available_models" in exc_info.value.details
        assert supported_model in exc_info.value.details["available_models"]
