# test/test_token_cache_properties.py
"""
Property-Based Tests for Token Cache Service

**Property 6: API Call Uses Cached Token**
*For any* OAuth credential with a valid cached access_token, API calls through 
Gemini_Provider SHALL use the cached token without triggering a refresh.

**Property 7: Missing Cache Triggers Refresh**
*For any* OAuth credential without a cached access_token, attempting to get a token 
SHALL trigger a refresh operation using the stored refresh_token.

**Validates: Requirements 3.4, 3.5**
"""

import pytest
import asyncio
import time
from hypothesis import given, strategies as st, settings, assume
from typing import Optional
from unittest.mock import AsyncMock

from app.services.oauth.token_cache import (
    TokenCacheService,
    CachedToken,
    REFRESH_THRESHOLD,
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

# Strategy for expired expiration times (in the past)
expired_expires_at_strategy = st.floats(
    min_value=time.time() - 7200,  # Up to 2 hours in the past
    max_value=time.time() - 1,  # At least 1 second in the past
    allow_nan=False,
    allow_infinity=False,
)

# Strategy for expiring soon times (within 5 minutes)
# Use a function to generate fresh timestamps at test time
def get_expiring_soon_expires_at():
    """Generate a timestamp that's expiring soon (within 5 minutes but not expired)"""
    return st.floats(
        min_value=time.time() + 10,  # At least 10 seconds in the future
        max_value=time.time() + REFRESH_THRESHOLD - 10,  # Less than threshold - 10 seconds
        allow_nan=False,
        allow_infinity=False,
    )

expiring_soon_expires_at_strategy = st.builds(
    lambda: time.time() + 60  # 1 minute from now (within 5 minute threshold)
)


# ============================================================================
# Test Fixtures
# ============================================================================

@pytest.fixture
def token_cache():
    """Create a fresh TokenCacheService instance for each test"""
    # Reset singleton
    TokenCacheService.reset_instance()
    cache = TokenCacheService.get_instance()
    yield cache
    # Cleanup
    cache.clear()
    TokenCacheService.reset_instance()


# ============================================================================
# Property 6: API Call Uses Cached Token
# ============================================================================

class TestCachedTokenUsage:
    """
    Property 6: API Call Uses Cached Token
    
    Feature: gemini-oauth-credential
    Property 6: API Call Uses Cached Token
    
    *For any* OAuth credential with a valid cached access_token, API calls through 
    Gemini_Provider SHALL use the cached token without triggering a refresh.
    
    **Validates: Requirements 3.4**
    """
    
    @given(
        credential_key=credential_key_strategy,
        access_token=access_token_strategy,
        expires_at=valid_expires_at_strategy,
    )
    @settings(max_examples=100)
    def test_cached_token_returned_without_refresh(
        self,
        credential_key: str,
        access_token: str,
        expires_at: float,
    ):
        """
        Feature: gemini-oauth-credential, Property 6: API Call Uses Cached Token
        
        For any valid cached token, get_token SHALL return the cached access_token
        without calling the refresh callback.
        
        **Validates: Requirements 3.4**
        """
        # Reset singleton for each test
        TokenCacheService.reset_instance()
        cache = TokenCacheService.get_instance()
        
        try:
            # Track if refresh was called
            refresh_called = False
            
            async def mock_refresh(key: str) -> Optional[TokenInfo]:
                nonlocal refresh_called
                refresh_called = True
                return None
            
            cache.set_refresh_callback(mock_refresh)
            
            # Set up cached token
            token_info = TokenInfo(
                access_token=access_token,
                refresh_token=credential_key,
                expires_at=expires_at,
            )
            
            async def run_test():
                await cache.set_token(credential_key, token_info)
                
                # Get token
                result = await cache.get_token(credential_key)
                
                # Should return cached token
                assert result == access_token, "Should return cached access_token"
                
                # Refresh should NOT have been called
                assert not refresh_called, "Refresh should not be called for valid cached token"
            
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
    def test_multiple_gets_use_same_cached_token(
        self,
        credential_key: str,
        access_token: str,
        expires_at: float,
    ):
        """
        Feature: gemini-oauth-credential, Property 6: API Call Uses Cached Token
        
        For any valid cached token, multiple calls to get_token SHALL return 
        the same cached access_token.
        
        **Validates: Requirements 3.4**
        """
        TokenCacheService.reset_instance()
        cache = TokenCacheService.get_instance()
        
        try:
            refresh_count = 0
            
            async def mock_refresh(key: str) -> Optional[TokenInfo]:
                nonlocal refresh_count
                refresh_count += 1
                return None
            
            cache.set_refresh_callback(mock_refresh)
            
            token_info = TokenInfo(
                access_token=access_token,
                refresh_token=credential_key,
                expires_at=expires_at,
            )
            
            async def run_test():
                await cache.set_token(credential_key, token_info)
                
                # Multiple gets
                results = []
                for _ in range(5):
                    result = await cache.get_token(credential_key)
                    results.append(result)
                
                # All should return same token
                assert all(r == access_token for r in results), "All gets should return same token"
                
                # Refresh should never be called
                assert refresh_count == 0, "Refresh should not be called"
            
            asyncio.get_event_loop().run_until_complete(run_test())
        finally:
            cache.clear()
            TokenCacheService.reset_instance()


# ============================================================================
# Property 7: Missing Cache Triggers Refresh
# ============================================================================

class TestMissingCacheTriggersRefresh:
    """
    Property 7: Missing Cache Triggers Refresh
    
    Feature: gemini-oauth-credential
    Property 7: Missing Cache Triggers Refresh
    
    *For any* OAuth credential without a cached access_token, attempting to get a token 
    SHALL trigger a refresh operation using the stored refresh_token.
    
    **Validates: Requirements 3.5**
    """
    
    @given(
        credential_key=credential_key_strategy,
        new_access_token=access_token_strategy,
    )
    @settings(max_examples=100)
    def test_missing_cache_triggers_refresh(
        self,
        credential_key: str,
        new_access_token: str,
    ):
        """
        Feature: gemini-oauth-credential, Property 7: Missing Cache Triggers Refresh
        
        For any credential_key not in cache, get_token SHALL call the refresh callback.
        
        **Validates: Requirements 3.5**
        """
        TokenCacheService.reset_instance()
        cache = TokenCacheService.get_instance()
        
        try:
            refresh_called_with = None
            
            async def mock_refresh(key: str) -> Optional[TokenInfo]:
                nonlocal refresh_called_with
                refresh_called_with = key
                return TokenInfo(
                    access_token=new_access_token,
                    refresh_token=key,
                    expires_at=time.time() + 3600,
                )
            
            cache.set_refresh_callback(mock_refresh)
            
            async def run_test():
                # Cache is empty, get_token should trigger refresh
                result = await cache.get_token(credential_key)
                
                # Refresh should have been called with the credential_key
                assert refresh_called_with == credential_key, "Refresh should be called with credential_key"
                
                # Should return the new token
                assert result == new_access_token, "Should return refreshed token"
            
            asyncio.get_event_loop().run_until_complete(run_test())
        finally:
            cache.clear()
            TokenCacheService.reset_instance()
    
    @given(
        credential_key=credential_key_strategy,
        access_token=access_token_strategy,
        new_access_token=access_token_strategy,
        expires_at=expired_expires_at_strategy,
    )
    @settings(max_examples=100)
    def test_expired_cache_triggers_refresh(
        self,
        credential_key: str,
        access_token: str,
        new_access_token: str,
        expires_at: float,
    ):
        """
        Feature: gemini-oauth-credential, Property 7: Missing Cache Triggers Refresh
        
        For any expired cached token, get_token SHALL trigger a refresh operation.
        
        **Validates: Requirements 3.5**
        """
        assume(access_token != new_access_token)
        
        TokenCacheService.reset_instance()
        cache = TokenCacheService.get_instance()
        
        try:
            refresh_called = False
            
            async def mock_refresh(key: str) -> Optional[TokenInfo]:
                nonlocal refresh_called
                refresh_called = True
                return TokenInfo(
                    access_token=new_access_token,
                    refresh_token=key,
                    expires_at=time.time() + 3600,
                )
            
            cache.set_refresh_callback(mock_refresh)
            
            # Set up expired token
            token_info = TokenInfo(
                access_token=access_token,
                refresh_token=credential_key,
                expires_at=expires_at,  # Already expired
            )
            
            async def run_test():
                await cache.set_token(credential_key, token_info)
                
                # Get token - should trigger refresh because expired
                result = await cache.get_token(credential_key)
                
                # Refresh should have been called
                assert refresh_called, "Refresh should be called for expired token"
                
                # Should return the new token
                assert result == new_access_token, "Should return refreshed token"
            
            asyncio.get_event_loop().run_until_complete(run_test())
        finally:
            cache.clear()
            TokenCacheService.reset_instance()
    
    @given(credential_key=credential_key_strategy)
    @settings(max_examples=100)
    def test_refresh_failure_returns_none(self, credential_key: str):
        """
        Feature: gemini-oauth-credential, Property 7: Missing Cache Triggers Refresh
        
        For any credential_key where refresh fails, get_token SHALL return None.
        
        **Validates: Requirements 3.5**
        """
        TokenCacheService.reset_instance()
        cache = TokenCacheService.get_instance()
        
        try:
            async def mock_refresh_failure(key: str) -> Optional[TokenInfo]:
                return None  # Simulate refresh failure
            
            cache.set_refresh_callback(mock_refresh_failure)
            
            async def run_test():
                # Cache is empty, refresh will fail
                result = await cache.get_token(credential_key)
                
                # Should return None
                assert result is None, "Should return None when refresh fails"
            
            asyncio.get_event_loop().run_until_complete(run_test())
        finally:
            cache.clear()
            TokenCacheService.reset_instance()


# ============================================================================
# Additional Cache Behavior Tests
# ============================================================================

class TestCacheOperations:
    """
    Additional tests for cache operations
    """
    
    @given(
        credential_key=credential_key_strategy,
        access_token=access_token_strategy,
        expires_at=valid_expires_at_strategy,
    )
    @settings(max_examples=100)
    def test_set_and_get_cached_token(
        self,
        credential_key: str,
        access_token: str,
        expires_at: float,
    ):
        """
        Test that set_token and get_cached_token work correctly.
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
                
                cached = cache.get_cached_token(credential_key)
                
                assert cached is not None, "Cached token should exist"
                assert cached.access_token == access_token, "Access token should match"
                assert cached.expires_at == expires_at, "Expires at should match"
                assert cached.credential_key == credential_key, "Credential key should match"
            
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
    def test_remove_token(
        self,
        credential_key: str,
        access_token: str,
        expires_at: float,
    ):
        """
        Test that remove_token removes the cached token.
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
                
                # Verify it exists
                assert cache.get_cached_token(credential_key) is not None
                
                # Remove it
                await cache.remove_token(credential_key)
                
                # Verify it's gone
                assert cache.get_cached_token(credential_key) is None
            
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
    def test_record_successful_call_resets_failure_count(
        self,
        credential_key: str,
        access_token: str,
        expires_at: float,
    ):
        """
        Test that record_successful_call resets the failure count.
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
                cache.record_failed_call(credential_key)
                cache.record_failed_call(credential_key)
                
                cached = cache.get_cached_token(credential_key)
                assert cached.api_call_failure_count == 2
                
                # Record success
                cache.record_successful_call(credential_key)
                
                cached = cache.get_cached_token(credential_key)
                assert cached.api_call_failure_count == 0, "Failure count should be reset"
            
            asyncio.get_event_loop().run_until_complete(run_test())
        finally:
            cache.clear()
            TokenCacheService.reset_instance()


class TestCachedTokenStatus:
    """
    Tests for CachedToken status computation
    """
    
    @given(expires_at=valid_expires_at_strategy)
    @settings(max_examples=100)
    def test_valid_token_status(self, expires_at: float):
        """
        Test that tokens with expiration > 5 minutes have 'valid' status.
        """
        # Ensure expires_at is more than 5 minutes in the future
        assume(expires_at > time.time() + REFRESH_THRESHOLD)
        
        cached = CachedToken(
            credential_key="test_key",
            access_token="test_token",
            expires_at=expires_at,
        )
        
        assert cached.get_status() == "valid"
        assert not cached.is_expired()
        assert not cached.is_expiring_soon()
    
    @given(expires_at=expired_expires_at_strategy)
    @settings(max_examples=100)
    def test_expired_token_status(self, expires_at: float):
        """
        Test that tokens with expiration in the past have 'expired' status.
        """
        cached = CachedToken(
            credential_key="test_key",
            access_token="test_token",
            expires_at=expires_at,
        )
        
        assert cached.get_status() == "expired"
        assert cached.is_expired()
        assert cached.needs_refresh()
    
    def test_expiring_soon_token_status(self):
        """
        Test that tokens expiring within 5 minutes have 'expiring' status.
        """
        # Use a fixed offset to ensure the token is expiring soon but not expired
        expires_at = time.time() + 60  # 1 minute from now
        
        cached = CachedToken(
            credential_key="test_key",
            access_token="test_token",
            expires_at=expires_at,
        )
        
        assert cached.get_status() == "expiring"
        assert not cached.is_expired()
        assert cached.is_expiring_soon()
        assert cached.needs_refresh()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
