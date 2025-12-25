# test/test_models_api.py
"""
Property-Based Tests for Models API

**Property 11: Models List Format**
*For any* call to `/v1/models`, all returned model IDs SHALL be in `provider/model` format,
and each model SHALL include provider, capabilities, and max_tokens fields.

**Validates: Requirements 3.6, 3.7**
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
from app.services.providers.registry import ProviderRegistry, provider_registry


def create_test_provider_class(name: str, display_name: str):
    """
    Factory function to create unique TestProvider classes.
    
    This avoids the issue of modifying class attributes on a shared class,
    which causes problems when registering multiple providers.
    """
    class DynamicTestProvider(BaseProvider):
        """Dynamically created test provider"""
        
        # Set class attributes directly on the new class
        pass
    
    # Set the class attributes
    DynamicTestProvider.name = name
    DynamicTestProvider.display_name = display_name
    
    return DynamicTestProvider


class MockTestProvider(BaseProvider):
    """
    Mock test implementation of BaseProvider.
    
    Uses instance-level name storage to avoid class attribute conflicts.
    """
    
    # Default class attributes (will be overridden per instance)
    name = "mock"
    display_name = "Mock Provider"
    
    def __init__(self, provider_name: str, provider_display_name: str, config: ProviderConfig, models: List[ModelInfo] = None):
        # Store the name before calling super().__init__
        self._provider_name = provider_name
        self._provider_display_name = provider_display_name
        
        # Temporarily set class attributes for super().__init__ validation
        type(self).name = provider_name
        type(self).display_name = provider_display_name
        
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
    def name(self) -> str:
        return self._provider_name
    
    @property
    def display_name(self) -> str:
        return self._provider_display_name
    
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
    
    def get_full_model_id(self, model: str) -> str:
        """Override to use instance name"""
        return f"{self._provider_name}/{model}"


# Strategies for generating test data
provider_name_strategy = st.text(
    alphabet=st.characters(whitelist_categories=('Ll', 'Lu', 'Nd'), whitelist_characters='_-'),
    min_size=1,
    max_size=20
).filter(lambda x: x and not x[0].isdigit() and x.strip() == x)

display_name_strategy = st.text(min_size=1, max_size=50).filter(lambda x: x.strip())

capability_strategy = st.sampled_from(list(ProviderCapability))

model_id_strategy = st.text(
    alphabet=st.characters(whitelist_categories=('Ll', 'Lu', 'Nd'), whitelist_characters='-_.'),
    min_size=1,
    max_size=20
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
    enabled=st.just(True),  # Always enabled for these tests
    api_key=st.text(min_size=1, max_size=50),
    base_url=st.text(max_size=100),
    proxy_url=st.text(max_size=100),
    timeout=st.integers(min_value=1, max_value=3600),
    max_retries=st.integers(min_value=0, max_value=10),
)


@pytest.fixture
def fresh_registry():
    """Create a fresh registry instance for each test"""
    provider_registry.clear()
    yield provider_registry
    provider_registry.clear()


class TestModelsListFormat:
    """
    Property 11: Models List Format
    
    Feature: multi-provider-architecture
    Property 11: Models List Format
    
    *For any* call to `/v1/models`, all returned model IDs SHALL be in `provider/model` format,
    and each model SHALL include provider, capabilities, and max_tokens fields.
    
    **Validates: Requirements 3.6, 3.7**
    """
    
    @given(
        name=provider_name_strategy,
        display_name=display_name_strategy,
        config=provider_config_strategy,
        models=st.lists(model_info_strategy, min_size=1, max_size=5)
    )
    @settings(max_examples=100)
    def test_model_ids_in_provider_model_format(
        self, 
        name: str, 
        display_name: str, 
        config: ProviderConfig,
        models: List[ModelInfo]
    ):
        """
        For any enabled Provider, all model IDs SHALL be in provider/model format
        """
        provider_registry.clear()
        
        try:
            provider = MockTestProvider(name, display_name, config, models)
            provider_registry.register(provider)
            
            all_models = provider_registry.list_all_models()
            
            for model_dict in all_models:
                model_id = model_dict["id"]
                # ID must contain exactly one slash
                assert "/" in model_id, f"Model ID '{model_id}' is not in provider/model format"
                
                parts = model_id.split("/", 1)
                assert len(parts) == 2, f"Model ID '{model_id}' has invalid format"
                
                provider_part, model_part = parts
                assert provider_part, f"Provider part is empty in '{model_id}'"
                assert model_part, f"Model part is empty in '{model_id}'"
                
                # Provider part should match the registered provider name
                assert provider_part == name, f"Provider part '{provider_part}' doesn't match '{name}'"
        finally:
            provider_registry.clear()
    
    @given(
        name=provider_name_strategy,
        display_name=display_name_strategy,
        config=provider_config_strategy,
        models=st.lists(model_info_strategy, min_size=1, max_size=5)
    )
    @settings(max_examples=100)
    def test_models_include_provider_field(
        self, 
        name: str, 
        display_name: str, 
        config: ProviderConfig,
        models: List[ModelInfo]
    ):
        """
        For any model in the list, it SHALL include the provider field
        """
        provider_registry.clear()
        
        try:
            provider = MockTestProvider(name, display_name, config, models)
            provider_registry.register(provider)
            
            all_models = provider_registry.list_all_models()
            
            for model_dict in all_models:
                assert "provider" in model_dict, f"Model {model_dict.get('id')} missing 'provider' field"
                assert model_dict["provider"] == name
                
                assert "provider_display" in model_dict, f"Model {model_dict.get('id')} missing 'provider_display' field"
                assert model_dict["provider_display"] == display_name
        finally:
            provider_registry.clear()
    
    @given(
        name=provider_name_strategy,
        display_name=display_name_strategy,
        config=provider_config_strategy,
        models=st.lists(model_info_strategy, min_size=1, max_size=5)
    )
    @settings(max_examples=100)
    def test_models_include_capabilities_field(
        self, 
        name: str, 
        display_name: str, 
        config: ProviderConfig,
        models: List[ModelInfo]
    ):
        """
        For any model in the list, it SHALL include the capabilities field
        """
        provider_registry.clear()
        
        try:
            provider = MockTestProvider(name, display_name, config, models)
            provider_registry.register(provider)
            
            all_models = provider_registry.list_all_models()
            
            for model_dict in all_models:
                assert "capabilities" in model_dict, f"Model {model_dict.get('id')} missing 'capabilities' field"
                
                capabilities = model_dict["capabilities"]
                assert isinstance(capabilities, list), f"Capabilities should be a list"
                assert len(capabilities) > 0, f"Capabilities should not be empty"
                
                # All capabilities should be valid string values
                valid_capabilities = {c.value for c in ProviderCapability}
                for cap in capabilities:
                    assert cap in valid_capabilities, f"Invalid capability '{cap}'"
        finally:
            provider_registry.clear()
    
    @given(
        name=provider_name_strategy,
        display_name=display_name_strategy,
        config=provider_config_strategy,
        models=st.lists(model_info_strategy, min_size=1, max_size=5)
    )
    @settings(max_examples=100)
    def test_models_include_max_tokens_field(
        self, 
        name: str, 
        display_name: str, 
        config: ProviderConfig,
        models: List[ModelInfo]
    ):
        """
        For any model in the list, it SHALL include the max_tokens field
        """
        provider_registry.clear()
        
        try:
            provider = MockTestProvider(name, display_name, config, models)
            provider_registry.register(provider)
            
            all_models = provider_registry.list_all_models()
            
            for model_dict in all_models:
                assert "max_tokens" in model_dict, f"Model {model_dict.get('id')} missing 'max_tokens' field"
                
                max_tokens = model_dict["max_tokens"]
                assert isinstance(max_tokens, int), f"max_tokens should be an integer"
                assert max_tokens > 0, f"max_tokens should be positive"
        finally:
            provider_registry.clear()
    
    @given(
        providers_data=st.lists(
            st.tuples(
                provider_name_strategy,
                display_name_strategy,
                provider_config_strategy,
                st.lists(model_info_strategy, min_size=1, max_size=3)
            ),
            min_size=1,
            max_size=3,
            unique_by=lambda x: x[0]  # Unique by provider name
        )
    )
    @settings(max_examples=50)
    def test_multiple_providers_all_models_listed(
        self, 
        providers_data: List[tuple]
    ):
        """
        For multiple enabled Providers, all their models SHALL be listed separately
        (Requirements 3.7)
        """
        provider_registry.clear()
        
        try:
            expected_model_count = 0
            registered_providers = []
            
            for name, display_name, config, models in providers_data:
                # Create a unique provider instance for each registration
                provider = MockTestProvider(name, display_name, config, models)
                provider_registry.register(provider)
                registered_providers.append((name, models))
                expected_model_count += len(models)
            
            all_models = provider_registry.list_all_models()
            
            # Total model count should match
            assert len(all_models) == expected_model_count, \
                f"Expected {expected_model_count} models, got {len(all_models)}"
            
            # Each provider's models should be present
            for provider_name, models in registered_providers:
                for model in models:
                    expected_id = f"{provider_name}/{model.id}"
                    model_ids = [m["id"] for m in all_models]
                    assert expected_id in model_ids, \
                        f"Model '{expected_id}' not found in list"
        finally:
            provider_registry.clear()
    
    @given(
        name=provider_name_strategy,
        display_name=display_name_strategy,
        config=provider_config_strategy,
        models=st.lists(model_info_strategy, min_size=1, max_size=5)
    )
    @settings(max_examples=100)
    def test_models_include_all_required_fields(
        self, 
        name: str, 
        display_name: str, 
        config: ProviderConfig,
        models: List[ModelInfo]
    ):
        """
        For any model in the list, it SHALL include all required fields:
        id, object, provider, provider_display, name, capabilities, max_tokens, context_window
        """
        provider_registry.clear()
        
        try:
            provider = MockTestProvider(name, display_name, config, models)
            provider_registry.register(provider)
            
            all_models = provider_registry.list_all_models()
            
            required_fields = [
                "id", "object", "provider", "provider_display", 
                "name", "capabilities", "max_tokens", "context_window"
            ]
            
            for model_dict in all_models:
                for field in required_fields:
                    assert field in model_dict, \
                        f"Model {model_dict.get('id')} missing required field '{field}'"
        finally:
            provider_registry.clear()


class TestDisabledProviderModels:
    """Test that disabled providers' models are not listed"""
    
    @given(
        name=provider_name_strategy,
        display_name=display_name_strategy,
        models=st.lists(model_info_strategy, min_size=1, max_size=5)
    )
    @settings(max_examples=50)
    def test_disabled_provider_models_not_listed(
        self, 
        name: str, 
        display_name: str, 
        models: List[ModelInfo]
    ):
        """
        For any disabled Provider, its models SHALL NOT be in list_all_models()
        """
        provider_registry.clear()
        
        try:
            # Create disabled provider
            config = ProviderConfig(enabled=False)
            provider = MockTestProvider(name, display_name, config, models)
            provider_registry.register(provider)
            
            all_models = provider_registry.list_all_models()
            
            # No models should be listed from disabled provider
            model_ids = [m["id"] for m in all_models]
            for model in models:
                expected_id = f"{name}/{model.id}"
                assert expected_id not in model_ids, \
                    f"Disabled provider's model '{expected_id}' should not be listed"
        finally:
            provider_registry.clear()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
