# test/test_provider_exception.py
"""
Property-Based Tests for Error Response Standardization

**Property 9: Error Response Standardization**
*For any* Provider error, the system SHALL wrap it in a ProviderException 
containing: provider name, error code, and error context.

**Validates: Requirements 1.5, 11.1**
"""

import pytest
from hypothesis import given, strategies as st, settings
from typing import Dict, Any

from app.core.exception import (
    ProviderException,
    ProviderErrorCode,
    PROVIDER_ERROR_STATUS_MAP,
    PROVIDER_ERROR_TYPE_MAP,
)


# Strategies for generating test data
error_code_strategy = st.sampled_from(list(ProviderErrorCode))

provider_name_strategy = st.text(
    alphabet=st.characters(whitelist_categories=('Ll', 'Lu', 'Nd'), whitelist_characters='_-'),
    min_size=1,
    max_size=50
).filter(lambda x: x.strip())

message_strategy = st.text(min_size=1, max_size=500).filter(lambda x: x.strip())

details_strategy = st.dictionaries(
    keys=st.text(min_size=1, max_size=50).filter(lambda x: x.strip() and x.isidentifier()),
    values=st.one_of(
        st.text(max_size=100),
        st.integers(),
        st.booleans(),
        st.none(),
    ),
    max_size=5,
)

context_strategy = st.dictionaries(
    keys=st.text(min_size=1, max_size=50).filter(lambda x: x.strip() and x.isidentifier()),
    values=st.one_of(
        st.text(max_size=100),
        st.integers(),
        st.booleans(),
    ),
    max_size=5,
)


class TestErrorResponseStandardization:
    """
    Property 9: Error Response Standardization
    
    Feature: multi-provider-architecture
    Property 9: Error Response Standardization
    
    *For any* Provider error, the system SHALL wrap it in a ProviderException 
    containing: provider name, error code, and error context.
    
    **Validates: Requirements 1.5, 11.1**
    """
    
    @given(
        message=message_strategy,
        error_code=error_code_strategy,
        provider=provider_name_strategy,
    )
    @settings(max_examples=100)
    def test_exception_contains_required_fields(
        self, 
        message: str, 
        error_code: ProviderErrorCode, 
        provider: str
    ):
        """ProviderException SHALL contain provider name and error code"""
        exc = ProviderException(
            message=message,
            error_code=error_code,
            provider=provider,
        )
        
        assert exc.message == message
        assert exc.error_code == error_code.value
        assert exc.provider == provider
    
    @given(
        message=message_strategy,
        error_code=error_code_strategy,
        provider=provider_name_strategy,
        details=details_strategy,
        context=context_strategy,
    )
    @settings(max_examples=100)
    def test_exception_preserves_context(
        self,
        message: str,
        error_code: ProviderErrorCode,
        provider: str,
        details: Dict[str, Any],
        context: Dict[str, Any],
    ):
        """ProviderException SHALL preserve error context"""
        exc = ProviderException(
            message=message,
            error_code=error_code,
            provider=provider,
            details=details,
            context=context,
        )
        
        assert exc.details == details
        assert exc.context == context
    
    @given(
        message=message_strategy,
        error_code=error_code_strategy,
        provider=provider_name_strategy,
    )
    @settings(max_examples=100)
    def test_to_dict_returns_standardized_format(
        self,
        message: str,
        error_code: ProviderErrorCode,
        provider: str,
    ):
        """to_dict SHALL return standardized error response format"""
        exc = ProviderException(
            message=message,
            error_code=error_code,
            provider=provider,
        )
        
        result = exc.to_dict()
        
        # Must have 'error' key at top level
        assert "error" in result
        error = result["error"]
        
        # Must contain required fields
        assert "code" in error
        assert "message" in error
        assert "type" in error
        assert "provider" in error
        
        # Values must match
        assert error["code"] == error_code.value
        assert error["message"] == message
        assert error["provider"] == provider
    
    @given(
        message=message_strategy,
        error_code=error_code_strategy,
        details=details_strategy,
    )
    @settings(max_examples=100)
    def test_to_dict_includes_details_when_present(
        self,
        message: str,
        error_code: ProviderErrorCode,
        details: Dict[str, Any],
    ):
        """to_dict SHALL include details when provided"""
        exc = ProviderException(
            message=message,
            error_code=error_code,
            details=details,
        )
        
        result = exc.to_dict()
        
        if details:
            assert "details" in result["error"]
            assert result["error"]["details"] == details
    
    @given(error_code=error_code_strategy)
    @settings(max_examples=100)
    def test_http_status_is_valid(self, error_code: ProviderErrorCode):
        """http_status SHALL return a valid HTTP status code"""
        exc = ProviderException(
            message="test",
            error_code=error_code,
        )
        
        http_status = exc.http_status
        
        # Must be a valid HTTP status code (100-599)
        assert 100 <= http_status <= 599
        # Must match the mapping
        expected = PROVIDER_ERROR_STATUS_MAP.get(error_code.value, 500)
        assert http_status == expected
    
    @given(error_code=error_code_strategy)
    @settings(max_examples=100)
    def test_error_type_is_valid(self, error_code: ProviderErrorCode):
        """error_type SHALL return a valid OpenAI error type"""
        exc = ProviderException(
            message="test",
            error_code=error_code,
        )
        
        error_type = exc.error_type
        
        # Must be a non-empty string
        assert isinstance(error_type, str)
        assert len(error_type) > 0
        
        # Must be one of the valid OpenAI error types
        valid_types = {
            "invalid_request_error",
            "authentication_error",
            "permission_error",
            "rate_limit_error",
            "api_error",
        }
        assert error_type in valid_types
    
    @given(
        message=message_strategy,
        error_code=error_code_strategy,
        provider=provider_name_strategy,
    )
    @settings(max_examples=100)
    def test_str_representation_contains_key_info(
        self,
        message: str,
        error_code: ProviderErrorCode,
        provider: str,
    ):
        """__str__ SHALL contain error code and message"""
        exc = ProviderException(
            message=message,
            error_code=error_code,
            provider=provider,
        )
        
        str_repr = str(exc)
        
        assert error_code.value in str_repr
        assert message in str_repr
        assert provider in str_repr
    
    @given(message=message_strategy)
    @settings(max_examples=100)
    def test_exception_with_string_error_code(self, message: str):
        """ProviderException SHALL accept string error codes"""
        custom_code = "CUSTOM_ERROR"
        exc = ProviderException(
            message=message,
            error_code=custom_code,
        )
        
        assert exc.error_code == custom_code
        # Should default to 500 for unknown codes
        assert exc.http_status == 500
        # Should default to api_error for unknown codes
        assert exc.error_type == "api_error"


class TestProviderErrorCodeEnum:
    """Test ProviderErrorCode enum completeness"""
    
    def test_all_error_codes_have_status_mapping(self):
        """All ProviderErrorCode values SHALL have HTTP status mapping"""
        for code in ProviderErrorCode:
            assert code.value in PROVIDER_ERROR_STATUS_MAP
    
    def test_all_error_codes_have_type_mapping(self):
        """All ProviderErrorCode values SHALL have error type mapping"""
        for code in ProviderErrorCode:
            assert code.value in PROVIDER_ERROR_TYPE_MAP
    
    def test_expected_error_codes_exist(self):
        """Expected error codes SHALL exist in the enum"""
        expected_codes = [
            "PROVIDER_NOT_FOUND",
            "PROVIDER_DISABLED",
            "MODEL_NOT_FOUND",
            "AUTH_FAILED",
            "RATE_LIMITED",
            "NETWORK_ERROR",
        ]
        actual_codes = [code.value for code in ProviderErrorCode]
        for expected in expected_codes:
            assert expected in actual_codes


class TestProviderExceptionDefaults:
    """Test ProviderException default values"""
    
    def test_default_error_code(self):
        """Default error_code SHALL be PROVIDER_ERROR"""
        exc = ProviderException(message="test")
        assert exc.error_code == ProviderErrorCode.PROVIDER_ERROR.value
    
    def test_default_provider_is_none(self):
        """Default provider SHALL be None"""
        exc = ProviderException(message="test")
        assert exc.provider is None
    
    def test_default_details_is_empty_dict(self):
        """Default details SHALL be empty dict"""
        exc = ProviderException(message="test")
        assert exc.details == {}
    
    def test_default_context_is_empty_dict(self):
        """Default context SHALL be empty dict"""
        exc = ProviderException(message="test")
        assert exc.context == {}
    
    def test_to_dict_without_provider(self):
        """to_dict SHALL not include provider key when provider is None"""
        exc = ProviderException(message="test")
        result = exc.to_dict()
        assert "provider" not in result["error"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
