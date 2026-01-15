# test/test_consecutive_failure_properties.py
"""
Property-Based Tests for Consecutive Failure Tracking

**Property 11: Consecutive Failure Tracking**
*For any* OAuth credential, consecutive API call failures SHALL increment the failure count,
and the count SHALL reset to 0 after a successful call.

**Validates: Requirements 5.1, 5.2**
"""

import pytest
import asyncio
import time
from hypothesis import given, strategies as st, settings, assume
from typing import Optional

from app.services.oauth.token_cache import (
    TokenCacheService,
    CachedToken,
    CONSECUTIVE_FAILURE_THRESHOLD,
)
from app.services.oauth.gemini import TokenInfo


# ============================================================================
# Strategies for generating test data
# ============================================================================

# Strategy for credential keys (refresh tokens)
credential_key_strategy = st.text(
    alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd'), whitelist_characters='-_.'),
    min_size=10,
    max_size=100
).filter(lambda x: x.strip())

# Strategy for access tokens
access_token_strategy = st.text(
    alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd'), whitelist_characters='-_.'),
    min_size=10,
    max_size=200
).filter(lambda x: x.strip())

# Strategy for valid expiration times (in the future)
valid_expires_at_strategy = st.floats(
    min_value=time.time() + 600,  # At least 10 minutes in the future
    max_value=time.time() + 7200,  # Up to 2 hours in the future
    allow_nan=False,
    allow_infinity=False,
)

# Strategy for number of failures (1 to 10)
failure_count_strategy = st.integers(min_value=1, max_value=10)

# Strategy for error messages
error_message_strategy = st.text(min_size=1, max_size=100).filter(lambda x: x.strip())


# ============================================================================
# Property 11: Consecutive Failure Tracking
# ============================================================================

class TestConsecutiveFailureTracking:
    """
    Property 11: Consecutive Failure Tracking
    
    Feature: gemini-oauth-credential
    Property 11: Consecutive Failure Tracking
    
    *For any* OAuth credential, consecutive API call failures SHALL increment the failure count,
    and the count SHALL reset to 0 after a successful call.
    
    **Validates: Requirements 5.1, 5.2**
    """
    
    @given(
        credential_key=credential_key_strategy,
        access_token=access_token_strategy,
        expires_at=valid_expires_at_strategy,
        num_failures=failure_count_strategy,
    )
    @settings(max_examples=100)
    def test_failure_count_increments(
        self,
        credential_key: str,
        access_token: str,
        expires_at: float,
        num_failures: int,
    ):
        """
        Feature: gemini-oauth-credential, Property 11: Consecutive Failure Tracking
        
        For any OAuth credential, each call to record_failed_call SHALL increment
        the failure count by 1.
        
        **Validates: Requirements 5.1, 5.2**
        """
        TokenCacheService.reset_instance()
        cache = TokenCacheService.get_instance()
        
        try:
            token_info = TokenInfo(
                access_token=access_token,
                refresh_token=credential_key,
                expires_at=expires_at,
            )
            
            async def run_test():
                await cache.set_token(credential_key, token_info)
                
                # Initial failure count should be 0
                assert cache.get_failure_count(credential_key) == 0
                
                # Record failures and verify count increments
                for i in range(1, num_failures + 1):
                    returned_count = cache.record_failed_call(credential_key)
                    assert returned_count == i, f"Expected {i}, got {returned_count}"
                    assert cache.get_failure_count(credential_key) == i
            
            asyncio.get_event_loop().run_until_complete(run_test())
        finally:
            cache.clear()
            TokenCacheService.reset_instance()
    
    @given(
        credential_key=credential_key_strategy,
        access_token=access_token_strategy,
        expires_at=valid_expires_at_strategy,
        num_failures=failure_count_strategy,
    )
    @settings(max_examples=100)
    def test_success_resets_failure_count(
        self,
        credential_key: str,
        access_token: str,
        expires_at: float,
        num_failures: int,
    ):
        """
        Feature: gemini-oauth-credential, Property 11: Consecutive Failure Tracking
        
        For any OAuth credential with accumulated failures, calling record_successful_call
        SHALL reset the failure count to 0.
        
        **Validates: Requirements 5.1, 5.2**
        """
        TokenCacheService.reset_instance()
        cache = TokenCacheService.get_instance()
        
        try:
            token_info = TokenInfo(
                access_token=access_token,
                refresh_token=credential_key,
                expires_at=expires_at,
            )
            
            async def run_test():
                await cache.set_token(credential_key, token_info)
                
                # Record some failures
                for _ in range(num_failures):
                    cache.record_failed_call(credential_key)
                
                # Verify failures were recorded
                assert cache.get_failure_count(credential_key) == num_failures
                
                # Record success
                cache.record_successful_call(credential_key)
                
                # Failure count should be reset to 0
                assert cache.get_failure_count(credential_key) == 0
            
            asyncio.get_event_loop().run_until_complete(run_test())
        finally:
            cache.clear()
            TokenCacheService.reset_instance()
    
    @given(
        credential_key=credential_key_strategy,
        access_token=access_token_strategy,
        expires_at=valid_expires_at_strategy,
        error_message=error_message_strategy,
    )
    @settings(max_examples=100)
    def test_error_message_stored(
        self,
        credential_key: str,
        access_token: str,
        expires_at: float,
        error_message: str,
    ):
        """
        Feature: gemini-oauth-credential, Property 11: Consecutive Failure Tracking
        
        For any OAuth credential, recording a failure with an error message SHALL
        store that error message for later retrieval.
        
        **Validates: Requirements 5.1, 5.2**
        """
        TokenCacheService.reset_instance()
        cache = TokenCacheService.get_instance()
        
        try:
            token_info = TokenInfo(
                access_token=access_token,
                refresh_token=credential_key,
                expires_at=expires_at,
            )
            
            async def run_test():
                await cache.set_token(credential_key, token_info)
                
                # Record failure with error message
                cache.record_failed_call(credential_key, error_message)
                
                # Error message should be stored
                assert cache.get_last_error(credential_key) == error_message
            
            asyncio.get_event_loop().run_until_complete(run_test())
        finally:
            cache.clear()
            TokenCacheService.reset_instance()
    
    @given(
        credential_key=credential_key_strategy,
        access_token=access_token_strategy,
        expires_at=valid_expires_at_strategy,
        error_message=error_message_strategy,
    )
    @settings(max_examples=100)
    def test_success_clears_error_message(
        self,
        credential_key: str,
        access_token: str,
        expires_at: float,
        error_message: str,
    ):
        """
        Feature: gemini-oauth-credential, Property 11: Consecutive Failure Tracking
        
        For any OAuth credential with a stored error message, calling record_successful_call
        SHALL clear the error message.
        
        **Validates: Requirements 5.1, 5.2**
        """
        TokenCacheService.reset_instance()
        cache = TokenCacheService.get_instance()
        
        try:
            token_info = TokenInfo(
                access_token=access_token,
                refresh_token=credential_key,
                expires_at=expires_at,
            )
            
            async def run_test():
                await cache.set_token(credential_key, token_info)
                
                # Record failure with error message
                cache.record_failed_call(credential_key, error_message)
                assert cache.get_last_error(credential_key) == error_message
                
                # Record success
                cache.record_successful_call(credential_key)
                
                # Error message should be cleared
                assert cache.get_last_error(credential_key) is None
            
            asyncio.get_event_loop().run_until_complete(run_test())
        finally:
            cache.clear()
            TokenCacheService.reset_instance()
    
    @given(
        credential_key=credential_key_strategy,
        access_token=access_token_strategy,
        expires_at=valid_expires_at_strategy,
    )
    @settings(max_examples=100)
    def test_threshold_reached_after_consecutive_failures(
        self,
        credential_key: str,
        access_token: str,
        expires_at: float,
    ):
        """
        Feature: gemini-oauth-credential, Property 11: Consecutive Failure Tracking
        
        For any OAuth credential, after CONSECUTIVE_FAILURE_THRESHOLD (3) consecutive
        failures, the failure count SHALL equal the threshold.
        
        **Validates: Requirements 5.1, 5.2**
        """
        TokenCacheService.reset_instance()
        cache = TokenCacheService.get_instance()
        
        try:
            token_info = TokenInfo(
                access_token=access_token,
                refresh_token=credential_key,
                expires_at=expires_at,
            )
            
            async def run_test():
                await cache.set_token(credential_key, token_info)
                
                # Record exactly CONSECUTIVE_FAILURE_THRESHOLD failures
                for i in range(CONSECUTIVE_FAILURE_THRESHOLD):
                    cache.record_failed_call(credential_key)
                
                # Failure count should equal threshold
                assert cache.get_failure_count(credential_key) == CONSECUTIVE_FAILURE_THRESHOLD
            
            asyncio.get_event_loop().run_until_complete(run_test())
        finally:
            cache.clear()
            TokenCacheService.reset_instance()
    
    @given(
        credential_key=credential_key_strategy,
        access_token=access_token_strategy,
        expires_at=valid_expires_at_strategy,
        failures_before=st.integers(min_value=1, max_value=5),
        failures_after=st.integers(min_value=1, max_value=5),
    )
    @settings(max_examples=100)
    def test_success_between_failures_resets_count(
        self,
        credential_key: str,
        access_token: str,
        expires_at: float,
        failures_before: int,
        failures_after: int,
    ):
        """
        Feature: gemini-oauth-credential, Property 11: Consecutive Failure Tracking
        
        For any OAuth credential, a successful call between failure sequences SHALL
        reset the count, so subsequent failures start from 0.
        
        **Validates: Requirements 5.1, 5.2**
        """
        TokenCacheService.reset_instance()
        cache = TokenCacheService.get_instance()
        
        try:
            token_info = TokenInfo(
                access_token=access_token,
                refresh_token=credential_key,
                expires_at=expires_at,
            )
            
            async def run_test():
                await cache.set_token(credential_key, token_info)
                
                # Record first batch of failures
                for _ in range(failures_before):
                    cache.record_failed_call(credential_key)
                assert cache.get_failure_count(credential_key) == failures_before
                
                # Record success (resets count)
                cache.record_successful_call(credential_key)
                assert cache.get_failure_count(credential_key) == 0
                
                # Record second batch of failures
                for i in range(1, failures_after + 1):
                    cache.record_failed_call(credential_key)
                    assert cache.get_failure_count(credential_key) == i
                
                # Final count should be failures_after, not failures_before + failures_after
                assert cache.get_failure_count(credential_key) == failures_after
            
            asyncio.get_event_loop().run_until_complete(run_test())
        finally:
            cache.clear()
            TokenCacheService.reset_instance()


class TestFailureTrackingForNonExistentCredential:
    """
    Additional tests for edge cases with non-existent credentials
    """
    
    @given(credential_key=credential_key_strategy)
    @settings(max_examples=100)
    def test_failure_count_zero_for_nonexistent_credential(
        self,
        credential_key: str,
    ):
        """
        For any credential_key not in cache, get_failure_count SHALL return 0.
        """
        TokenCacheService.reset_instance()
        cache = TokenCacheService.get_instance()
        
        try:
            # No token set, should return 0
            assert cache.get_failure_count(credential_key) == 0
        finally:
            cache.clear()
            TokenCacheService.reset_instance()
    
    @given(credential_key=credential_key_strategy)
    @settings(max_examples=100)
    def test_record_failed_call_returns_zero_for_nonexistent(
        self,
        credential_key: str,
    ):
        """
        For any credential_key not in cache, record_failed_call SHALL return 0.
        """
        TokenCacheService.reset_instance()
        cache = TokenCacheService.get_instance()
        
        try:
            # No token set, should return 0
            result = cache.record_failed_call(credential_key)
            assert result == 0
        finally:
            cache.clear()
            TokenCacheService.reset_instance()
    
    @given(credential_key=credential_key_strategy)
    @settings(max_examples=100)
    def test_get_last_error_none_for_nonexistent(
        self,
        credential_key: str,
    ):
        """
        For any credential_key not in cache, get_last_error SHALL return None.
        """
        TokenCacheService.reset_instance()
        cache = TokenCacheService.get_instance()
        
        try:
            # No token set, should return None
            assert cache.get_last_error(credential_key) is None
        finally:
            cache.clear()
            TokenCacheService.reset_instance()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
