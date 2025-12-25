# test/test_openai_provider.py
"""
Unit Tests for OpenAI Provider

Tests that the OpenAIProvider correctly implements the BaseProvider interface
and handles request passthrough and streaming responses.

**Validates: Requirements 5.1, 5.2, 5.3, 5.4, 5.5, 5.6**
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
import httpx
import json

from app.services.providers.base import (
    BaseProvider,
    ProviderCapability,
    ModelInfo,
    ProviderConfig,
)
from app.services.providers.openai import OpenAIProvider, OpenAIConfig
from app.services.providers.registry import provider_registry
from app.core.exception import ProviderException, ProviderErrorCode


class TestOpenAIProviderInterface:
    """
    Test that OpenAIProvider correctly implements BaseProvider interface
    
    **Validates: Requirements 5.1**
    """
    
    def test_openai_provider_is_base_provider_instance(self):
        """OpenAIProvider SHALL be an instance of BaseProvider"""
        provider = OpenAIProvider()
        assert isinstance(provider, BaseProvider)
    
    def test_openai_provider_has_required_class_attributes(self):
        """OpenAIProvider SHALL have name and display_name class attributes"""
        assert OpenAIProvider.name == "openai"
        assert OpenAIProvider.display_name == "OpenAI"
    
    def test_openai_provider_has_non_empty_name(self):
        """OpenAIProvider SHALL have a non-empty name property"""
        provider = OpenAIProvider()
        assert provider.name
        assert isinstance(provider.name, str)
        assert len(provider.name) > 0
    
    def test_openai_provider_has_non_empty_display_name(self):
        """OpenAIProvider SHALL have a non-empty display_name property"""
        provider = OpenAIProvider()
        assert provider.display_name
        assert isinstance(provider.display_name, str)
        assert len(provider.display_name) > 0
    
    def test_openai_provider_has_supported_models(self):
        """OpenAIProvider SHALL have a non-empty supported_models property"""
        provider = OpenAIProvider()
        assert provider.supported_models
        assert isinstance(provider.supported_models, list)
        assert len(provider.supported_models) > 0
        for model in provider.supported_models:
            assert isinstance(model, ModelInfo)
    
    def test_openai_provider_has_config_schema(self):
        """OpenAIProvider SHALL have a non-empty config_schema property"""
        provider = OpenAIProvider()
        assert provider.config_schema
        assert isinstance(provider.config_schema, dict)
        assert "type" in provider.config_schema
        assert "properties" in provider.config_schema


class TestOpenAIProviderModels:
    """
    Test that OpenAIProvider supports all required models
    
    **Validates: Requirements 5.2, 5.6**
    """
    
    def test_openai_provider_supports_gpt4(self):
        """OpenAIProvider SHALL support gpt-4 model"""
        provider = OpenAIProvider()
        assert provider.supports_model("gpt-4")
    
    def test_openai_provider_supports_gpt4_turbo(self):
        """OpenAIProvider SHALL support gpt-4-turbo model"""
        provider = OpenAIProvider()
        assert provider.supports_model("gpt-4-turbo")
    
    def test_openai_provider_supports_gpt4o(self):
        """OpenAIProvider SHALL support gpt-4o model"""
        provider = OpenAIProvider()
        assert provider.supports_model("gpt-4o")
    
    def test_openai_provider_supports_gpt4o_mini(self):
        """OpenAIProvider SHALL support gpt-4o-mini model"""
        provider = OpenAIProvider()
        assert provider.supports_model("gpt-4o-mini")
    
    def test_openai_provider_supports_gpt35_turbo(self):
        """OpenAIProvider SHALL support gpt-3.5-turbo model"""
        provider = OpenAIProvider()
        assert provider.supports_model("gpt-3.5-turbo")
    
    def test_openai_provider_supports_o1(self):
        """OpenAIProvider SHALL support o1 model"""
        provider = OpenAIProvider()
        assert provider.supports_model("o1")
    
    def test_openai_provider_supports_o1_mini(self):
        """OpenAIProvider SHALL support o1-mini model"""
        provider = OpenAIProvider()
        assert provider.supports_model("o1-mini")
    
    def test_openai_provider_has_default_model(self):
        """OpenAIProvider SHALL have a default model"""
        provider = OpenAIProvider()
        default = provider.get_default_model()
        assert default is not None
        assert default.is_default or len(provider.supported_models) > 0
    
    def test_openai_provider_models_have_capabilities(self):
        """Each model SHALL have at least one capability"""
        provider = OpenAIProvider()
        for model in provider.supported_models:
            assert len(model.capabilities) > 0
            assert ProviderCapability.CHAT in model.capabilities
    
    def test_vision_models_have_vision_capability(self):
        """Vision-capable models SHALL have VISION capability"""
        provider = OpenAIProvider()
        vision_models = ["gpt-4-turbo", "gpt-4o", "gpt-4o-mini"]
        for model_id in vision_models:
            model = provider.get_model_info(model_id)
            assert model is not None
            assert ProviderCapability.VISION in model.capabilities
    
    def test_reasoning_models_have_reasoning_capability(self):
        """O1 models SHALL have REASONING capability"""
        provider = OpenAIProvider()
        reasoning_models = ["o1", "o1-mini", "o1-preview"]
        for model_id in reasoning_models:
            model = provider.get_model_info(model_id)
            assert model is not None
            assert ProviderCapability.REASONING in model.capabilities


class TestOpenAIProviderConfig:
    """
    Test OpenAIConfig and configuration handling
    
    **Validates: Requirements 5.3**
    """
    
    def test_openai_config_default_values(self):
        """OpenAIConfig SHALL have correct default values"""
        config = OpenAIConfig()
        assert config.enabled == True
        assert config.api_key == ""
        assert config.base_url == "https://api.openai.com/v1"
        assert config.organization_id == ""
        assert config.timeout == 120
        assert config.max_retries == 3
    
    def test_openai_config_custom_values(self):
        """OpenAIConfig SHALL accept custom values"""
        config = OpenAIConfig(
            enabled=True,
            api_key="sk-test-key",
            base_url="https://custom.openai.com/v1",
            organization_id="org-123",
            proxy_url="http://proxy:8080",
            timeout=60,
            max_retries=5,
        )
        assert config.api_key == "sk-test-key"
        assert config.base_url == "https://custom.openai.com/v1"
        assert config.organization_id == "org-123"
        assert config.proxy_url == "http://proxy:8080"
        assert config.timeout == 60
        assert config.max_retries == 5
    
    def test_openai_config_to_dict_hides_api_key(self):
        """OpenAIConfig.to_dict SHALL hide API key"""
        config = OpenAIConfig(api_key="sk-secret-key")
        config_dict = config.to_dict()
        assert config_dict["api_key"] == "***"
    
    def test_openai_provider_config_schema_has_required_fields(self):
        """OpenAIProvider config_schema SHALL include required fields"""
        provider = OpenAIProvider()
        schema = provider.config_schema
        props = schema["properties"]
        
        assert "enabled" in props
        assert "api_key" in props
        assert "base_url" in props
        assert "organization_id" in props
        assert "proxy_url" in props
        assert "timeout" in props
        assert "max_retries" in props
    
    def test_openai_provider_config_schema_requires_api_key(self):
        """OpenAIProvider config_schema SHALL require api_key"""
        provider = OpenAIProvider()
        schema = provider.config_schema
        assert "required" in schema
        assert "api_key" in schema["required"]


class TestOpenAIProviderEnableDisable:
    """
    Test enable/disable functionality
    """
    
    def test_openai_provider_disabled_without_api_key(self):
        """OpenAIProvider SHALL be disabled without api_key"""
        config = OpenAIConfig(enabled=True, api_key="")
        provider = OpenAIProvider(config)
        assert not provider.is_enabled()
    
    def test_openai_provider_enabled_with_api_key(self):
        """OpenAIProvider SHALL be enabled with api_key"""
        config = OpenAIConfig(enabled=True, api_key="sk-test-key")
        provider = OpenAIProvider(config)
        assert provider.is_enabled()
    
    def test_openai_provider_disabled_when_config_disabled(self):
        """OpenAIProvider SHALL be disabled when config.enabled is False"""
        config = OpenAIConfig(enabled=False, api_key="sk-test-key")
        provider = OpenAIProvider(config)
        assert not provider.is_enabled()
    
    def test_openai_provider_can_be_disabled(self):
        """OpenAIProvider SHALL support disable operation"""
        config = OpenAIConfig(enabled=True, api_key="sk-test-key")
        provider = OpenAIProvider(config)
        assert provider.is_enabled()
        
        provider.disable()
        assert not provider.is_enabled()
    
    def test_openai_provider_can_be_enabled(self):
        """OpenAIProvider SHALL support enable operation"""
        config = OpenAIConfig(enabled=True, api_key="sk-test-key")
        provider = OpenAIProvider(config)
        provider.disable()
        assert not provider.is_enabled()
        
        provider.enable()
        assert provider.is_enabled()


class TestOpenAIProviderListModels:
    """
    Test list_models functionality
    """
    
    def test_list_models_returns_correct_format(self):
        """list_models SHALL return models with provider/model ID format"""
        provider = OpenAIProvider()
        models = provider.list_models()
        
        for model in models:
            assert "id" in model
            assert "/" in model["id"]
            assert model["id"].startswith("openai/")
            assert "provider" in model
            assert model["provider"] == "openai"
            assert "provider_display" in model
            assert model["provider_display"] == "OpenAI"
    
    def test_list_models_includes_all_required_fields(self):
        """list_models SHALL include all required fields"""
        provider = OpenAIProvider()
        models = provider.list_models()
        
        required_fields = ["id", "name", "capabilities", "max_tokens",
                          "context_window", "is_default", "provider", "provider_display"]
        
        for model in models:
            for field in required_fields:
                assert field in model, f"Missing field: {field}"


class TestOpenAIProviderRegistration:
    """
    Test OpenAIProvider registration with ProviderRegistry
    """
    
    def test_openai_provider_can_be_registered(self):
        """OpenAIProvider SHALL be registrable with ProviderRegistry"""
        provider_registry.clear()
        
        provider = OpenAIProvider()
        provider_registry.register(provider)
        
        assert provider_registry.is_registered("openai")
        assert provider_registry.get_provider("openai") is provider
        
        provider_registry.clear()
    
    def test_openai_provider_models_appear_in_registry(self):
        """OpenAIProvider models SHALL appear in registry list_all_models when enabled"""
        provider_registry.clear()
        
        config = OpenAIConfig(enabled=True, api_key="sk-test-key")
        provider = OpenAIProvider(config)
        provider_registry.register(provider)
        
        all_models = provider_registry.list_all_models()
        openai_models = [m for m in all_models if m["provider"] == "openai"]
        
        assert len(openai_models) == len(provider.supported_models)
        
        provider_registry.clear()


class TestOpenAIProviderCapabilities:
    """
    Test capability checking
    """
    
    def test_openai_provider_supports_chat(self):
        """OpenAIProvider SHALL support CHAT capability"""
        provider = OpenAIProvider()
        assert provider.supports_capability(ProviderCapability.CHAT)
    
    def test_openai_provider_supports_streaming(self):
        """OpenAIProvider SHALL support STREAMING capability"""
        provider = OpenAIProvider()
        assert provider.supports_capability(ProviderCapability.STREAMING)
    
    def test_openai_provider_supports_vision(self):
        """OpenAIProvider SHALL support VISION capability"""
        provider = OpenAIProvider()
        assert provider.supports_capability(ProviderCapability.VISION)
    
    def test_openai_provider_supports_reasoning(self):
        """OpenAIProvider SHALL support REASONING capability"""
        provider = OpenAIProvider()
        assert provider.supports_capability(ProviderCapability.REASONING)
    
    def test_openai_provider_does_not_support_image_gen(self):
        """OpenAIProvider SHALL NOT support IMAGE_GEN capability (via chat)"""
        provider = OpenAIProvider()
        assert not provider.supports_capability(ProviderCapability.IMAGE_GEN)


class TestOpenAIProviderChatCompletion:
    """
    Test chat_completion request passthrough
    
    **Validates: Requirements 5.5**
    """
    
    @pytest.mark.asyncio
    async def test_chat_completion_raises_when_disabled(self):
        """chat_completion SHALL raise ProviderException when disabled"""
        config = OpenAIConfig(enabled=False, api_key="")
        provider = OpenAIProvider(config)
        
        with pytest.raises(ProviderException) as exc_info:
            await provider.chat_completion({"model": "gpt-4", "messages": []})
        
        assert exc_info.value.error_code == ProviderErrorCode.PROVIDER_DISABLED.value
        assert exc_info.value.provider == "openai"
    
    @pytest.mark.asyncio
    async def test_chat_completion_non_streaming(self):
        """chat_completion SHALL return dict for non-streaming requests"""
        config = OpenAIConfig(enabled=True, api_key="sk-test-key")
        provider = OpenAIProvider(config)
        
        mock_response = {
            "id": "chatcmpl-123",
            "object": "chat.completion",
            "model": "gpt-4",
            "choices": [{
                "index": 0,
                "message": {"role": "assistant", "content": "Hello!"},
                "finish_reason": "stop"
            }],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}
        }
        
        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client_class.return_value.__aenter__.return_value = mock_client
            
            mock_response_obj = MagicMock()
            mock_response_obj.status_code = 200
            mock_response_obj.json.return_value = mock_response
            mock_client.post.return_value = mock_response_obj
            
            result = await provider.chat_completion(
                {"model": "gpt-4", "messages": [{"role": "user", "content": "Hi"}]},
                stream=False
            )
            
            assert isinstance(result, dict)
            assert result["id"] == "chatcmpl-123"
            assert result["choices"][0]["message"]["content"] == "Hello!"
    
    @pytest.mark.asyncio
    async def test_chat_completion_handles_auth_error(self):
        """chat_completion SHALL handle 401 auth errors"""
        config = OpenAIConfig(enabled=True, api_key="sk-invalid-key")
        provider = OpenAIProvider(config)
        
        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client_class.return_value.__aenter__.return_value = mock_client
            
            mock_response_obj = MagicMock()
            mock_response_obj.status_code = 401
            mock_response_obj.text = "Invalid API key"
            mock_response_obj.headers = {}
            mock_response_obj.json.return_value = {
                "error": {
                    "message": "Invalid API key",
                    "type": "authentication_error",
                    "code": "invalid_api_key"
                }
            }
            mock_client.post.return_value = mock_response_obj
            
            with pytest.raises(ProviderException) as exc_info:
                await provider.chat_completion(
                    {"model": "gpt-4", "messages": []},
                    stream=False
                )
            
            assert exc_info.value.error_code == ProviderErrorCode.AUTH_FAILED.value
    
    @pytest.mark.asyncio
    async def test_chat_completion_handles_rate_limit(self):
        """chat_completion SHALL handle 429 rate limit errors"""
        config = OpenAIConfig(enabled=True, api_key="sk-test-key")
        provider = OpenAIProvider(config)
        
        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client_class.return_value.__aenter__.return_value = mock_client
            
            mock_response_obj = MagicMock()
            mock_response_obj.status_code = 429
            mock_response_obj.text = "Rate limit exceeded"
            mock_response_obj.headers = {"retry-after": "60"}
            mock_response_obj.json.return_value = {
                "error": {
                    "message": "Rate limit exceeded",
                    "type": "rate_limit_error"
                }
            }
            mock_client.post.return_value = mock_response_obj
            
            with pytest.raises(ProviderException) as exc_info:
                await provider.chat_completion(
                    {"model": "gpt-4", "messages": []},
                    stream=False
                )
            
            assert exc_info.value.error_code == ProviderErrorCode.RATE_LIMITED.value
            assert exc_info.value.details.get("retry_after") == 60
    
    @pytest.mark.asyncio
    async def test_chat_completion_handles_timeout(self):
        """chat_completion SHALL handle timeout errors"""
        config = OpenAIConfig(enabled=True, api_key="sk-test-key", timeout=1)
        provider = OpenAIProvider(config)
        
        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client_class.return_value.__aenter__.return_value = mock_client
            mock_client.post.side_effect = httpx.TimeoutException("Connection timed out")
            
            with pytest.raises(ProviderException) as exc_info:
                await provider.chat_completion(
                    {"model": "gpt-4", "messages": []},
                    stream=False
                )
            
            assert exc_info.value.error_code == ProviderErrorCode.TIMEOUT_ERROR.value
    
    @pytest.mark.asyncio
    async def test_chat_completion_handles_network_error(self):
        """chat_completion SHALL handle network errors"""
        config = OpenAIConfig(enabled=True, api_key="sk-test-key")
        provider = OpenAIProvider(config)
        
        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client_class.return_value.__aenter__.return_value = mock_client
            mock_client.post.side_effect = httpx.RequestError("Connection failed")
            
            with pytest.raises(ProviderException) as exc_info:
                await provider.chat_completion(
                    {"model": "gpt-4", "messages": []},
                    stream=False
                )
            
            assert exc_info.value.error_code == ProviderErrorCode.NETWORK_ERROR.value


class TestOpenAIProviderValidateToken:
    """
    Test validate_token functionality
    """
    
    @pytest.mark.asyncio
    async def test_validate_token_returns_true_for_valid_key(self):
        """validate_token SHALL return True for valid API key"""
        provider = OpenAIProvider()
        
        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client_class.return_value.__aenter__.return_value = mock_client
            
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_client.get.return_value = mock_response
            
            result = await provider.validate_token("sk-valid-key")
            assert result is True
    
    @pytest.mark.asyncio
    async def test_validate_token_returns_false_for_invalid_key(self):
        """validate_token SHALL return False for invalid API key"""
        provider = OpenAIProvider()
        
        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client_class.return_value.__aenter__.return_value = mock_client
            
            mock_response = MagicMock()
            mock_response.status_code = 401
            mock_client.get.return_value = mock_response
            
            result = await provider.validate_token("sk-invalid-key")
            assert result is False
    
    @pytest.mark.asyncio
    async def test_validate_token_returns_false_on_error(self):
        """validate_token SHALL return False on network error"""
        provider = OpenAIProvider()
        
        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client_class.return_value.__aenter__.return_value = mock_client
            mock_client.get.side_effect = Exception("Network error")
            
            result = await provider.validate_token("sk-test-key")
            assert result is False


class TestOpenAIProviderHeaders:
    """
    Test request header generation
    """
    
    def test_get_headers_includes_authorization(self):
        """_get_headers SHALL include Authorization header"""
        config = OpenAIConfig(api_key="sk-test-key")
        provider = OpenAIProvider(config)
        
        headers = provider._get_headers()
        assert "Authorization" in headers
        assert headers["Authorization"] == "Bearer sk-test-key"
    
    def test_get_headers_includes_content_type(self):
        """_get_headers SHALL include Content-Type header"""
        config = OpenAIConfig(api_key="sk-test-key")
        provider = OpenAIProvider(config)
        
        headers = provider._get_headers()
        assert "Content-Type" in headers
        assert headers["Content-Type"] == "application/json"
    
    def test_get_headers_includes_organization_when_set(self):
        """_get_headers SHALL include OpenAI-Organization when set"""
        config = OpenAIConfig(api_key="sk-test-key", organization_id="org-123")
        provider = OpenAIProvider(config)
        
        headers = provider._get_headers()
        assert "OpenAI-Organization" in headers
        assert headers["OpenAI-Organization"] == "org-123"
    
    def test_get_headers_excludes_organization_when_empty(self):
        """_get_headers SHALL NOT include OpenAI-Organization when empty"""
        config = OpenAIConfig(api_key="sk-test-key", organization_id="")
        provider = OpenAIProvider(config)
        
        headers = provider._get_headers()
        assert "OpenAI-Organization" not in headers


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
