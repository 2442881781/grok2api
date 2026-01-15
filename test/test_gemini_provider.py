# test/test_gemini_provider.py
"""
Unit Tests for Gemini Provider

Tests that the GeminiProvider correctly implements the BaseProvider interface
and handles request/response format transformations.

**Validates: Requirements 7.1, 7.2, 7.3, 7.4, 7.5, 7.6**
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
from app.services.providers.gemini import GeminiProvider, GeminiConfig
from app.services.providers.registry import provider_registry
from app.core.exception import ProviderException, ProviderErrorCode


class TestGeminiProviderInterface:
    """
    Test that GeminiProvider correctly implements BaseProvider interface
    
    **Validates: Requirements 7.1**
    """
    
    def test_gemini_provider_is_base_provider_instance(self):
        """GeminiProvider SHALL be an instance of BaseProvider"""
        provider = GeminiProvider()
        assert isinstance(provider, BaseProvider)
    
    def test_gemini_provider_has_required_class_attributes(self):
        """GeminiProvider SHALL have name and display_name class attributes"""
        assert GeminiProvider.name == "gemini"
        assert GeminiProvider.display_name == "Gemini (Google)"
    
    def test_gemini_provider_has_non_empty_name(self):
        """GeminiProvider SHALL have a non-empty name property"""
        provider = GeminiProvider()
        assert provider.name
        assert isinstance(provider.name, str)
        assert len(provider.name) > 0
    
    def test_gemini_provider_has_non_empty_display_name(self):
        """GeminiProvider SHALL have a non-empty display_name property"""
        provider = GeminiProvider()
        assert provider.display_name
        assert isinstance(provider.display_name, str)
        assert len(provider.display_name) > 0
    
    def test_gemini_provider_has_supported_models(self):
        """GeminiProvider SHALL have a non-empty supported_models property"""
        provider = GeminiProvider()
        assert provider.supported_models
        assert isinstance(provider.supported_models, list)
        assert len(provider.supported_models) > 0
        for model in provider.supported_models:
            assert isinstance(model, ModelInfo)
    
    def test_gemini_provider_has_config_schema(self):
        """GeminiProvider SHALL have a non-empty config_schema property"""
        provider = GeminiProvider()
        assert provider.config_schema
        assert isinstance(provider.config_schema, dict)
        assert "type" in provider.config_schema
        assert "properties" in provider.config_schema


class TestGeminiProviderModels:
    """
    Test that GeminiProvider supports all required models
    
    **Validates: Requirements 7.2**
    """
    
    def test_gemini_provider_supports_gemini_pro(self):
        """GeminiProvider SHALL support gemini-pro model"""
        provider = GeminiProvider()
        assert provider.supports_model("gemini-pro")
    
    def test_gemini_provider_supports_gemini_pro_vision(self):
        """GeminiProvider SHALL support gemini-pro-vision model"""
        provider = GeminiProvider()
        assert provider.supports_model("gemini-pro-vision")
    
    def test_gemini_provider_supports_gemini_15_pro(self):
        """GeminiProvider SHALL support gemini-1.5-pro model"""
        provider = GeminiProvider()
        assert provider.supports_model("gemini-1.5-pro")
    
    def test_gemini_provider_supports_gemini_15_flash(self):
        """GeminiProvider SHALL support gemini-1.5-flash model"""
        provider = GeminiProvider()
        assert provider.supports_model("gemini-1.5-flash")
    
    def test_gemini_provider_has_default_model(self):
        """GeminiProvider SHALL have a default model"""
        provider = GeminiProvider()
        default = provider.get_default_model()
        assert default is not None
        assert default.is_default or len(provider.supported_models) > 0
    
    def test_gemini_provider_models_have_capabilities(self):
        """Each model SHALL have at least one capability"""
        provider = GeminiProvider()
        for model in provider.supported_models:
            assert len(model.capabilities) > 0
            assert ProviderCapability.CHAT in model.capabilities
    
    def test_vision_models_have_vision_capability(self):
        """Vision models SHALL have VISION capability"""
        provider = GeminiProvider()
        vision_models = ["gemini-pro-vision", "gemini-1.5-pro", "gemini-1.5-flash"]
        for model_id in vision_models:
            model = provider.get_model_info(model_id)
            if model:
                assert ProviderCapability.VISION in model.capabilities


class TestGeminiProviderConfig:
    """
    Test GeminiConfig and configuration handling
    
    **Validates: Requirements 7.5**
    """
    
    def test_gemini_config_default_values(self):
        """GeminiConfig SHALL have correct default values"""
        config = GeminiConfig()
        assert config.enabled == True
        assert config.api_key == ""
        assert config.base_url == "https://generativelanguage.googleapis.com/v1beta"
        assert config.project_id == ""
        assert config.location == "us-central1"
        assert config.safety_settings_enabled == True
        assert config.block_threshold == "BLOCK_MEDIUM_AND_ABOVE"
        assert config.timeout == 120
        assert config.max_retries == 3
    
    def test_gemini_config_custom_values(self):
        """GeminiConfig SHALL accept custom values"""
        config = GeminiConfig(
            enabled=True,
            api_key="test-api-key",
            base_url="https://custom.googleapis.com/v1beta",
            project_id="my-project",
            location="europe-west1",
            safety_settings_enabled=False,
            block_threshold="BLOCK_NONE",
            proxy_url="http://proxy:8080",
            timeout=60,
            max_retries=5,
        )
        assert config.api_key == "test-api-key"
        assert config.base_url == "https://custom.googleapis.com/v1beta"
        assert config.project_id == "my-project"
        assert config.location == "europe-west1"
        assert config.safety_settings_enabled == False
        assert config.block_threshold == "BLOCK_NONE"
        assert config.proxy_url == "http://proxy:8080"
        assert config.timeout == 60
        assert config.max_retries == 5
    
    def test_gemini_config_to_dict_hides_api_key(self):
        """GeminiConfig.to_dict SHALL hide API key"""
        config = GeminiConfig(api_key="secret-api-key")
        config_dict = config.to_dict()
        assert config_dict["api_key"] == "***"
    
    def test_gemini_provider_config_schema_has_required_fields(self):
        """GeminiProvider config_schema SHALL include required fields"""
        provider = GeminiProvider()
        schema = provider.config_schema
        props = schema["properties"]
        
        assert "enabled" in props
        assert "api_key" in props
        assert "base_url" in props
        assert "project_id" in props
        assert "location" in props
        assert "safety_settings_enabled" in props
        assert "block_threshold" in props
        assert "proxy_url" in props
        assert "timeout" in props
        assert "max_retries" in props
    
    def test_gemini_provider_config_schema_requires_api_key(self):
        """GeminiProvider config_schema SHALL require api_key"""
        provider = GeminiProvider()
        schema = provider.config_schema
        assert "required" in schema
        assert "api_key" in schema["required"]


class TestGeminiProviderEnableDisable:
    """
    Test enable/disable functionality
    
    Note: GeminiProvider now supports two authentication modes:
    1. API Key mode: requires api_key
    2. OAuth mode: uses OAuth credentials from credential manager
    
    When enabled=True and no api_key, the provider is still enabled
    for OAuth mode. The actual credential check happens at request time.
    """
    
    def test_gemini_provider_enabled_without_api_key_for_oauth(self):
        """GeminiProvider SHALL be enabled without api_key (for OAuth mode)"""
        config = GeminiConfig(enabled=True, api_key="")
        provider = GeminiProvider(config)
        # Provider is enabled for OAuth mode even without api_key
        assert provider.is_enabled()
    
    def test_gemini_provider_enabled_with_api_key(self):
        """GeminiProvider SHALL be enabled with api_key"""
        config = GeminiConfig(enabled=True, api_key="test-api-key")
        provider = GeminiProvider(config)
        assert provider.is_enabled()
    
    def test_gemini_provider_disabled_when_config_disabled(self):
        """GeminiProvider SHALL be disabled when config.enabled is False"""
        config = GeminiConfig(enabled=False, api_key="test-api-key")
        provider = GeminiProvider(config)
        assert not provider.is_enabled()
    
    def test_gemini_provider_disabled_when_config_disabled_no_api_key(self):
        """GeminiProvider SHALL be disabled when config.enabled is False even without api_key"""
        config = GeminiConfig(enabled=False, api_key="")
        provider = GeminiProvider(config)
        assert not provider.is_enabled()


class TestGeminiProviderRequestTransformation:
    """
    Test OpenAI → Gemini request transformation
    
    **Validates: Requirements 7.3**
    """
    
    def test_transform_simple_request(self):
        """_transform_request SHALL convert simple OpenAI request to Gemini format"""
        provider = GeminiProvider()
        
        openai_request = {
            "model": "gemini-1.5-pro",
            "messages": [
                {"role": "user", "content": "Hello, Gemini!"}
            ],
            "max_tokens": 1000
        }
        
        gemini_request = provider._transform_request(openai_request)
        
        assert "contents" in gemini_request
        assert len(gemini_request["contents"]) == 1
        assert gemini_request["contents"][0]["role"] == "user"
        assert gemini_request["contents"][0]["parts"][0]["text"] == "Hello, Gemini!"
        assert gemini_request["generationConfig"]["maxOutputTokens"] == 1000
    
    def test_transform_request_with_system_message(self):
        """_transform_request SHALL extract system message to systemInstruction"""
        provider = GeminiProvider()
        
        openai_request = {
            "model": "gemini-1.5-pro",
            "messages": [
                {"role": "system", "content": "You are a helpful assistant."},
                {"role": "user", "content": "Hello!"}
            ]
        }
        
        gemini_request = provider._transform_request(openai_request)
        
        assert "systemInstruction" in gemini_request
        assert gemini_request["systemInstruction"]["parts"][0]["text"] == "You are a helpful assistant."
        assert len(gemini_request["contents"]) == 1
        assert gemini_request["contents"][0]["role"] == "user"
    
    def test_transform_request_with_assistant_message(self):
        """_transform_request SHALL convert assistant role to model"""
        provider = GeminiProvider()
        
        openai_request = {
            "model": "gemini-1.5-pro",
            "messages": [
                {"role": "user", "content": "Hello!"},
                {"role": "assistant", "content": "Hi there!"},
                {"role": "user", "content": "How are you?"}
            ]
        }
        
        gemini_request = provider._transform_request(openai_request)
        
        assert len(gemini_request["contents"]) == 3
        assert gemini_request["contents"][0]["role"] == "user"
        assert gemini_request["contents"][1]["role"] == "model"
        assert gemini_request["contents"][2]["role"] == "user"
    
    def test_transform_request_with_temperature(self):
        """_transform_request SHALL pass through temperature parameter"""
        provider = GeminiProvider()
        
        openai_request = {
            "model": "gemini-1.5-pro",
            "messages": [{"role": "user", "content": "Hello!"}],
            "temperature": 0.7
        }
        
        gemini_request = provider._transform_request(openai_request)
        
        assert gemini_request["generationConfig"]["temperature"] == 0.7
    
    def test_transform_request_with_stop_sequences(self):
        """_transform_request SHALL convert stop to stopSequences"""
        provider = GeminiProvider()
        
        # Test with string stop
        openai_request = {
            "model": "gemini-1.5-pro",
            "messages": [{"role": "user", "content": "Hello!"}],
            "stop": "END"
        }
        
        gemini_request = provider._transform_request(openai_request)
        assert gemini_request["generationConfig"]["stopSequences"] == ["END"]
        
        # Test with list stop
        openai_request["stop"] = ["END", "STOP"]
        gemini_request = provider._transform_request(openai_request)
        assert gemini_request["generationConfig"]["stopSequences"] == ["END", "STOP"]
    
    def test_transform_request_includes_safety_settings(self):
        """_transform_request SHALL include safety settings
        
        **Validates: Requirements 7.6**
        """
        provider = GeminiProvider()
        
        openai_request = {
            "model": "gemini-1.5-pro",
            "messages": [{"role": "user", "content": "Hello!"}]
        }
        
        gemini_request = provider._transform_request(openai_request)
        
        assert "safetySettings" in gemini_request
        assert len(gemini_request["safetySettings"]) > 0
        for setting in gemini_request["safetySettings"]:
            assert "category" in setting
            assert "threshold" in setting


class TestGeminiProviderContentTransformation:
    """
    Test content format transformation for vision
    
    **Validates: Requirements 7.3**
    """
    
    def test_transform_text_content(self):
        """_transform_content SHALL convert string content to parts"""
        provider = GeminiProvider()
        
        result = provider._transform_content("Hello, world!")
        assert result == [{"text": "Hello, world!"}]
    
    def test_transform_multipart_text_content(self):
        """_transform_content SHALL convert multipart text content"""
        provider = GeminiProvider()
        
        content = [
            {"type": "text", "text": "What is in this image?"}
        ]
        
        result = provider._transform_content(content)
        
        assert isinstance(result, list)
        assert len(result) == 1
        assert result[0]["text"] == "What is in this image?"
    
    def test_transform_image_url_content(self):
        """_transform_content SHALL convert image URL to Gemini format"""
        provider = GeminiProvider()
        
        content = [
            {"type": "text", "text": "What is this?"},
            {"type": "image_url", "image_url": {"url": "https://example.com/image.jpg"}}
        ]
        
        result = provider._transform_content(content)
        
        assert len(result) == 2
        assert result[0]["text"] == "What is this?"
        assert "fileData" in result[1]
        assert result[1]["fileData"]["fileUri"] == "https://example.com/image.jpg"
    
    def test_transform_base64_image_content(self):
        """_transform_content SHALL convert base64 image to Gemini format"""
        provider = GeminiProvider()
        
        content = [
            {"type": "text", "text": "What is this?"},
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,/9j/4AAQSkZJRg=="}}
        ]
        
        result = provider._transform_content(content)
        
        assert len(result) == 2
        assert "inlineData" in result[1]
        assert result[1]["inlineData"]["mimeType"] == "image/jpeg"
        assert result[1]["inlineData"]["data"] == "/9j/4AAQSkZJRg=="
    
    def test_parse_data_url(self):
        """_parse_data_url SHALL correctly parse data URLs"""
        provider = GeminiProvider()
        
        # Test JPEG
        media_type, data = provider._parse_data_url("data:image/jpeg;base64,/9j/4AAQ")
        assert media_type == "image/jpeg"
        assert data == "/9j/4AAQ"
        
        # Test PNG
        media_type, data = provider._parse_data_url("data:image/png;base64,iVBORw0KGgo")
        assert media_type == "image/png"
        assert data == "iVBORw0KGgo"


class TestGeminiProviderResponseTransformation:
    """
    Test Gemini → OpenAI response transformation
    
    **Validates: Requirements 7.4**
    """
    
    def test_transform_simple_response(self):
        """_transform_response SHALL convert Gemini response to OpenAI format"""
        provider = GeminiProvider()
        
        gemini_response = {
            "candidates": [{
                "content": {
                    "parts": [{"text": "Hello! How can I help you?"}],
                    "role": "model"
                },
                "finishReason": "STOP",
                "safetyRatings": []
            }],
            "usageMetadata": {
                "promptTokenCount": 10,
                "candidatesTokenCount": 8,
                "totalTokenCount": 18
            }
        }
        
        openai_response = provider._transform_response(gemini_response)
        
        assert openai_response["object"] == "chat.completion"
        assert len(openai_response["choices"]) == 1
        assert openai_response["choices"][0]["message"]["role"] == "assistant"
        assert openai_response["choices"][0]["message"]["content"] == "Hello! How can I help you?"
        assert openai_response["choices"][0]["finish_reason"] == "stop"
        assert openai_response["usage"]["prompt_tokens"] == 10
        assert openai_response["usage"]["completion_tokens"] == 8
        assert openai_response["usage"]["total_tokens"] == 18
    
    def test_transform_response_with_safety_block(self):
        """_transform_response SHALL handle safety blocked responses
        
        **Validates: Requirements 7.6**
        """
        provider = GeminiProvider()
        
        gemini_response = {
            "candidates": [],
            "promptFeedback": {
                "blockReason": "SAFETY"
            }
        }
        
        openai_response = provider._transform_response(gemini_response)
        
        assert openai_response["choices"][0]["finish_reason"] == "content_filter"
        assert "blocked" in openai_response["choices"][0]["message"]["content"].lower()
    
    def test_transform_response_finish_reasons(self):
        """_transform_response SHALL map finishReason to finish_reason correctly"""
        provider = GeminiProvider()
        
        test_cases = [
            ("STOP", "stop"),
            ("MAX_TOKENS", "length"),
            ("SAFETY", "content_filter"),
            ("RECITATION", "content_filter"),
            ("OTHER", "stop"),
        ]
        
        for gemini_reason, expected_reason in test_cases:
            gemini_response = {
                "candidates": [{
                    "content": {
                        "parts": [{"text": "Test"}],
                        "role": "model"
                    },
                    "finishReason": gemini_reason,
                    "safetyRatings": []
                }],
                "usageMetadata": {
                    "promptTokenCount": 1,
                    "candidatesTokenCount": 1,
                    "totalTokenCount": 2
                }
            }
            
            openai_response = provider._transform_response(gemini_response)
            assert openai_response["choices"][0]["finish_reason"] == expected_reason
    
    def test_transform_response_with_blocked_safety_rating(self):
        """_transform_response SHALL detect blocked safety ratings
        
        **Validates: Requirements 7.6**
        """
        provider = GeminiProvider()
        
        gemini_response = {
            "candidates": [{
                "content": {
                    "parts": [{"text": "Some content"}],
                    "role": "model"
                },
                "finishReason": "STOP",
                "safetyRatings": [
                    {"category": "HARM_CATEGORY_HARASSMENT", "blocked": True}
                ]
            }],
            "usageMetadata": {
                "promptTokenCount": 1,
                "candidatesTokenCount": 1,
                "totalTokenCount": 2
            }
        }
        
        openai_response = provider._transform_response(gemini_response)
        assert openai_response["choices"][0]["finish_reason"] == "content_filter"


class TestGeminiProviderSafetySettings:
    """
    Test safety settings handling
    
    **Validates: Requirements 7.6**
    """
    
    def test_get_safety_settings_enabled(self):
        """_get_safety_settings SHALL return configured threshold when enabled"""
        config = GeminiConfig(
            safety_settings_enabled=True,
            block_threshold="BLOCK_MEDIUM_AND_ABOVE"
        )
        provider = GeminiProvider(config)
        
        settings = provider._get_safety_settings()
        
        assert len(settings) == len(provider.SAFETY_CATEGORIES)
        for setting in settings:
            assert setting["threshold"] == "BLOCK_MEDIUM_AND_ABOVE"
    
    def test_get_safety_settings_disabled(self):
        """_get_safety_settings SHALL return BLOCK_NONE when disabled"""
        config = GeminiConfig(safety_settings_enabled=False)
        provider = GeminiProvider(config)
        
        settings = provider._get_safety_settings()
        
        assert len(settings) == len(provider.SAFETY_CATEGORIES)
        for setting in settings:
            assert setting["threshold"] == "BLOCK_NONE"


class TestGeminiProviderChatCompletion:
    """
    Test chat_completion functionality
    
    **Validates: Requirements 7.3, 7.4**
    """
    
    @pytest.mark.asyncio
    async def test_chat_completion_raises_when_disabled(self):
        """chat_completion SHALL raise ProviderException when disabled"""
        config = GeminiConfig(enabled=False, api_key="")
        provider = GeminiProvider(config)
        
        with pytest.raises(ProviderException) as exc_info:
            await provider.chat_completion({"model": "gemini-1.5-pro", "messages": []})
        
        assert exc_info.value.error_code == ProviderErrorCode.PROVIDER_DISABLED.value
        assert exc_info.value.provider == "gemini"
    
    @pytest.mark.asyncio
    async def test_chat_completion_non_streaming(self):
        """chat_completion SHALL return transformed dict for non-streaming requests"""
        config = GeminiConfig(enabled=True, api_key="test-api-key")
        provider = GeminiProvider(config)
        
        mock_gemini_response = {
            "candidates": [{
                "content": {
                    "parts": [{"text": "Hello!"}],
                    "role": "model"
                },
                "finishReason": "STOP",
                "safetyRatings": []
            }],
            "usageMetadata": {
                "promptTokenCount": 10,
                "candidatesTokenCount": 5,
                "totalTokenCount": 15
            }
        }
        
        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client_class.return_value.__aenter__.return_value = mock_client
            
            mock_response_obj = MagicMock()
            mock_response_obj.status_code = 200
            mock_response_obj.json.return_value = mock_gemini_response
            mock_client.post.return_value = mock_response_obj
            
            result = await provider.chat_completion(
                {"model": "gemini-1.5-pro", "messages": [{"role": "user", "content": "Hi"}]},
                stream=False
            )
            
            assert isinstance(result, dict)
            assert result["object"] == "chat.completion"
            assert result["choices"][0]["message"]["content"] == "Hello!"
    
    @pytest.mark.asyncio
    async def test_chat_completion_handles_auth_error(self):
        """chat_completion SHALL handle 401/403 auth errors"""
        config = GeminiConfig(enabled=True, api_key="invalid-key")
        provider = GeminiProvider(config)
        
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
                    "status": "UNAUTHENTICATED"
                }
            }
            mock_client.post.return_value = mock_response_obj
            
            with pytest.raises(ProviderException) as exc_info:
                await provider.chat_completion(
                    {"model": "gemini-1.5-pro", "messages": []},
                    stream=False
                )
            
            assert exc_info.value.error_code == ProviderErrorCode.AUTH_FAILED.value
    
    @pytest.mark.asyncio
    async def test_chat_completion_handles_rate_limit(self):
        """chat_completion SHALL handle 429 rate limit errors"""
        config = GeminiConfig(enabled=True, api_key="test-api-key")
        provider = GeminiProvider(config)
        
        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client_class.return_value.__aenter__.return_value = mock_client
            
            mock_response_obj = MagicMock()
            mock_response_obj.status_code = 429
            mock_response_obj.text = "Rate limit exceeded"
            mock_response_obj.headers = {}
            mock_response_obj.json.return_value = {
                "error": {
                    "message": "Rate limit exceeded",
                    "status": "RESOURCE_EXHAUSTED"
                }
            }
            mock_client.post.return_value = mock_response_obj
            
            with pytest.raises(ProviderException) as exc_info:
                await provider.chat_completion(
                    {"model": "gemini-1.5-pro", "messages": []},
                    stream=False
                )
            
            assert exc_info.value.error_code == ProviderErrorCode.RATE_LIMITED.value
    
    @pytest.mark.asyncio
    async def test_chat_completion_handles_timeout(self):
        """chat_completion SHALL handle timeout errors"""
        config = GeminiConfig(enabled=True, api_key="test-api-key", timeout=1)
        provider = GeminiProvider(config)
        
        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client_class.return_value.__aenter__.return_value = mock_client
            mock_client.post.side_effect = httpx.TimeoutException("Connection timed out")
            
            with pytest.raises(ProviderException) as exc_info:
                await provider.chat_completion(
                    {"model": "gemini-1.5-pro", "messages": []},
                    stream=False
                )
            
            assert exc_info.value.error_code == ProviderErrorCode.TIMEOUT_ERROR.value
    
    @pytest.mark.asyncio
    async def test_chat_completion_handles_network_error(self):
        """chat_completion SHALL handle network errors"""
        config = GeminiConfig(enabled=True, api_key="test-api-key")
        provider = GeminiProvider(config)
        
        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client_class.return_value.__aenter__.return_value = mock_client
            mock_client.post.side_effect = httpx.RequestError("Connection failed")
            
            with pytest.raises(ProviderException) as exc_info:
                await provider.chat_completion(
                    {"model": "gemini-1.5-pro", "messages": []},
                    stream=False
                )
            
            assert exc_info.value.error_code == ProviderErrorCode.NETWORK_ERROR.value


class TestGeminiProviderCapabilities:
    """
    Test capability checking
    """
    
    def test_gemini_provider_supports_chat(self):
        """GeminiProvider SHALL support CHAT capability"""
        provider = GeminiProvider()
        assert provider.supports_capability(ProviderCapability.CHAT)
    
    def test_gemini_provider_supports_streaming(self):
        """GeminiProvider SHALL support STREAMING capability"""
        provider = GeminiProvider()
        assert provider.supports_capability(ProviderCapability.STREAMING)
    
    def test_gemini_provider_supports_vision(self):
        """GeminiProvider SHALL support VISION capability"""
        provider = GeminiProvider()
        assert provider.supports_capability(ProviderCapability.VISION)
    
    def test_gemini_provider_does_not_support_image_gen(self):
        """GeminiProvider SHALL NOT support IMAGE_GEN capability"""
        provider = GeminiProvider()
        assert not provider.supports_capability(ProviderCapability.IMAGE_GEN)


class TestGeminiProviderListModels:
    """
    Test list_models functionality
    """
    
    def test_list_models_returns_correct_format(self):
        """list_models SHALL return models with provider/model ID format"""
        provider = GeminiProvider()
        models = provider.list_models()
        
        for model in models:
            assert "id" in model
            assert "/" in model["id"]
            assert model["id"].startswith("gemini/")
            assert "provider" in model
            assert model["provider"] == "gemini"
            assert "provider_display" in model
            assert model["provider_display"] == "Gemini (Google)"
    
    def test_list_models_includes_all_required_fields(self):
        """list_models SHALL include all required fields"""
        provider = GeminiProvider()
        models = provider.list_models()
        
        required_fields = ["id", "name", "capabilities", "max_tokens",
                          "context_window", "is_default", "provider", "provider_display"]
        
        for model in models:
            for field in required_fields:
                assert field in model, f"Missing field: {field}"


class TestGeminiProviderRegistration:
    """
    Test GeminiProvider registration with ProviderRegistry
    """
    
    def test_gemini_provider_can_be_registered(self):
        """GeminiProvider SHALL be registrable with ProviderRegistry"""
        provider_registry.clear()
        
        provider = GeminiProvider()
        provider_registry.register(provider)
        
        assert provider_registry.is_registered("gemini")
        assert provider_registry.get_provider("gemini") is provider
        
        provider_registry.clear()
    
    def test_gemini_provider_models_appear_in_registry(self):
        """GeminiProvider models SHALL appear in registry list_all_models when enabled"""
        provider_registry.clear()
        
        config = GeminiConfig(enabled=True, api_key="test-api-key")
        provider = GeminiProvider(config)
        provider_registry.register(provider)
        
        all_models = provider_registry.list_all_models()
        gemini_models = [m for m in all_models if m["provider"] == "gemini"]
        
        assert len(gemini_models) == len(provider.supported_models)
        
        provider_registry.clear()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
