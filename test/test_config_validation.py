# test/test_config_validation.py
"""
Tests for Configuration Validation and Hot Reload

Requirements:
- 8.2: 验证必填字段，缺失时禁用 Provider
- 8.4: 支持配置热重载
"""

import pytest
from typing import Dict, Any

from app.core.config import (
    validate_provider_config,
    ValidationResult,
    PROVIDER_REQUIRED_FIELDS,
    setting,
)


class TestProviderConfigValidation:
    """
    Tests for provider configuration validation
    
    Requirements: 8.2
    """
    
    def test_openai_requires_api_key(self):
        """OpenAI provider SHALL require api_key"""
        result = validate_provider_config("openai", {"enabled": True, "api_key": ""})
        assert not result.is_valid
        assert any("api_key" in e for e in result.errors)
    
    def test_openai_valid_with_api_key(self):
        """OpenAI provider SHALL be valid with api_key"""
        result = validate_provider_config("openai", {"enabled": True, "api_key": "sk-test"})
        assert result.is_valid
        assert len(result.errors) == 0
    
    def test_claude_requires_api_key(self):
        """Claude provider SHALL require api_key"""
        result = validate_provider_config("claude", {"enabled": True, "api_key": ""})
        assert not result.is_valid
        assert any("api_key" in e for e in result.errors)
    
    def test_claude_valid_with_api_key(self):
        """Claude provider SHALL be valid with api_key"""
        result = validate_provider_config("claude", {"enabled": True, "api_key": "sk-ant-test"})
        assert result.is_valid
        assert len(result.errors) == 0
    
    def test_gemini_requires_api_key(self):
        """Gemini provider SHALL require api_key"""
        result = validate_provider_config("gemini", {"enabled": True, "api_key": ""})
        assert not result.is_valid
        assert any("api_key" in e for e in result.errors)
    
    def test_gemini_valid_with_api_key(self):
        """Gemini provider SHALL be valid with api_key"""
        result = validate_provider_config("gemini", {"enabled": True, "api_key": "AIza-test"})
        assert result.is_valid
        assert len(result.errors) == 0
    
    def test_grok_does_not_require_api_key(self):
        """Grok provider SHALL NOT require api_key (uses token pool)"""
        result = validate_provider_config("grok", {"enabled": True})
        assert result.is_valid
        assert len(result.errors) == 0
    
    def test_invalid_timeout_generates_warning(self):
        """Invalid timeout SHALL generate a warning but not fail validation"""
        result = validate_provider_config("openai", {
            "enabled": True,
            "api_key": "sk-test",
            "timeout": -1
        })
        assert result.is_valid  # Still valid
        assert len(result.warnings) > 0
        assert any("timeout" in w for w in result.warnings)
    
    def test_invalid_max_retries_generates_warning(self):
        """Invalid max_retries SHALL generate a warning but not fail validation"""
        result = validate_provider_config("openai", {
            "enabled": True,
            "api_key": "sk-test",
            "max_retries": -5
        })
        assert result.is_valid  # Still valid
        assert len(result.warnings) > 0
        assert any("max_retries" in w for w in result.warnings)
    
    def test_invalid_base_url_generates_warning(self):
        """Invalid base_url SHALL generate a warning but not fail validation"""
        result = validate_provider_config("openai", {
            "enabled": True,
            "api_key": "sk-test",
            "base_url": "not-a-valid-url"
        })
        assert result.is_valid  # Still valid
        assert len(result.warnings) > 0
        assert any("base_url" in w for w in result.warnings)
    
    def test_valid_base_url_no_warning(self):
        """Valid base_url SHALL NOT generate a warning"""
        result = validate_provider_config("openai", {
            "enabled": True,
            "api_key": "sk-test",
            "base_url": "https://api.openai.com/v1"
        })
        assert result.is_valid
        assert not any("base_url" in w for w in result.warnings)
    
    def test_whitespace_api_key_is_invalid(self):
        """Whitespace-only api_key SHALL be treated as missing"""
        result = validate_provider_config("openai", {
            "enabled": True,
            "api_key": "   "
        })
        assert not result.is_valid
        assert any("api_key" in e for e in result.errors)


class TestValidationResult:
    """Tests for ValidationResult dataclass"""
    
    def test_initial_state_is_valid(self):
        """ValidationResult SHALL be valid initially"""
        result = ValidationResult(is_valid=True)
        assert result.is_valid
        assert len(result.errors) == 0
        assert len(result.warnings) == 0
    
    def test_add_error_sets_invalid(self):
        """add_error SHALL set is_valid to False"""
        result = ValidationResult(is_valid=True)
        result.add_error("Test error")
        assert not result.is_valid
        assert "Test error" in result.errors
    
    def test_add_warning_keeps_valid(self):
        """add_warning SHALL NOT change is_valid"""
        result = ValidationResult(is_valid=True)
        result.add_warning("Test warning")
        assert result.is_valid
        assert "Test warning" in result.warnings
    
    def test_multiple_errors(self):
        """Multiple errors SHALL be accumulated"""
        result = ValidationResult(is_valid=True)
        result.add_error("Error 1")
        result.add_error("Error 2")
        assert len(result.errors) == 2
        assert "Error 1" in result.errors
        assert "Error 2" in result.errors


class TestConfigManagerValidation:
    """Tests for ConfigManager validation methods"""
    
    def test_validate_provider_returns_result(self):
        """validate_provider SHALL return ValidationResult"""
        result = setting.validate_provider("grok")
        assert isinstance(result, ValidationResult)
    
    def test_validate_all_providers_returns_dict(self):
        """validate_all_providers SHALL return dict of results"""
        results = setting.validate_all_providers()
        assert isinstance(results, dict)
        assert "grok" in results
        assert "openai" in results
        assert "claude" in results
        assert "gemini" in results
    
    def test_is_provider_config_valid_returns_bool(self):
        """is_provider_config_valid SHALL return boolean"""
        result = setting.is_provider_config_valid("grok")
        assert isinstance(result, bool)
    
    def test_get_effective_enabled_providers_filters_invalid(self):
        """get_effective_enabled_providers SHALL filter out invalid configs"""
        effective = setting.get_effective_enabled_providers()
        assert isinstance(effective, list)
        # All returned providers should have valid configs
        for provider_name in effective:
            assert setting.is_provider_config_valid(provider_name)
    
    def test_get_validation_result_returns_cached(self):
        """get_validation_result SHALL return cached result after validation"""
        # First validate
        setting.validate_provider("grok")
        # Then get cached result
        result = setting.get_validation_result("grok")
        assert result is not None
        assert isinstance(result, ValidationResult)
    
    def test_get_validation_result_returns_none_if_not_validated(self):
        """get_validation_result SHALL return None if not yet validated"""
        # Clear cache
        setting._validation_results.clear()
        result = setting.get_validation_result("nonexistent")
        assert result is None


class TestProviderRequiredFields:
    """Tests for PROVIDER_REQUIRED_FIELDS configuration"""
    
    def test_grok_has_no_required_fields(self):
        """Grok SHALL have no required fields"""
        assert PROVIDER_REQUIRED_FIELDS.get("grok", []) == []
    
    def test_openai_requires_api_key(self):
        """OpenAI SHALL require api_key"""
        assert "api_key" in PROVIDER_REQUIRED_FIELDS.get("openai", [])
    
    def test_claude_requires_api_key(self):
        """Claude SHALL require api_key"""
        assert "api_key" in PROVIDER_REQUIRED_FIELDS.get("claude", [])
    
    def test_gemini_requires_api_key(self):
        """Gemini SHALL require api_key"""
        assert "api_key" in PROVIDER_REQUIRED_FIELDS.get("gemini", [])


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
