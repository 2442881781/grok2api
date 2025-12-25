# test/test_grok_provider.py
"""
Integration Tests for Grok Provider

Tests that the GrokProvider correctly implements the BaseProvider interface
and maintains backward compatibility with existing Grok functionality.

**Validates: Requirements 4.1, 4.2, 4.3, 4.4, 4.5, 4.6**
"""

import pytest
from hypothesis import given, strategies as st, settings
from typing import List, Dict, Any

from app.services.providers.base import (
    BaseProvider,
    ProviderCapability,
    ModelInfo,
    ProviderConfig,
)
from app.services.providers.grok import GrokProvider, GrokConfig
from app.services.providers.registry import provider_registry
from app.models.grok_models import Models, _MODEL_CONFIG, TokenType


class TestGrokProviderInterface:
    """
    Test that GrokProvider correctly implements BaseProvider interface
    
    **Validates: Requirements 4.1**
    """
    
    def test_grok_provider_is_base_provider_instance(self):
        """GrokProvider SHALL be an instance of BaseProvider"""
        provider = GrokProvider()
        assert isinstance(provider, BaseProvider)
    
    def test_grok_provider_has_required_class_attributes(self):
        """GrokProvider SHALL have name and display_name class attributes"""
        assert GrokProvider.name == "grok"
        assert GrokProvider.display_name == "Grok (xAI)"
    
    def test_grok_provider_has_non_empty_name(self):
        """GrokProvider SHALL have a non-empty name property"""
        provider = GrokProvider()
        assert provider.name
        assert isinstance(provider.name, str)
        assert len(provider.name) > 0
    
    def test_grok_provider_has_non_empty_display_name(self):
        """GrokProvider SHALL have a non-empty display_name property"""
        provider = GrokProvider()
        assert provider.display_name
        assert isinstance(provider.display_name, str)
        assert len(provider.display_name) > 0
    
    def test_grok_provider_has_supported_models(self):
        """GrokProvider SHALL have a non-empty supported_models property"""
        provider = GrokProvider()
        assert provider.supported_models
        assert isinstance(provider.supported_models, list)
        assert len(provider.supported_models) > 0
        for model in provider.supported_models:
            assert isinstance(model, ModelInfo)
    
    def test_grok_provider_has_config_schema(self):
        """GrokProvider SHALL have a non-empty config_schema property"""
        provider = GrokProvider()
        assert provider.config_schema
        assert isinstance(provider.config_schema, dict)
        assert "type" in provider.config_schema
        assert "properties" in provider.config_schema


class TestGrokProviderModels:
    """
    Test that GrokProvider supports all current models
    
    **Validates: Requirements 4.2**
    """
    
    def test_grok_provider_supports_all_configured_models(self):
        """GrokProvider SHALL support all models defined in _MODEL_CONFIG"""
        provider = GrokProvider()
        supported_ids = [m.id for m in provider.supported_models]
        
        for model_id in _MODEL_CONFIG.keys():
            assert model_id in supported_ids, f"Model {model_id} not found in supported models"
    
    def test_grok_provider_model_count_matches_config(self):
        """GrokProvider supported_models count SHALL match _MODEL_CONFIG"""
        provider = GrokProvider()
        assert len(provider.supported_models) == len(_MODEL_CONFIG)
    
    @pytest.mark.parametrize("model_id", list(_MODEL_CONFIG.keys()))
    def test_grok_provider_supports_each_model(self, model_id: str):
        """GrokProvider SHALL support each configured model"""
        provider = GrokProvider()
        assert provider.supports_model(model_id)
        assert provider.supports_model(f"grok/{model_id}")
    
    def test_grok_provider_has_default_model(self):
        """GrokProvider SHALL have a default model"""
        provider = GrokProvider()
        default = provider.get_default_model()
        assert default is not None
        assert default.is_default or len(provider.supported_models) > 0
    
    def test_grok_provider_models_have_capabilities(self):
        """Each model SHALL have at least one capability"""
        provider = GrokProvider()
        for model in provider.supported_models:
            assert len(model.capabilities) > 0
            assert ProviderCapability.CHAT in model.capabilities or \
                   ProviderCapability.IMAGE_GEN in model.capabilities
    
    def test_grok_imagine_model_has_image_gen_capability(self):
        """grok-imagine-0.9 SHALL have IMAGE_GEN capability"""
        provider = GrokProvider()
        imagine_model = provider.get_model_info("grok-imagine-0.9")
        assert imagine_model is not None
        assert ProviderCapability.IMAGE_GEN in imagine_model.capabilities
    
    def test_thinking_models_have_reasoning_capability(self):
        """Thinking models SHALL have REASONING capability"""
        provider = GrokProvider()
        for model in provider.supported_models:
            if "thinking" in model.id.lower() or "reasoning" in model.id.lower():
                assert ProviderCapability.REASONING in model.capabilities


class TestGrokProviderConfig:
    """
    Test GrokConfig and configuration handling
    
    **Validates: Requirements 4.4, 4.5**
    """
    
    def test_grok_config_from_setting(self):
        """GrokConfig.from_setting SHALL create config from global settings"""
        config = GrokConfig.from_setting()
        assert isinstance(config, GrokConfig)
        assert isinstance(config, ProviderConfig)
    
    def test_grok_config_has_grok_specific_fields(self):
        """GrokConfig SHALL have Grok-specific configuration fields"""
        config = GrokConfig()
        assert hasattr(config, 'cf_clearance')
        assert hasattr(config, 'x_statsig_id')
        assert hasattr(config, 'dynamic_statsig')
        assert hasattr(config, 'filtered_tags')
        assert hasattr(config, 'show_thinking')
        assert hasattr(config, 'temporary')
        assert hasattr(config, 'proxy_pool_url')
        assert hasattr(config, 'proxy_pool_interval')
    
    def test_grok_config_to_dict_hides_sensitive_info(self):
        """GrokConfig.to_dict SHALL hide sensitive information"""
        config = GrokConfig(
            cf_clearance="secret_cf_value",
            x_statsig_id="secret_statsig_id"
        )
        config_dict = config.to_dict()
        assert config_dict["cf_clearance"] == "***"
        assert config_dict["x_statsig_id"] == "***"
    
    def test_grok_provider_config_schema_has_grok_fields(self):
        """GrokProvider config_schema SHALL include Grok-specific fields"""
        provider = GrokProvider()
        schema = provider.config_schema
        props = schema["properties"]
        
        assert "cf_clearance" in props
        assert "x_statsig_id" in props
        assert "dynamic_statsig" in props
        assert "filtered_tags" in props
        assert "show_thinking" in props
        assert "temporary" in props
        assert "proxy_pool_url" in props
    
    def test_grok_provider_default_enabled(self):
        """GrokProvider SHALL be enabled by default"""
        provider = GrokProvider()
        assert provider.is_enabled()


class TestGrokProviderTokenPool:
    """
    Test token pool integration
    
    **Validates: Requirements 4.3**
    """
    
    def test_grok_provider_has_token_stats_method(self):
        """GrokProvider SHALL have get_token_stats method"""
        provider = GrokProvider()
        assert hasattr(provider, 'get_token_stats')
        stats = provider.get_token_stats()
        assert isinstance(stats, dict)
        assert "total" in stats
        assert "normal" in stats
        assert "super" in stats
    
    def test_grok_provider_token_stats_structure(self):
        """get_token_stats SHALL return correct structure"""
        provider = GrokProvider()
        stats = provider.get_token_stats()
        
        assert "total" in stats
        assert isinstance(stats["total"], int)
        
        assert "normal" in stats
        assert "total" in stats["normal"]
        assert "active" in stats["normal"]
        
        assert "super" in stats
        assert "total" in stats["super"]
        assert "active" in stats["super"]
    
    def test_grok_provider_does_not_require_api_key(self):
        """GrokProvider SHALL not require api_key (uses token pool)"""
        config = GrokConfig(api_key="")
        provider = GrokProvider(config)
        # Should still be enabled without api_key
        assert provider.is_enabled()


class TestGrokProviderSpecificFeatures:
    """
    Test Grok-specific features
    
    **Validates: Requirements 4.6**
    """
    
    def test_grok_provider_has_upload_image_method(self):
        """GrokProvider SHALL have upload_image method"""
        provider = GrokProvider()
        assert hasattr(provider, 'upload_image')
        assert callable(provider.upload_image)
    
    def test_grok_provider_has_create_video_session_method(self):
        """GrokProvider SHALL have create_video_session method"""
        provider = GrokProvider()
        assert hasattr(provider, 'create_video_session')
        assert callable(provider.create_video_session)
    
    def test_grok_provider_has_download_image_method(self):
        """GrokProvider SHALL have download_image method"""
        provider = GrokProvider()
        assert hasattr(provider, 'download_image')
        assert callable(provider.download_image)
    
    def test_grok_provider_has_download_video_method(self):
        """GrokProvider SHALL have download_video method"""
        provider = GrokProvider()
        assert hasattr(provider, 'download_video')
        assert callable(provider.download_video)
    
    def test_grok_provider_has_generate_image_method(self):
        """GrokProvider SHALL have generate_image method"""
        provider = GrokProvider()
        assert hasattr(provider, 'generate_image')
        assert callable(provider.generate_image)
    
    def test_grok_provider_has_generate_video_method(self):
        """GrokProvider SHALL have generate_video method"""
        provider = GrokProvider()
        assert hasattr(provider, 'generate_video')
        assert callable(provider.generate_video)
    
    def test_grok_provider_has_get_dynamic_headers_method(self):
        """GrokProvider SHALL have get_dynamic_headers method"""
        provider = GrokProvider()
        assert hasattr(provider, 'get_dynamic_headers')
        headers = provider.get_dynamic_headers()
        assert isinstance(headers, dict)
        assert "x-statsig-id" in headers
    
    def test_grok_provider_has_cf_clearance_methods(self):
        """GrokProvider SHALL have CF clearance related methods"""
        provider = GrokProvider()
        assert hasattr(provider, 'get_cf_clearance')
        assert hasattr(provider, 'get_statsig_id')
    
    def test_grok_provider_supports_all_capabilities(self):
        """GrokProvider SHALL support expected capabilities"""
        provider = GrokProvider()
        assert provider.supports_capability(ProviderCapability.CHAT)
        assert provider.supports_capability(ProviderCapability.STREAMING)
        assert provider.supports_capability(ProviderCapability.IMAGE_GEN)
        assert provider.supports_capability(ProviderCapability.VIDEO_GEN)
        assert provider.supports_capability(ProviderCapability.REASONING)


class TestGrokProviderRegistration:
    """
    Test GrokProvider registration with ProviderRegistry
    """
    
    def test_grok_provider_can_be_registered(self):
        """GrokProvider SHALL be registrable with ProviderRegistry"""
        # Clear registry first
        provider_registry.clear()
        
        provider = GrokProvider()
        provider_registry.register(provider)
        
        assert provider_registry.is_registered("grok")
        assert provider_registry.get_provider("grok") is provider
        
        # Cleanup
        provider_registry.clear()
    
    def test_grok_provider_models_appear_in_registry(self):
        """GrokProvider models SHALL appear in registry list_all_models"""
        provider_registry.clear()
        
        provider = GrokProvider()
        provider_registry.register(provider)
        
        all_models = provider_registry.list_all_models()
        grok_models = [m for m in all_models if m["provider"] == "grok"]
        
        assert len(grok_models) == len(provider.supported_models)
        
        # Cleanup
        provider_registry.clear()


class TestGrokProviderListModels:
    """
    Test list_models functionality
    """
    
    def test_list_models_returns_correct_format(self):
        """list_models SHALL return models with provider/model ID format"""
        provider = GrokProvider()
        models = provider.list_models()
        
        for model in models:
            assert "id" in model
            assert "/" in model["id"]
            assert model["id"].startswith("grok/")
            assert "provider" in model
            assert model["provider"] == "grok"
            assert "provider_display" in model
            assert model["provider_display"] == "Grok (xAI)"
    
    def test_list_models_includes_all_required_fields(self):
        """list_models SHALL include all required fields"""
        provider = GrokProvider()
        models = provider.list_models()
        
        required_fields = ["id", "name", "capabilities", "max_tokens", 
                          "context_window", "is_default", "provider", "provider_display"]
        
        for model in models:
            for field in required_fields:
                assert field in model, f"Missing field: {field}"


class TestGrokProviderEnableDisable:
    """
    Test enable/disable functionality
    """
    
    def test_grok_provider_can_be_disabled(self):
        """GrokProvider SHALL support disable operation"""
        provider = GrokProvider()
        assert provider.is_enabled()
        
        provider.disable()
        assert not provider.is_enabled()
    
    def test_grok_provider_can_be_enabled(self):
        """GrokProvider SHALL support enable operation"""
        provider = GrokProvider()
        provider.disable()
        assert not provider.is_enabled()
        
        provider.enable()
        assert provider.is_enabled()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
