# test/test_token_refresh_properties.py
"""
Property-Based Tests for Token Refresh

**Property 3: Token Expiration Triggers Refresh**
*For any* cached token with expiration time within 5 minutes of current time, 
the Token_Cache SHALL mark it as needing refresh and trigger the refresh process.

**Property 4: Token Cache Update After Refresh**
*For any* successful token refresh operation, the Token_Cache SHALL contain 
the new access_token with an expiration time greater than the previous expiration time.

**Property 5: Credential Status After Refresh Failures**
*For any* OAuth credential that fails token refresh 3 consecutive times, 
the credential status SHALL be updated to "失效".

**Validates: Requirements 2.2, 2.3, 2.5**
"""

import pytest
import asyncio
import time
from hypothesis import given, strategies as st, settings, assume
from typing import Optional

from app.services.oauth.token_cache import (
    TokenCacheService,
    CachedToken,
    REFRESH_THRESHOLD,
    CONSECUTIVE_FAILURE_THRESHOLD,
)
from app.services.oauth.gemini import TokenInfo, OAuthException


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

# Strategy for expiring soon times (within 5 minutes)
expiring_soon_expires_at_strategy = st.floats(
    min_value=time.time() + 1,  # At least 1 second in the future
    max_value=time.time() + REFRESH_THRESHOLD - 1,  # Less than threshold
    allow_nan=False,
    allow_infinity=False,
)

# Strategy for expired times
expired_expires_at_strategy = st.floats(
    min_value=time.time() - 7200,  # Up to 2 hours in the past
    max_value=time.time() - 1,  # At least 1 second in the past
    allow_nan=False,
    allow_infinity=False,
)

# Strategy for valid (not expiring soon) times
valid_expires_at_strategy = st.floats(
    min_value=time.time() + REFRESH_THRESHOLD + 60,  # More than threshold + 1 minute
    max_value=time.time() + 7200,  # Up to 2 hours in the future
    allow_nan=False,
    allow_infinity=False,
)


# ============================================================================
# Property 3: Token Expiration Triggers Refresh
# ============================================================================

class TestTokenExpirationTriggersRefresh:
    """
    Property 3: Token Expiration Triggers Refresh
    
    Feature: gemini-oauth-credential
    Property 3: Token Expiration Triggers Refresh
    
    *For any* cached token with expiration time within 5 minutes of current time, 
    the Token_Cache SHALL mark it as needing refresh and trigger the refresh process.
    
    **Validates: Requirements 2.2**
    """
    
    @given(
        credential_key=credential_key_strategy,
        access_token=access_token_strategy,
        expires_at=expiring_soon_expires_at_strategy,
    )
    @settings(max_examples=100)
    def test_expiring_soon_token_needs_refresh(
        self,
        credential_key: str,
        access_token: str,
        expires_at: float,
    ):
        """
        Feature: gemini-oauth-credential, Property 3: Token Expiration Triggers Refresh
        
        For any token expiring within 5 minutes, needs_refresh() SHALL return True.
        
        **Validates: Requirements 2.2**
        """
        cached = CachedToken(
            credential_key=credential_key,
            access_token=access_token,
            expires_at=expires_at,
        )
        
        assert cached.needs_refresh(REFRESH_THRESHOLD), \
            "Token expiring within threshold should need refresh"
        assert cached.is_expiring_soon(REFRESH_THRESHOLD), \
            "Token should be marked as expiring soon"
    
    @given(
        credential_key=credential_key_strategy,
        access_token=access_token_strategy,
        expires_at=expired_expires_at_strategy,
    )
    @settings(max_examples=100)
    def test_expired_token_needs_refresh(
        self,
        credential_key: str,
        access_token: str,
        expires_at: float,
    ):
        """
        Feature: gemini-oauth-credential, Property 3: Token Expiration Triggers Refresh
        
        For any expired token, needs_refresh() SHALL return True.
        
        **Validates: Requirements 2.2**
        """
        cached = CachedToken(
            credential_key=credential_key,
            access_token=access_token,
            expires_at=expires_at,
        )
        
        assert cached.needs_refresh(REFRESH_THRESHOLD), \
            "Expired token should need refresh"
        assert cached.is_expired(), \
            "Token should be marked as expired"
    
    @given(
        credential_key=credential_key_strategy,
        access_token=access_token_strategy,
        new_access_token=access_token_strategy,
        expires_at=expiring_soon_expires_at_strategy,
    )
    @settings(max_examples=100)
    def test_expiring_token_triggers_refresh_on_check(
        self,
        credential_key: str,
        access_token: str,
        new_access_token: str,
        expires_at: float,
    ):
        """
        Feature: gemini-oauth-credential, Property 3: Token Expiration Triggers Refresh
        
        For any token expiring within 5 minutes, _check_and_refresh_all SHALL 
        trigger a refresh operation.
        
        **Validates: Requirements 2.2**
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
            
            # Set up expiring token
            token_info = TokenInfo(
                access_token=access_token,
                refresh_token=credential_key,
                expires_at=expires_at,
            )
            
            async def run_test():
                await cache.set_token(credential_key, token_info)
                
                # Run check and refresh
                await cache._check_and_refresh_all()
                
                # Refresh should have been called
                assert refresh_called, "Refresh should be triggered for expiring token"
            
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
    def test_valid_token_does_not_trigger_refresh(
        self,
        credential_key: str,
        access_token: str,
        expires_at: float,
    ):
        """
        Feature: gemini-oauth-credential, Property 3: Token Expiration Triggers Refresh
        
        For any token NOT expiring within 5 minutes, _check_and_refresh_all SHALL NOT 
        trigger a refresh operation.
        
        **Validates: Requirements 2.2**
        """
        TokenCacheService.reset_instance()
        cache = TokenCacheService.get_instance()
        
        try:
            refresh_called = False
            
            async def mock_refresh(key: str) -> Optional[TokenInfo]:
                nonlocal refresh_called
                refresh_called = True
                return None
            
            cache.set_refresh_callback(mock_refresh)
            
            # Set up valid (not expiring) token
            token_info = TokenInfo(
                access_token=access_token,
                refresh_token=credential_key,
                expires_at=expires_at,
            )
            
            async def run_test():
                await cache.set_token(credential_key, token_info)
                
                # Run check and refresh
                await cache._check_and_refresh_all()
                
                # Refresh should NOT have been called
                assert not refresh_called, "Refresh should not be triggered for valid token"
            
            asyncio.get_event_loop().run_until_complete(run_test())
        finally:
            cache.clear()
            TokenCacheService.reset_instance()


# ============================================================================
# Property 4: Token Cache Update After Refresh
# ============================================================================

class TestTokenCacheUpdateAfterRefresh:
    """
    Property 4: Token Cache Update After Refresh
    
    Feature: gemini-oauth-credential
    Property 4: Token Cache Update After Refresh
    
    *For any* successful token refresh operation, the Token_Cache SHALL contain 
    the new access_token with an expiration time greater than the previous expiration time.
    
    **Validates: Requirements 2.3**
    """
    
    @given(
        credential_key=credential_key_strategy,
        old_access_token=access_token_strategy,
        new_access_token=access_token_strategy,
        old_expires_at=expired_expires_at_strategy,
    )
    @settings(max_examples=100)
    def test_cache_updated_after_successful_refresh(
        self,
        credential_key: str,
        old_access_token: str,
        new_access_token: str,
        old_expires_at: float,
    ):
        """
        Feature: gemini-oauth-credential, Property 4: Token Cache Update After Refresh
        
        For any successful refresh, the cache SHALL contain the new access_token.
        
        **Validates: Requirements 2.3**
        """
        assume(old_access_token != new_access_token)
        
        TokenCacheService.reset_instance()
        cache = TokenCacheService.get_instance()
        
        try:
            new_expires_at = time.time() + 3600  # 1 hour from now
            
            async def mock_refresh(key: str) -> Optional[TokenInfo]:
                return TokenInfo(
                    access_token=new_access_token,
                    refresh_token=key,
                    expires_at=new_expires_at,
                )
            
            cache.set_refresh_callback(mock_refresh)
            
            # Set up old expired token
            old_token_info = TokenInfo(
                access_token=old_access_token,
                refresh_token=credential_key,
                expires_at=old_expires_at,
            )
            
            async def run_test():
                await cache.set_token(credential_key, old_token_info)
                
                # Trigger refresh by getting token (expired token triggers refresh)
                result = await cache.get_token(credential_key)
                
                # Should return new token
                assert result == new_access_token, "Should return new access_token"
                
                # Cache should be updated
                cached = cache.get_cached_token(credential_key)
                assert cached is not None, "Cache should contain token"
                assert cached.access_token == new_access_token, "Cache should have new access_token"
                assert cached.expires_at == new_expires_at, "Cache should have new expires_at"
            
            asyncio.get_event_loop().run_until_complete(run_test())
        finally:
            cache.clear()
            TokenCacheService.reset_instance()
    
    @given(
        credential_key=credential_key_strategy,
        old_access_token=access_token_strategy,
        new_access_token=access_token_strategy,
        old_expires_at=expiring_soon_expires_at_strategy,
    )
    @settings(max_examples=100)
    def test_new_expiration_greater_than_old(
        self,
        credential_key: str,
        old_access_token: str,
        new_access_token: str,
        old_expires_at: float,
    ):
        """
        Feature: gemini-oauth-credential, Property 4: Token Cache Update After Refresh
        
        For any successful refresh, the new expiration time SHALL be greater 
        than the previous expiration time.
        
        **Validates: Requirements 2.3**
        """
        assume(old_access_token != new_access_token)
        
        TokenCacheService.reset_instance()
        cache = TokenCacheService.get_instance()
        
        try:
            new_expires_at = time.time() + 3600  # 1 hour from now
            
            async def mock_refresh(key: str) -> Optional[TokenInfo]:
                return TokenInfo(
                    access_token=new_access_token,
                    refresh_token=key,
                    expires_at=new_expires_at,
                )
            
            cache.set_refresh_callback(mock_refresh)
            
            # Set up old expiring token
            old_token_info = TokenInfo(
                access_token=old_access_token,
                refresh_token=credential_key,
                expires_at=old_expires_at,
            )
            
            async def run_test():
                await cache.set_token(credential_key, old_token_info)
                
                # Get old expiration
                old_cached = cache.get_cached_token(credential_key)
                old_exp = old_cached.expires_at
                
                # Trigger refresh
                await cache._check_and_refresh_all()
                
                # Get new expiration
                new_cached = cache.get_cached_token(credential_key)
                new_exp = new_cached.expires_at
                
                # New expiration should be greater
                assert new_exp > old_exp, \
                    f"New expiration ({new_exp}) should be greater than old ({old_exp})"
            
            asyncio.get_event_loop().run_until_complete(run_test())
        finally:
            cache.clear()
            TokenCacheService.reset_instance()
    
    @given(
        credential_key=credential_key_strategy,
        old_access_token=access_token_strategy,
        new_access_token=access_token_strategy,
    )
    @settings(max_examples=100)
    def test_failure_count_reset_after_successful_refresh(
        self,
        credential_key: str,
        old_access_token: str,
        new_access_token: str,
    ):
        """
        Feature: gemini-oauth-credential, Property 4: Token Cache Update After Refresh
        
        For any successful refresh, the failure count SHALL be reset to 0.
        
        **Validates: Requirements 2.3**
        """
        assume(old_access_token != new_access_token)
        
        TokenCacheService.reset_instance()
        cache = TokenCacheService.get_instance()
        
        try:
            async def mock_refresh(key: str) -> Optional[TokenInfo]:
                return TokenInfo(
                    access_token=new_access_token,
                    refresh_token=key,
                    expires_at=time.time() + 3600,
                )
            
            cache.set_refresh_callback(mock_refresh)
            
            # Set up token with some failures
            old_token_info = TokenInfo(
                access_token=old_access_token,
                refresh_token=credential_key,
                expires_at=time.time() - 100,  # Expired
            )
            
            async def run_test():
                await cache.set_token(credential_key, old_token_info)
                
                # Simulate some failures
                cached = cache.get_cached_token(credential_key)
                cached.refresh_failure_count = 2
                
                # Trigger refresh
                await cache.get_token(credential_key)
                
                # Failure count should be reset
                cached = cache.get_cached_token(credential_key)
                assert cached.refresh_failure_count == 0, \
                    "Failure count should be reset after successful refresh"
            
            asyncio.get_event_loop().run_until_complete(run_test())
        finally:
            cache.clear()
            TokenCacheService.reset_instance()


# ============================================================================
# Property 5: Credential Status After Refresh Failures
# ============================================================================

class TestCredentialStatusAfterRefreshFailures:
    """
    Property 5: Credential Status After Refresh Failures
    
    Feature: gemini-oauth-credential
    Property 5: Credential Status After Refresh Failures
    
    *For any* OAuth credential that fails token refresh 3 consecutive times, 
    the credential status SHALL be updated to "失效".
    
    **Validates: Requirements 2.5**
    """
    
    @given(
        credential_key=credential_key_strategy,
        access_token=access_token_strategy,
    )
    @settings(max_examples=100, deadline=None)  # Disable deadline due to retry delays
    def test_consecutive_failures_marks_credential_invalid(
        self,
        credential_key: str,
        access_token: str,
    ):
        """
        Feature: gemini-oauth-credential, Property 5: Credential Status After Refresh Failures
        
        For any credential with 3 consecutive refresh failures, the mark_invalid_callback 
        SHALL be called.
        
        **Validates: Requirements 2.5**
        """
        TokenCacheService.reset_instance()
        cache = TokenCacheService.get_instance()
        
        try:
            marked_invalid_key = None
            
            # Use a callback that returns None (simulates failure without retry delays)
            async def mock_refresh_failure(key: str) -> Optional[TokenInfo]:
                return None  # Return None to simulate failure without exception
            
            async def mock_mark_invalid(key: str) -> None:
                nonlocal marked_invalid_key
                marked_invalid_key = key
            
            cache.set_refresh_callback(mock_refresh_failure)
            cache.set_mark_invalid_callback(mock_mark_invalid)
            
            # Set up expired token
            token_info = TokenInfo(
                access_token=access_token,
                refresh_token=credential_key,
                expires_at=time.time() - 100,  # Expired
            )
            
            async def run_test():
                await cache.set_token(credential_key, token_info)
                
                # Set failure count to threshold - 1
                cached = cache.get_cached_token(credential_key)
                cached.refresh_failure_count = CONSECUTIVE_FAILURE_THRESHOLD - 1
                
                # Trigger one more refresh failure
                result = await cache.get_token(credential_key)
                
                # Should return None (refresh failed)
                assert result is None, "Should return None when refresh fails"
                
                # mark_invalid_callback should have been called
                assert marked_invalid_key == credential_key, \
                    "mark_invalid_callback should be called after consecutive failures"
            
            asyncio.get_event_loop().run_until_complete(run_test())
        finally:
            cache.clear()
            TokenCacheService.reset_instance()
    
    @given(
        credential_key=credential_key_strategy,
        access_token=access_token_strategy,
    )
    @settings(max_examples=100)
    def test_failure_count_increments_on_refresh_failure(
        self,
        credential_key: str,
        access_token: str,
    ):
        """
        Feature: gemini-oauth-credential, Property 5: Credential Status After Refresh Failures
        
        For any refresh failure, the failure count SHALL increment by 1.
        
        **Validates: Requirements 2.5**
        """
        TokenCacheService.reset_instance()
        cache = TokenCacheService.get_instance()
        
        try:
            async def mock_refresh_failure(key: str) -> Optional[TokenInfo]:
                return None  # Simulate failure
            
            cache.set_refresh_callback(mock_refresh_failure)
            
            # Set up expired token
            token_info = TokenInfo(
                access_token=access_token,
                refresh_token=credential_key,
                expires_at=time.time() - 100,  # Expired
            )
            
            async def run_test():
                await cache.set_token(credential_key, token_info)
                
                initial_count = cache.get_cached_token(credential_key).refresh_failure_count
                
                # Trigger refresh failure
                await cache.get_token(credential_key)
                
                # Failure count should increment
                new_count = cache.get_cached_token(credential_key).refresh_failure_count
                assert new_count == initial_count + 1, \
                    f"Failure count should increment from {initial_count} to {initial_count + 1}"
            
            asyncio.get_event_loop().run_until_complete(run_test())
        finally:
            cache.clear()
            TokenCacheService.reset_instance()
    
    @given(
        credential_key=credential_key_strategy,
        access_token=access_token_strategy,
    )
    @settings(max_examples=100)
    def test_permanent_error_stops_retry(
        self,
        credential_key: str,
        access_token: str,
    ):
        """
        Feature: gemini-oauth-credential, Property 5: Credential Status After Refresh Failures
        
        For any permanent error (invalid_grant), retries SHALL stop immediately.
        
        **Validates: Requirements 2.5**
        """
        TokenCacheService.reset_instance()
        cache = TokenCacheService.get_instance()
        
        try:
            refresh_call_count = 0
            
            async def mock_refresh_permanent_failure(key: str) -> Optional[TokenInfo]:
                nonlocal refresh_call_count
                refresh_call_count += 1
                raise OAuthException(
                    message="Invalid grant",
                    error_code="OAUTH_REFRESH_FAILED",
                    details={"is_permanent": True}
                )
            
            cache.set_refresh_callback(mock_refresh_permanent_failure)
            
            # Set up expired token
            token_info = TokenInfo(
                access_token=access_token,
                refresh_token=credential_key,
                expires_at=time.time() - 100,  # Expired
            )
            
            async def run_test():
                await cache.set_token(credential_key, token_info)
                
                # Trigger refresh
                result = await cache.get_token(credential_key)
                
                # Should return None
                assert result is None, "Should return None for permanent error"
                
                # Should only call refresh once (no retries for permanent errors)
                assert refresh_call_count == 1, \
                    f"Should only call refresh once for permanent error, called {refresh_call_count} times"
            
            asyncio.get_event_loop().run_until_complete(run_test())
        finally:
            cache.clear()
            TokenCacheService.reset_instance()
    
    @given(
        credential_key=credential_key_strategy,
        access_token=access_token_strategy,
        failure_count=st.integers(min_value=0, max_value=CONSECUTIVE_FAILURE_THRESHOLD - 2),
    )
    @settings(max_examples=100)
    def test_below_threshold_does_not_mark_invalid(
        self,
        credential_key: str,
        access_token: str,
        failure_count: int,
    ):
        """
        Feature: gemini-oauth-credential, Property 5: Credential Status After Refresh Failures
        
        For any credential with fewer than 3 consecutive failures, the credential 
        SHALL NOT be marked as invalid.
        
        **Validates: Requirements 2.5**
        """
        TokenCacheService.reset_instance()
        cache = TokenCacheService.get_instance()
        
        try:
            marked_invalid = False
            
            async def mock_refresh_failure(key: str) -> Optional[TokenInfo]:
                return None  # Simulate failure
            
            async def mock_mark_invalid(key: str) -> None:
                nonlocal marked_invalid
                marked_invalid = True
            
            cache.set_refresh_callback(mock_refresh_failure)
            cache.set_mark_invalid_callback(mock_mark_invalid)
            
            # Set up expired token
            token_info = TokenInfo(
                access_token=access_token,
                refresh_token=credential_key,
                expires_at=time.time() - 100,  # Expired
            )
            
            async def run_test():
                await cache.set_token(credential_key, token_info)
                
                # Set failure count below threshold
                cached = cache.get_cached_token(credential_key)
                cached.refresh_failure_count = failure_count
                
                # Trigger one more refresh failure
                await cache.get_token(credential_key)
                
                # Should NOT mark as invalid (still below threshold)
                assert not marked_invalid, \
                    f"Should not mark invalid with {failure_count + 1} failures (threshold is {CONSECUTIVE_FAILURE_THRESHOLD})"
            
            asyncio.get_event_loop().run_until_complete(run_test())
        finally:
            cache.clear()
            TokenCacheService.reset_instance()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
