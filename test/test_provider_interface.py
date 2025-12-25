# test/test_provider_interface.py
"""
Property-Based Tests for Provider Interface Compliance

**Property 1: Provider Interface Compliance**
*For any* registered Provider instance, it SHALL be an instance of BaseProvider 
and SHALL have non-empty `name`, `display_name`, `supported_models`, and `config_schema` properties.

**Validates: Requirements 1.1, 1.2, 1.3**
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


# Concrete implementation of BaseProvider for property testing
class MockProvider(BaseProvider):
    """Concrete test implementation of BaseProvider"""
    
    name = "test_provider"
    display_name = "Test Provider"
    
    def __init__(self, config: ProviderConfig, models: List[ModelInfo] = None):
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
                "timeout": {"type": "integer", "title": "超时(秒)", "default": 120},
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
    max_size=50
).filter(lambda x: x and not x[0].isdigit())

display_name_strategy = st.text(min_size=1, max_size=100).filter(lambda x: x.strip())

capability_strategy = st.sampled_from(list(ProviderCapability))

# Model IDs should not contain "/" as it's used as provider/model separator
model_id_strategy = st.text(
    alphabet=st.characters(whitelist_categories=('Ll', 'Lu', 'Nd'), whitelist_characters='-_.'),
    min_size=1,
    max_size=50
).filter(lambda x: x.strip() and '/' not in x)

model_info_strategy = st.builds(
    ModelInfo,
    id=model_id_strategy,
    name=st.text(min_size=1, max_size=100).filter(lambda x: x.strip()),
    capabilities=st.lists(capability_strategy, min_size=1, max_size=6, unique=True),
    max_tokens=st.integers(min_value=1, max_value=1000000),
    context_window=st.integers(min_value=1, max_value=10000000),
    is_default=st.booleans(),
)

provider_config_strategy = st.builds(
    ProviderConfig,
    enabled=st.booleans(),
    api_key=st.text(max_size=100),
    base_url=st.text(max_size=200),
    proxy_url=st.text(max_size=200),
    timeout=st.integers(min_value=1, max_value=3600),
    max_retries=st.integers(min_value=0, max_value=10),
)


class TestProviderInterfaceCompliance:
    """
    Property 1: Provider Interface Compliance
    
    Feature: multi-provider-architecture
    Property 1: Provider Interface Compliance
    
    *For any* registered Provider instance, it SHALL be an instance of BaseProvider 
    and SHALL have non-empty `name`, `display_name`, `supported_models`, and `config_schema` properties.
    
    **Validates: Requirements 1.1, 1.2, 1.3**
    """
    
    @given(config=provider_config_strategy)
    @settings(max_examples=100)
    def test_provider_is_instance_of_base_provider(self, config: ProviderConfig):
        """Any Provider instance SHALL be an instance of BaseProvider"""
        provider = MockProvider(config)
        assert isinstance(provider, BaseProvider)
    
    @given(config=provider_config_strategy)
    @settings(max_examples=100)
    def test_provider_has_non_empty_name(self, config: ProviderConfig):
        """Any Provider SHALL have a non-empty name property"""
        provider = MockProvider(config)
        assert provider.name
        assert isinstance(provider.name, str)
        assert len(provider.name) > 0
    
    @given(config=provider_config_strategy)
    @settings(max_examples=100)
    def test_provider_has_non_empty_display_name(self, config: ProviderConfig):
        """Any Provider SHALL have a non-empty display_name property"""
        provider = MockProvider(config)
        assert provider.display_name
        assert isinstance(provider.display_name, str)
        assert len(provider.display_name) > 0
    
    @given(config=provider_config_strategy, models=st.lists(model_info_strategy, min_size=1, max_size=10))
    @settings(max_examples=100)
    def test_provider_has_non_empty_supported_models(self, config: ProviderConfig, models: List[ModelInfo]):
        """Any Provider SHALL have a non-empty supported_models property"""
        provider = MockProvider(config, models)
        assert provider.supported_models
        assert isinstance(provider.supported_models, list)
        assert len(provider.supported_models) > 0
        for model in provider.supported_models:
            assert isinstance(model, ModelInfo)
    
    @given(config=provider_config_strategy)
    @settings(max_examples=100)
    def test_provider_has_non_empty_config_schema(self, config: ProviderConfig):
        """Any Provider SHALL have a non-empty config_schema property"""
        provider = MockProvider(config)
        assert provider.config_schema
        assert isinstance(provider.config_schema, dict)
        assert "type" in provider.config_schema
        assert "properties" in provider.config_schema
    
    @given(config=provider_config_strategy, models=st.lists(model_info_strategy, min_size=1, max_size=10))
    @settings(max_examples=100)
    def test_model_info_has_required_fields(self, config: ProviderConfig, models: List[ModelInfo]):
        """Each ModelInfo SHALL have all required fields"""
        provider = MockProvider(config, models)
        for model in provider.supported_models:
            assert model.id
            assert model.name
            assert isinstance(model.capabilities, list)
            assert len(model.capabilities) > 0
            assert model.max_tokens > 0
            assert model.context_window > 0
    
    @given(config=provider_config_strategy, models=st.lists(model_info_strategy, min_size=1, max_size=10))
    @settings(max_examples=100)
    def test_get_full_model_id_format(self, config: ProviderConfig, models: List[ModelInfo]):
        """get_full_model_id SHALL return provider/model format"""
        provider = MockProvider(config, models)
        for model in provider.supported_models:
            full_id = provider.get_full_model_id(model.id)
            assert "/" in full_id
            parts = full_id.split("/", 1)
            assert parts[0] == provider.name
            assert parts[1] == model.id
    
    @given(config=provider_config_strategy, models=st.lists(model_info_strategy, min_size=1, max_size=10))
    @settings(max_examples=100)
    def test_list_models_includes_provider_info(self, config: ProviderConfig, models: List[ModelInfo]):
        """list_models SHALL include provider information in each model"""
        provider = MockProvider(config, models)
        model_list = provider.list_models()
        assert len(model_list) == len(models)
        for model_dict in model_list:
            assert "provider" in model_dict
            assert model_dict["provider"] == provider.name
            assert "provider_display" in model_dict
            assert model_dict["provider_display"] == provider.display_name
            assert "/" in model_dict["id"]
    
    @given(config=provider_config_strategy)
    @settings(max_examples=100)
    def test_enable_disable_functionality(self, config: ProviderConfig):
        """Provider enable/disable SHALL work correctly"""
        provider = MockProvider(config)
        
        provider.disable()
        assert not provider.is_enabled()
        
        provider.enable()
        assert provider.is_enabled()
    
    @given(config=provider_config_strategy, models=st.lists(model_info_strategy, min_size=1, max_size=10))
    @settings(max_examples=100)
    def test_supports_model_returns_correct_result(self, config: ProviderConfig, models: List[ModelInfo]):
        """supports_model SHALL return True for supported models and False otherwise"""
        provider = MockProvider(config, models)
        
        # Test with supported models
        for model in models:
            assert provider.supports_model(model.id)
            # Also test with full provider/model format
            assert provider.supports_model(f"{provider.name}/{model.id}")
        
        # Test with unsupported model
        assert not provider.supports_model("nonexistent-model-xyz-123")


class TestProviderConfigValidation:
    """Test ProviderConfig data class"""
    
    @given(config=provider_config_strategy)
    @settings(max_examples=100)
    def test_config_to_dict_hides_api_key(self, config: ProviderConfig):
        """to_dict SHALL hide sensitive api_key information"""
        config_dict = config.to_dict()
        if config.api_key:
            assert config_dict["api_key"] == "***"
        else:
            assert config_dict["api_key"] == ""
    
    @given(config=provider_config_strategy)
    @settings(max_examples=100)
    def test_config_preserves_non_sensitive_fields(self, config: ProviderConfig):
        """to_dict SHALL preserve non-sensitive fields"""
        config_dict = config.to_dict()
        assert config_dict["enabled"] == config.enabled
        assert config_dict["base_url"] == config.base_url
        assert config_dict["proxy_url"] == config.proxy_url
        assert config_dict["timeout"] == config.timeout
        assert config_dict["max_retries"] == config.max_retries


class TestModelInfoDataClass:
    """Test ModelInfo data class"""
    
    @given(model=model_info_strategy)
    @settings(max_examples=100)
    def test_model_info_to_dict(self, model: ModelInfo):
        """ModelInfo.to_dict SHALL return correct dictionary representation"""
        model_dict = model.to_dict()
        assert model_dict["id"] == model.id
        assert model_dict["name"] == model.name
        assert model_dict["max_tokens"] == model.max_tokens
        assert model_dict["context_window"] == model.context_window
        assert model_dict["is_default"] == model.is_default
        assert len(model_dict["capabilities"]) == len(model.capabilities)
        for cap in model.capabilities:
            assert cap.value in model_dict["capabilities"]


class TestProviderCapabilityEnum:
    """Test ProviderCapability enum"""
    
    def test_all_capabilities_have_string_values(self):
        """All ProviderCapability values SHALL be strings"""
        for cap in ProviderCapability:
            assert isinstance(cap.value, str)
            assert len(cap.value) > 0
    
    def test_expected_capabilities_exist(self):
        """Expected capabilities SHALL exist in the enum"""
        expected = ["chat", "vision", "image_generation", "video_generation", "reasoning", "streaming"]
        actual = [cap.value for cap in ProviderCapability]
        for exp in expected:
            assert exp in actual


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
