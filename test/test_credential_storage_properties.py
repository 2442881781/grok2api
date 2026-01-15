# test/test_credential_storage_properties.py
"""
Property-Based Tests for Credential Storage

**Property 2: OAuth Credential Storage Round-Trip**
*For any* valid OAuth credential data (refresh_token, email, provider), storing and 
retrieving the credential SHALL preserve all data fields exactly.

**Property 9: Credential Deletion Removes Cache**
*For any* OAuth credential that is deleted, the corresponding TokenCache entry 
SHALL also be removed.

**Validates: Requirements 1.4, 1.6, 3.1, 4.4**
"""

import pytest
import asyncio
import time
from hypothesis import given, strategies as st, settings, assume
from typing import Optional
from unittest.mock import AsyncMock, MagicMock, patch

from app.core.credential_storage import (
    CredentialRecord,
    CREDENTIAL_TYPE_OAUTH,
    CREDENTIAL_TYPE_KEYS,
    CREDENTIAL_STATUS_ACTIVE,
    PROVIDER_GEMINI,
)
from app.services.token.manager_v2 import (
    CredentialManager,
    TokenType,
)
from app.services.oauth.token_cache import TokenCacheService
from app.services.oauth.gemini import TokenInfo


# ============================================================================
# Strategies for generating test data
# ============================================================================

# Strategy for refresh tokens (credential_key for OAuth)
refresh_token_strategy = st.text(
    alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd'), whitelist_characters='-_.'),
    min_size=10,
    max_size=100
).filter(lambda x: x.strip())

# Strategy for email addresses
email_strategy = st.emails()

# Strategy for notes
note_strategy = st.text(min_size=0, max_size=200)

# Strategy for tags
tag_strategy = st.lists(
    st.text(
        alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd'), whitelist_characters='-_'),
        min_size=1,
        max_size=20
    ).filter(lambda x: x.strip()),
    min_size=0,
    max_size=5
)

# Strategy for access tokens
access_token_strategy = st.text(
    alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd'), whitelist_characters='-_.'),
    min_size=10,
    max_size=200
).filter(lambda x: x.strip())

# Strategy for valid expiration times (in the future)
valid_expires_at_strategy = st.floats(
    min_value=time.time() + 600,
    max_value=time.time() + 7200,
    allow_nan=False,
    allow_infinity=False,
)


# ============================================================================
# Property 2: OAuth Credential Storage Round-Trip
# ============================================================================

class TestOAuthCredentialStorageRoundTrip:
    """
    Property 2: OAuth Credential Storage Round-Trip
    
    Feature: gemini-oauth-credential
    Property 2: OAuth Credential Storage Round-Trip
    
    *For any* valid OAuth credential data (refresh_token, email, provider), storing and 
    retrieving the credential SHALL preserve all data fields exactly.
    
    **Validates: Requirements 1.4, 1.6, 3.1**
    """
    
    @given(
        refresh_token=refresh_token_strategy,
        email=email_strategy,
        note=note_strategy,
        tags=tag_strategy,
    )
    @settings(max_examples=100)
    def test_create_oauth_credential_preserves_data(
        self,
        refresh_token: str,
        email: str,
        note: str,
        tags: list,
    ):
        """
        Feature: gemini-oauth-credential, Property 2: OAuth Credential Storage Round-Trip
        
        For any valid OAuth credential data, create_oauth_credential SHALL create
        a CredentialRecord with all fields correctly set.
        
        **Validates: Requirements 1.4, 1.6, 3.1**
        """
        # Create OAuth credential using factory method
        record = CredentialRecord.create_oauth_credential(
            provider=PROVIDER_GEMINI,
            refresh_token=refresh_token,
            email=email,
            note=note,
            tags=tags,
        )
        
        # Verify all fields are preserved
        assert record.provider == PROVIDER_GEMINI, "Provider should be gemini"
        assert record.credential_type == CREDENTIAL_TYPE_OAUTH, "Type should be oauth"
        assert record.credential_key == refresh_token, "credential_key should be refresh_token"
        assert record.account == email, "account should be email"
        assert record.note == note, "note should be preserved"
        assert record.tags == tags, "tags should be preserved"
        assert record.status == CREDENTIAL_STATUS_ACTIVE, "status should be active"
    
    @given(
        refresh_token=refresh_token_strategy,
        email=email_strategy,
    )
    @settings(max_examples=100)
    def test_is_oauth_returns_true_for_oauth_credentials(
        self,
        refresh_token: str,
        email: str,
    ):
        """
        Feature: gemini-oauth-credential, Property 2: OAuth Credential Storage Round-Trip
        
        For any OAuth credential, is_oauth() SHALL return True.
        
        **Validates: Requirements 3.1**
        """
        record = CredentialRecord.create_oauth_credential(
            provider=PROVIDER_GEMINI,
            refresh_token=refresh_token,
            email=email,
        )
        
        assert record.is_oauth() is True, "is_oauth() should return True for OAuth credentials"
    
    @given(
        refresh_token=refresh_token_strategy,
        email=email_strategy,
    )
    @settings(max_examples=100)
    def test_get_refresh_token_returns_credential_key(
        self,
        refresh_token: str,
        email: str,
    ):
        """
        Feature: gemini-oauth-credential, Property 2: OAuth Credential Storage Round-Trip
        
        For any OAuth credential, get_refresh_token() SHALL return the credential_key.
        
        **Validates: Requirements 1.4, 1.6**
        """
        record = CredentialRecord.create_oauth_credential(
            provider=PROVIDER_GEMINI,
            refresh_token=refresh_token,
            email=email,
        )
        
        assert record.get_refresh_token() == refresh_token, "get_refresh_token() should return credential_key"
    
    @given(
        refresh_token=refresh_token_strategy,
        email=email_strategy,
    )
    @settings(max_examples=100)
    def test_get_email_returns_account(
        self,
        refresh_token: str,
        email: str,
    ):
        """
        Feature: gemini-oauth-credential, Property 2: OAuth Credential Storage Round-Trip
        
        For any OAuth credential with email, get_email() SHALL return the account.
        
        **Validates: Requirements 1.6**
        """
        record = CredentialRecord.create_oauth_credential(
            provider=PROVIDER_GEMINI,
            refresh_token=refresh_token,
            email=email,
        )
        
        assert record.get_email() == email, "get_email() should return account"
    
    @given(
        refresh_token=refresh_token_strategy,
        email=email_strategy,
        note=note_strategy,
        tags=tag_strategy,
    )
    @settings(max_examples=100)
    def test_to_dict_round_trip(
        self,
        refresh_token: str,
        email: str,
        note: str,
        tags: list,
    ):
        """
        Feature: gemini-oauth-credential, Property 2: OAuth Credential Storage Round-Trip
        
        For any OAuth credential, to_dict() and from_dict() SHALL preserve all data.
        
        **Validates: Requirements 1.4, 1.6, 3.1**
        """
        # Create original record
        original = CredentialRecord.create_oauth_credential(
            provider=PROVIDER_GEMINI,
            refresh_token=refresh_token,
            email=email,
            note=note,
            tags=tags,
        )
        
        # Convert to dict and back
        data = original.to_dict()
        restored = CredentialRecord.from_dict(data)
        
        # Verify all fields are preserved
        assert restored.provider == original.provider
        assert restored.credential_type == original.credential_type
        assert restored.credential_key == original.credential_key
        assert restored.account == original.account
        assert restored.note == original.note
        assert restored.tags == original.tags
        assert restored.status == original.status
        assert restored.is_oauth() == original.is_oauth()


# ============================================================================
# Property 9: Credential Deletion Removes Cache
# ============================================================================

class TestCredentialDeletionRemovesCache:
    """
    Property 9: Credential Deletion Removes Cache
    
    Feature: gemini-oauth-credential
    Property 9: Credential Deletion Removes Cache
    
    *For any* OAuth credential that is deleted, the corresponding TokenCache entry 
    SHALL also be removed.
    
    **Validates: Requirements 4.4**
    """
    
    @given(
        refresh_token=refresh_token_strategy,
        access_token=access_token_strategy,
        expires_at=valid_expires_at_strategy,
    )
    @settings(max_examples=100)
    def test_delete_oauth_token_removes_cache(
        self,
        refresh_token: str,
        access_token: str,
        expires_at: float,
    ):
        """
        Feature: gemini-oauth-credential, Property 9: Credential Deletion Removes Cache
        
        For any OAuth credential deletion, the TokenCache entry SHALL be removed.
        
        **Validates: Requirements 4.4**
        """
        # Reset singletons
        TokenCacheService.reset_instance()
        
        # Create a fresh CredentialManager instance for testing
        manager = CredentialManager.__new__(CredentialManager)
        manager._storage = None
        manager._initialized = True
        
        # Create mock storage
        mock_storage = AsyncMock()
        mock_storage.delete_batch = AsyncMock(return_value=1)
        manager._storage = mock_storage
        
        # Set up token cache with a token
        cache = TokenCacheService.get_instance()
        token_info = TokenInfo(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_at=expires_at,
        )
        
        async def run_test():
            # Add token to cache
            await cache.set_token(refresh_token, token_info)
            
            # Verify token is in cache
            assert cache.get_cached_token(refresh_token) is not None, "Token should be in cache"
            
            # Delete the OAuth credential
            await manager.delete_token(
                provider=PROVIDER_GEMINI,
                token_type=TokenType.OAUTH,
                tokens=[refresh_token],
            )
            
            # Verify token is removed from cache
            assert cache.get_cached_token(refresh_token) is None, "Token should be removed from cache"
        
        try:
            asyncio.get_event_loop().run_until_complete(run_test())
        finally:
            cache.clear()
            TokenCacheService.reset_instance()
    
    @given(
        refresh_tokens=st.lists(refresh_token_strategy, min_size=1, max_size=5, unique=True),
        access_token=access_token_strategy,
        expires_at=valid_expires_at_strategy,
    )
    @settings(max_examples=50)
    def test_delete_multiple_oauth_tokens_removes_all_cache_entries(
        self,
        refresh_tokens: list,
        access_token: str,
        expires_at: float,
    ):
        """
        Feature: gemini-oauth-credential, Property 9: Credential Deletion Removes Cache
        
        For any batch OAuth credential deletion, all corresponding TokenCache entries 
        SHALL be removed.
        
        **Validates: Requirements 4.4**
        """
        # Reset singletons
        TokenCacheService.reset_instance()
        
        # Create a fresh CredentialManager instance for testing
        manager = CredentialManager.__new__(CredentialManager)
        manager._storage = None
        manager._initialized = True
        
        # Create mock storage
        mock_storage = AsyncMock()
        mock_storage.delete_batch = AsyncMock(return_value=len(refresh_tokens))
        manager._storage = mock_storage
        
        # Set up token cache
        cache = TokenCacheService.get_instance()
        
        async def run_test():
            # Add all tokens to cache
            for rt in refresh_tokens:
                token_info = TokenInfo(
                    access_token=f"{access_token}_{rt[:5]}",
                    refresh_token=rt,
                    expires_at=expires_at,
                )
                await cache.set_token(rt, token_info)
            
            # Verify all tokens are in cache
            for rt in refresh_tokens:
                assert cache.get_cached_token(rt) is not None, f"Token {rt[:10]}... should be in cache"
            
            # Delete all OAuth credentials
            await manager.delete_token(
                provider=PROVIDER_GEMINI,
                token_type=TokenType.OAUTH,
                tokens=refresh_tokens,
            )
            
            # Verify all tokens are removed from cache
            for rt in refresh_tokens:
                assert cache.get_cached_token(rt) is None, f"Token {rt[:10]}... should be removed from cache"
        
        try:
            asyncio.get_event_loop().run_until_complete(run_test())
        finally:
            cache.clear()
            TokenCacheService.reset_instance()
    
    @given(
        api_key=refresh_token_strategy,
    )
    @settings(max_examples=100)
    def test_delete_non_oauth_token_does_not_affect_cache(
        self,
        api_key: str,
    ):
        """
        Feature: gemini-oauth-credential, Property 9: Credential Deletion Removes Cache
        
        For any non-OAuth credential deletion, TokenCache SHALL NOT be affected.
        
        **Validates: Requirements 4.4**
        """
        # Reset singletons
        TokenCacheService.reset_instance()
        
        # Create a fresh CredentialManager instance for testing
        manager = CredentialManager.__new__(CredentialManager)
        manager._storage = None
        manager._initialized = True
        
        # Create mock storage
        mock_storage = AsyncMock()
        mock_storage.delete_batch = AsyncMock(return_value=1)
        manager._storage = mock_storage
        
        # Set up token cache with a different token
        cache = TokenCacheService.get_instance()
        other_token = "other_refresh_token_12345"
        token_info = TokenInfo(
            access_token="other_access_token",
            refresh_token=other_token,
            expires_at=time.time() + 3600,
        )
        
        async def run_test():
            # Add a token to cache (not the one being deleted)
            await cache.set_token(other_token, token_info)
            
            # Verify token is in cache
            assert cache.get_cached_token(other_token) is not None
            
            # Delete a KEYS credential (not OAuth)
            await manager.delete_token(
                provider=PROVIDER_GEMINI,
                token_type=TokenType.KEYS,
                tokens=[api_key],
            )
            
            # Verify the other token is still in cache
            assert cache.get_cached_token(other_token) is not None, "Other token should still be in cache"
        
        try:
            asyncio.get_event_loop().run_until_complete(run_test())
        finally:
            cache.clear()
            TokenCacheService.reset_instance()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
