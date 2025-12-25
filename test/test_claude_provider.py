# test/test_claude_provider.py
"""
Unit Tests for Claude Provider

Tests that the ClaudeProvider correctly implements the BaseProvider interface
and handles request/response format transformations.

**Validates: Requirements 6.1, 6.2, 6.3, 6.4, 6.5, 6.6**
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
from app.services.providers.claude import ClaudeProvider, ClaudeConfig
from app.services.providers.registry import provider_registry
from app.core.exception import ProviderException, ProviderErrorCode


class TestClaudeProviderInterface:
    """
    Test that ClaudeProvider correctly implements BaseProvider interface
    
    **Validates: Requirements 6.1**
    """
    
    def test_claude_provider_is_base_provider_instance(self):
        """ClaudeProvider SHALL be an instance of BaseProvider"""
        provider = ClaudeProvider()
        assert isinstance(provider, BaseProvider)
    
    def test_claude_provider_has_required_class_attributes(self):
        """ClaudeProvider SHALL have name and display_name class attributes"""
        assert ClaudeProvider.name == "claude"
        assert ClaudeProvider.display_name == "Claude (Anthropic)"
    
    def test_claude_provider_has_non_empty_name(self):
        """ClaudeProvider SHALL have a non-empty name property"""
        provider = ClaudeProvider()
        assert provider.name
        assert isinstance(provider.name, str)
        assert len(provider.name) > 0
    
    def test_claude_provider_has_non_empty_display_name(self):
        """ClaudeProvider SHALL have a non-empty display_name property"""
        provider = ClaudeProvider()
        assert provider.display_name
        assert isinstance(provider.display_name, str)
        assert len(provider.display_name) > 0
    
    def test_claude_provider_has_supported_models(self):
        """ClaudeProvider SHALL have a non-empty supported_models property"""
        provider = ClaudeProvider()
        assert provider.supported_models
        assert isinstance(provider.supported_models, list)
        assert len(provider.supported_models) > 0
        for model in provider.supported_models:
            assert isinstance(model, ModelInfo)
    
    def test_claude_provider_has_config_schema(self):
        """ClaudeProvider SHALL have a non-empty config_schema property"""
        provider = ClaudeProvider()
        assert provider.config_schema
        assert isinstance(provider.config_schema, dict)
        assert "type" in provider.config_schema
        assert "properties" in provider.config_schema


class TestClaudeProviderModels:
    """
    Test that ClaudeProvider supports all required models
    
    **Validates: Requirements 6.2**
    """
    
    def test_claude_provider_supports_claude_3_opus(self):
        """ClaudeProvider SHALL support claude-3-opus model"""
        provider = ClaudeProvider()
        assert provider.supports_model("claude-3-opus-20240229")
    
    def test_claude_provider_supports_claude_3_sonnet(self):
        """ClaudeProvider SHALL support claude-3-sonnet model"""
        provider = ClaudeProvider()
        assert provider.supports_model("claude-3-sonnet-20240229")
    
    def test_claude_provider_supports_claude_3_haiku(self):
        """ClaudeProvider SHALL support claude-3-haiku model"""
        provider = ClaudeProvider()
        assert provider.supports_model("claude-3-haiku-20240307")
    
    def test_claude_provider_supports_claude_35_sonnet(self):
        """ClaudeProvider SHALL support claude-3.5-sonnet model"""
        provider = ClaudeProvider()
        assert provider.supports_model("claude-3-5-sonnet-20241022")
    
    def test_claude_provider_has_default_model(self):
        """ClaudeProvider SHALL have a default model"""
        provider = ClaudeProvider()
        default = provider.get_default_model()
        assert default is not None
        assert default.is_default or len(provider.supported_models) > 0
    
    def test_claude_provider_models_have_capabilities(self):
        """Each model SHALL have at least one capability"""
        provider = ClaudeProvider()
        for model in provider.supported_models:
            assert len(model.capabilities) > 0
            assert ProviderCapability.CHAT in model.capabilities
    
    def test_all_models_have_vision_capability(self):
        """All Claude 3 models SHALL have VISION capability"""
        provider = ClaudeProvider()
        for model in provider.supported_models:
            assert ProviderCapability.VISION in model.capabilities


class TestClaudeProviderConfig:
    """
    Test ClaudeConfig and configuration handling
    
    **Validates: Requirements 6.5**
    """
    
    def test_claude_config_default_values(self):
        """ClaudeConfig SHALL have correct default values"""
        config = ClaudeConfig()
        assert config.enabled == True
        assert config.api_key == ""
        assert config.base_url == "https://api.anthropic.com"
        assert config.anthropic_version == "2023-06-01"
        assert config.max_tokens == 4096
        assert config.timeout == 120
        assert config.max_retries == 3
    
    def test_claude_config_custom_values(self):
        """ClaudeConfig SHALL accept custom values"""
        config = ClaudeConfig(
            enabled=True,
            api_key="sk-ant-test-key",
            base_url="https://custom.anthropic.com",
            anthropic_version="2024-01-01",
            max_tokens=8192,
            proxy_url="http://proxy:8080",
            timeout=60,
            max_retries=5,
        )
        assert config.api_key == "sk-ant-test-key"
        assert config.base_url == "https://custom.anthropic.com"
        assert config.anthropic_version == "2024-01-01"
        assert config.max_tokens == 8192
        assert config.proxy_url == "http://proxy:8080"
        assert config.timeout == 60
        assert config.max_retries == 5
    
    def test_claude_config_to_dict_hides_api_key(self):
        """ClaudeConfig.to_dict SHALL hide API key"""
        config = ClaudeConfig(api_key="sk-ant-secret-key")
        config_dict = config.to_dict()
        assert config_dict["api_key"] == "***"
    
    def test_claude_provider_config_schema_has_required_fields(self):
        """ClaudeProvider config_schema SHALL include required fields"""
        provider = ClaudeProvider()
        schema = provider.config_schema
        props = schema["properties"]
        
        assert "enabled" in props
        assert "api_key" in props
        assert "base_url" in props
        assert "max_tokens" in props
        assert "proxy_url" in props
        assert "timeout" in props
        assert "max_retries" in props
    
    def test_claude_provider_config_schema_requires_api_key(self):
        """ClaudeProvider config_schema SHALL require api_key"""
        provider = ClaudeProvider()
        schema = provider.config_schema
        assert "required" in schema
        assert "api_key" in schema["required"]


class TestClaudeProviderEnableDisable:
    """
    Test enable/disable functionality
    """
    
    def test_claude_provider_disabled_without_api_key(self):
        """ClaudeProvider SHALL be disabled without api_key"""
        config = ClaudeConfig(enabled=True, api_key="")
        provider = ClaudeProvider(config)
        assert not provider.is_enabled()
    
    def test_claude_provider_enabled_with_api_key(self):
        """ClaudeProvider SHALL be enabled with api_key"""
        config = ClaudeConfig(enabled=True, api_key="sk-ant-test-key")
        provider = ClaudeProvider(config)
        assert provider.is_enabled()
    
    def test_claude_provider_disabled_when_config_disabled(self):
        """ClaudeProvider SHALL be disabled when config.enabled is False"""
        config = ClaudeConfig(enabled=False, api_key="sk-ant-test-key")
        provider = ClaudeProvider(config)
        assert not provider.is_enabled()


class TestClaudeProviderRequestTransformation:
    """
    Test OpenAI → Anthropic request transformation
    
    **Validates: Requirements 6.3**
    """
    
    def test_transform_simple_request(self):
        """_transform_request SHALL convert simple OpenAI request to Anthropic format"""
        provider = ClaudeProvider()
        
        openai_request = {
            "model": "claude-3-5-sonnet-20241022",
            "messages": [
                {"role": "user", "content": "Hello, Claude!"}
            ],
            "max_tokens": 1000
        }
        
        anthropic_request = provider._transform_request(openai_request)
        
        assert anthropic_request["model"] == "claude-3-5-sonnet-20241022"
        assert anthropic_request["max_tokens"] == 1000
        assert len(anthropic_request["messages"]) == 1
        assert anthropic_request["messages"][0]["role"] == "user"
        assert anthropic_request["messages"][0]["content"] == "Hello, Claude!"
    
    def test_transform_request_with_system_message(self):
        """_transform_request SHALL extract system message to separate field"""
        provider = ClaudeProvider()
        
        openai_request = {
            "model": "claude-3-5-sonnet-20241022",
            "messages": [
                {"role": "system", "content": "You are a helpful assistant."},
                {"role": "user", "content": "Hello!"}
            ]
        }
        
        anthropic_request = provider._transform_request(openai_request)
        
        assert "system" in anthropic_request
        assert anthropic_request["system"] == "You are a helpful assistant."
        assert len(anthropic_request["messages"]) == 1
        assert anthropic_request["messages"][0]["role"] == "user"
    
    def test_transform_request_with_assistant_message(self):
        """_transform_request SHALL convert assistant role correctly"""
        provider = ClaudeProvider()
        
        openai_request = {
            "model": "claude-3-5-sonnet-20241022",
            "messages": [
                {"role": "user", "content": "Hello!"},
                {"role": "assistant", "content": "Hi there!"},
                {"role": "user", "content": "How are you?"}
            ]
        }
        
        anthropic_request = provider._transform_request(openai_request)
        
        assert len(anthropic_request["messages"]) == 3
        assert anthropic_request["messages"][0]["role"] == "user"
        assert anthropic_request["messages"][1]["role"] == "assistant"
        assert anthropic_request["messages"][2]["role"] == "user"
    
    def test_transform_request_with_temperature(self):
        """_transform_request SHALL pass through temperature parameter"""
        provider = ClaudeProvider()
        
        openai_request = {
            "model": "claude-3-5-sonnet-20241022",
            "messages": [{"role": "user", "content": "Hello!"}],
            "temperature": 0.7
        }
        
        anthropic_request = provider._transform_request(openai_request)
        
        assert anthropic_request["temperature"] == 0.7
    
    def test_transform_request_with_stop_sequences(self):
        """_transform_request SHALL convert stop to stop_sequences"""
        provider = ClaudeProvider()
        
        # Test with string stop
        openai_request = {
            "model": "claude-3-5-sonnet-20241022",
            "messages": [{"role": "user", "content": "Hello!"}],
            "stop": "END"
        }
        
        anthropic_request = provider._transform_request(openai_request)
        assert anthropic_request["stop_sequences"] == ["END"]
        
        # Test with list stop
        openai_request["stop"] = ["END", "STOP"]
        anthropic_request = provider._transform_request(openai_request)
        assert anthropic_request["stop_sequences"] == ["END", "STOP"]
    
    def test_transform_request_uses_default_max_tokens(self):
        """_transform_request SHALL use config default max_tokens if not specified"""
        config = ClaudeConfig(max_tokens=8192)
        provider = ClaudeProvider(config)
        
        openai_request = {
            "model": "claude-3-5-sonnet-20241022",
            "messages": [{"role": "user", "content": "Hello!"}]
        }
        
        anthropic_request = provider._transform_request(openai_request)
        
        assert anthropic_request["max_tokens"] == 8192


class TestClaudeProviderContentTransformation:
    """
    Test content format transformation for vision
    
    **Validates: Requirements 6.3**
    """
    
    def test_transform_text_content(self):
        """_transform_content SHALL pass through string content"""
        provider = ClaudeProvider()
        
        result = provider._transform_content("Hello, world!")
        assert result == "Hello, world!"
    
    def test_transform_multipart_text_content(self):
        """_transform_content SHALL convert multipart text content"""
        provider = ClaudeProvider()
        
        content = [
            {"type": "text", "text": "What is in this image?"}
        ]
        
        result = provider._transform_content(content)
        
        assert isinstance(result, list)
        assert len(result) == 1
        assert result[0]["type"] == "text"
        assert result[0]["text"] == "What is in this image?"
    
    def test_transform_image_url_content(self):
        """_transform_content SHALL convert image URL to Anthropic format"""
        provider = ClaudeProvider()
        
        content = [
            {"type": "text", "text": "What is this?"},
            {"type": "image_url", "image_url": {"url": "https://example.com/image.jpg"}}
        ]
        
        result = provider._transform_content(content)
        
        assert len(result) == 2
        assert result[0]["type"] == "text"
        assert result[1]["type"] == "image"
        assert result[1]["source"]["type"] == "url"
        assert result[1]["source"]["url"] == "https://example.com/image.jpg"
    
    def test_transform_base64_image_content(self):
        """_transform_content SHALL convert base64 image to Anthropic format"""
        provider = ClaudeProvider()
        
        content = [
            {"type": "text", "text": "What is this?"},
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,/9j/4AAQSkZJRg=="}}
        ]
        
        result = provider._transform_content(content)
        
        assert len(result) == 2
        assert result[1]["type"] == "image"
        assert result[1]["source"]["type"] == "base64"
        assert result[1]["source"]["media_type"] == "image/jpeg"
        assert result[1]["source"]["data"] == "/9j/4AAQSkZJRg=="
    
    def test_parse_data_url(self):
        """_parse_data_url SHALL correctly parse data URLs"""
        provider = ClaudeProvider()
        
        # Test JPEG
        media_type, data = provider._parse_data_url("data:image/jpeg;base64,/9j/4AAQ")
        assert media_type == "image/jpeg"
        assert data == "/9j/4AAQ"
        
        # Test PNG
        media_type, data = provider._parse_data_url("data:image/png;base64,iVBORw0KGgo")
        assert media_type == "image/png"
        assert data == "iVBORw0KGgo"


class TestClaudeProviderResponseTransformation:
    """
    Test Anthropic → OpenAI response transformation
    
    **Validates: Requirements 6.4**
    """
    
    def test_transform_simple_response(self):
        """_transform_response SHALL convert Anthropic response to OpenAI format"""
        provider = ClaudeProvider()
        
        anthropic_response = {
            "id": "msg_123",
            "type": "message",
            "role": "assistant",
            "model": "claude-3-5-sonnet-20241022",
            "content": [
                {"type": "text", "text": "Hello! How can I help you?"}
            ],
            "stop_reason": "end_turn",
            "usage": {
                "input_tokens": 10,
                "output_tokens": 8
            }
        }
        
        openai_response = provider._transform_response(anthropic_response)
        
        assert openai_response["object"] == "chat.completion"
        assert openai_response["model"] == "claude-3-5-sonnet-20241022"
        assert len(openai_response["choices"]) == 1
        assert openai_response["choices"][0]["message"]["role"] == "assistant"
        assert openai_response["choices"][0]["message"]["content"] == "Hello! How can I help you?"
        assert openai_response["choices"][0]["finish_reason"] == "stop"
        assert openai_response["usage"]["prompt_tokens"] == 10
        assert openai_response["usage"]["completion_tokens"] == 8
        assert openai_response["usage"]["total_tokens"] == 18
    
    def test_transform_response_with_thinking(self):
        """_transform_response SHALL format thinking content
        
        **Validates: Requirements 6.6**
        """
        provider = ClaudeProvider()
        
        anthropic_response = {
            "id": "msg_123",
            "model": "claude-3-5-sonnet-20241022",
            "content": [
                {"type": "thinking", "thinking": "Let me think about this..."},
                {"type": "text", "text": "The answer is 42."}
            ],
            "stop_reason": "end_turn",
            "usage": {"input_tokens": 10, "output_tokens": 20}
        }
        
        openai_response = provider._transform_response(anthropic_response)
        
        content = openai_response["choices"][0]["message"]["content"]
        assert "<thinking>" in content
        assert "Let me think about this..." in content
        assert "</thinking>" in content
        assert "The answer is 42." in content
    
    def test_transform_response_stop_reasons(self):
        """_transform_response SHALL map stop_reason to finish_reason correctly"""
        provider = ClaudeProvider()
        
        test_cases = [
            ("end_turn", "stop"),
            ("stop_sequence", "stop"),
            ("max_tokens", "length"),
            ("tool_use", "tool_calls"),
        ]
        
        for stop_reason, expected_finish_reason in test_cases:
            anthropic_response = {
                "id": "msg_123",
                "model": "claude-3-5-sonnet-20241022",
                "content": [{"type": "text", "text": "Test"}],
                "stop_reason": stop_reason,
                "usage": {"input_tokens": 1, "output_tokens": 1}
            }
            
            openai_response = provider._transform_response(anthropic_response)
            assert openai_response["choices"][0]["finish_reason"] == expected_finish_reason


class TestClaudeProviderChatCompletion:
    """
    Test chat_completion functionality
    
    **Validates: Requirements 6.3, 6.4**
    """
    
    @pytest.mark.asyncio
    async def test_chat_completion_raises_when_disabled(self):
        """chat_completion SHALL raise ProviderException when disabled"""
        config = ClaudeConfig(enabled=False, api_key="")
        provider = ClaudeProvider(config)
        
        with pytest.raises(ProviderException) as exc_info:
            await provider.chat_completion({"model": "claude-3-5-sonnet-20241022", "messages": []})
        
        assert exc_info.value.error_code == ProviderErrorCode.PROVIDER_DISABLED.value
        assert exc_info.value.provider == "claude"
    
    @pytest.mark.asyncio
    async def test_chat_completion_non_streaming(self):
        """chat_completion SHALL return transformed dict for non-streaming requests"""
        config = ClaudeConfig(enabled=True, api_key="sk-ant-test-key")
        provider = ClaudeProvider(config)
        
        mock_anthropic_response = {
            "id": "msg_123",
            "type": "message",
            "role": "assistant",
            "model": "claude-3-5-sonnet-20241022",
            "content": [{"type": "text", "text": "Hello!"}],
            "stop_reason": "end_turn",
            "usage": {"input_tokens": 10, "output_tokens": 5}
        }
        
        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client_class.return_value.__aenter__.return_value = mock_client
            
            mock_response_obj = MagicMock()
            mock_response_obj.status_code = 200
            mock_response_obj.json.return_value = mock_anthropic_response
            mock_client.post.return_value = mock_response_obj
            
            result = await provider.chat_completion(
                {"model": "claude-3-5-sonnet-20241022", "messages": [{"role": "user", "content": "Hi"}]},
                stream=False
            )
            
            assert isinstance(result, dict)
            assert result["object"] == "chat.completion"
            assert result["choices"][0]["message"]["content"] == "Hello!"
    
    @pytest.mark.asyncio
    async def test_chat_completion_handles_auth_error(self):
        """chat_completion SHALL handle 401 auth errors"""
        config = ClaudeConfig(enabled=True, api_key="sk-ant-invalid-key")
        provider = ClaudeProvider(config)
        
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
                    "type": "authentication_error"
                }
            }
            mock_client.post.return_value = mock_response_obj
            
            with pytest.raises(ProviderException) as exc_info:
                await provider.chat_completion(
                    {"model": "claude-3-5-sonnet-20241022", "messages": []},
                    stream=False
                )
            
            assert exc_info.value.error_code == ProviderErrorCode.AUTH_FAILED.value
    
    @pytest.mark.asyncio
    async def test_chat_completion_handles_rate_limit(self):
        """chat_completion SHALL handle 429 rate limit errors"""
        config = ClaudeConfig(enabled=True, api_key="sk-ant-test-key")
        provider = ClaudeProvider(config)
        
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
                    {"model": "claude-3-5-sonnet-20241022", "messages": []},
                    stream=False
                )
            
            assert exc_info.value.error_code == ProviderErrorCode.RATE_LIMITED.value
            assert exc_info.value.details.get("retry_after") == 60
    
    @pytest.mark.asyncio
    async def test_chat_completion_handles_timeout(self):
        """chat_completion SHALL handle timeout errors"""
        config = ClaudeConfig(enabled=True, api_key="sk-ant-test-key", timeout=1)
        provider = ClaudeProvider(config)
        
        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client_class.return_value.__aenter__.return_value = mock_client
            mock_client.post.side_effect = httpx.TimeoutException("Connection timed out")
            
            with pytest.raises(ProviderException) as exc_info:
                await provider.chat_completion(
                    {"model": "claude-3-5-sonnet-20241022", "messages": []},
                    stream=False
                )
            
            assert exc_info.value.error_code == ProviderErrorCode.TIMEOUT_ERROR.value
    
    @pytest.mark.asyncio
    async def test_chat_completion_handles_network_error(self):
        """chat_completion SHALL handle network errors"""
        config = ClaudeConfig(enabled=True, api_key="sk-ant-test-key")
        provider = ClaudeProvider(config)
        
        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client_class.return_value.__aenter__.return_value = mock_client
            mock_client.post.side_effect = httpx.RequestError("Connection failed")
            
            with pytest.raises(ProviderException) as exc_info:
                await provider.chat_completion(
                    {"model": "claude-3-5-sonnet-20241022", "messages": []},
                    stream=False
                )
            
            assert exc_info.value.error_code == ProviderErrorCode.NETWORK_ERROR.value


class TestClaudeProviderCapabilities:
    """
    Test capability checking
    """
    
    def test_claude_provider_supports_chat(self):
        """ClaudeProvider SHALL support CHAT capability"""
        provider = ClaudeProvider()
        assert provider.supports_capability(ProviderCapability.CHAT)
    
    def test_claude_provider_supports_streaming(self):
        """ClaudeProvider SHALL support STREAMING capability"""
        provider = ClaudeProvider()
        assert provider.supports_capability(ProviderCapability.STREAMING)
    
    def test_claude_provider_supports_vision(self):
        """ClaudeProvider SHALL support VISION capability"""
        provider = ClaudeProvider()
        assert provider.supports_capability(ProviderCapability.VISION)
    
    def test_claude_provider_does_not_support_image_gen(self):
        """ClaudeProvider SHALL NOT support IMAGE_GEN capability"""
        provider = ClaudeProvider()
        assert not provider.supports_capability(ProviderCapability.IMAGE_GEN)


class TestClaudeProviderListModels:
    """
    Test list_models functionality
    """
    
    def test_list_models_returns_correct_format(self):
        """list_models SHALL return models with provider/model ID format"""
        provider = ClaudeProvider()
        models = provider.list_models()
        
        for model in models:
            assert "id" in model
            assert "/" in model["id"]
            assert model["id"].startswith("claude/")
            assert "provider" in model
            assert model["provider"] == "claude"
            assert "provider_display" in model
            assert model["provider_display"] == "Claude (Anthropic)"
    
    def test_list_models_includes_all_required_fields(self):
        """list_models SHALL include all required fields"""
        provider = ClaudeProvider()
        models = provider.list_models()
        
        required_fields = ["id", "name", "capabilities", "max_tokens",
                          "context_window", "is_default", "provider", "provider_display"]
        
        for model in models:
            for field in required_fields:
                assert field in model, f"Missing field: {field}"


class TestClaudeProviderRegistration:
    """
    Test ClaudeProvider registration with ProviderRegistry
    """
    
    def test_claude_provider_can_be_registered(self):
        """ClaudeProvider SHALL be registrable with ProviderRegistry"""
        provider_registry.clear()
        
        provider = ClaudeProvider()
        provider_registry.register(provider)
        
        assert provider_registry.is_registered("claude")
        assert provider_registry.get_provider("claude") is provider
        
        provider_registry.clear()
    
    def test_claude_provider_models_appear_in_registry(self):
        """ClaudeProvider models SHALL appear in registry list_all_models when enabled"""
        provider_registry.clear()
        
        config = ClaudeConfig(enabled=True, api_key="sk-ant-test-key")
        provider = ClaudeProvider(config)
        provider_registry.register(provider)
        
        all_models = provider_registry.list_all_models()
        claude_models = [m for m in all_models if m["provider"] == "claude"]
        
        assert len(claude_models) == len(provider.supported_models)
        
        provider_registry.clear()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
