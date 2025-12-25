# test/test_token_manager.py
"""
Property-Based Tests for Token Pool Provider Isolation

**Property 12: Token Pool Provider Isolation**
*For any* token added to a specific Provider's pool, it SHALL only be returned 
when querying that Provider's tokens, not when querying other Providers.

**Validates: Requirements 12.1, 12.2, 12.4**
"""

import pytest
import asyncio
import tempfile
import shutil
from pathlib import Path
from hypothesis import given, strategies as st, settings, assume
from typing import List, Dict, Any

from app.services.token.manager import (
    TokenManager,
    TokenType,
    TokenStatus,
    PROVIDER_TOKEN_TYPES,
    DEFAULT_TOKEN_DATA,
)


# ============================================================================
# Strategies for generating test data
# ============================================================================

# Strategy for provider names
provider_name_strategy = st.sampled_from(list(PROVIDER_TOKEN_TYPES.keys()))

# Strategy for two different providers
two_different_providers_strategy = st.tuples(
    provider_name_strategy,
    provider_name_strategy
).filter(lambda x: x[0] != x[1])

# Strategy for token strings (non-empty, alphanumeric with some special chars)
token_strategy = st.text(
    alphabet=st.characters(
        whitelist_categories=('Lu', 'Ll', 'Nd'),
        whitelist_characters='-_.'
    ),
    min_size=10,
    max_size=100
).filter(lambda x: x.strip() and len(x.strip()) >= 10)

# Strategy for list of tokens
token_list_strategy = st.lists(
    token_strategy,
    min_size=1,
    max_size=5,
    unique=True
)

# Strategy for tags
tags_strategy = st.lists(
    st.text(
        alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd')),
        min_size=1,
        max_size=20
    ).filter(lambda x: x.strip()),
    min_size=0,
    max_size=5,
    unique=True
)

# Strategy for notes
note_strategy = st.text(max_size=200)


# ============================================================================
# Fixtures
# ============================================================================

@pytest.fixture
def temp_token_file():
    """Create a temporary directory for token file"""
    temp_dir = tempfile.mkdtemp()
    yield Path(temp_dir) / "token.json"
    shutil.rmtree(temp_dir, ignore_errors=True)


@pytest.fixture
def fresh_token_manager(temp_token_file):
    """Create a fresh TokenManager instance for each test"""
    # Reset singleton
    TokenManager._instance = None
    
    manager = TokenManager()
    manager.token_file = temp_token_file
    manager.token_data = manager._get_default_data()
    
    yield manager
    
    # Cleanup
    TokenManager._instance = None


def run_async(coro):
    """Helper to run async code in sync tests"""
    return asyncio.get_event_loop().run_until_complete(coro)


# ============================================================================
# Property 12: Token Pool Provider Isolation Tests
# ============================================================================

class TestTokenPoolProviderIsolation:
    """
    Property 12: Token Pool Provider Isolation
    
    Feature: multi-provider-architecture
    Property 12: Token Pool Provider Isolation
    
    *For any* token added to a specific Provider's pool, it SHALL only be returned 
    when querying that Provider's tokens, not when querying other Providers.
    
    **Validates: Requirements 12.1, 12.2, 12.4**
    """
    
    @given(
        provider=provider_name_strategy,
        tokens=token_list_strategy
    )
    @settings(max_examples=100)
    def test_tokens_only_in_added_provider(
        self, 
        provider: str, 
        tokens: List[str]
    ):
        """
        For any tokens added to a provider, they SHALL only appear in that 
        provider's token pool.
        """
        # Reset singleton and create fresh manager
        TokenManager._instance = None
        manager = TokenManager()
        manager.token_data = manager._get_default_data()
        
        try:
            # Get the appropriate token type for this provider
            token_types = PROVIDER_TOKEN_TYPES.get(provider, [])
            assume(len(token_types) > 0)
            token_type = token_types[0]
            
            # Add tokens to the provider
            run_async(manager.add_token(provider, token_type, tokens))
            
            # Verify tokens are in the correct provider
            provider_tokens = manager.get_tokens_by_provider(provider)
            assert token_type.value in provider_tokens
            
            for token in tokens:
                token = token.strip()
                assert token in provider_tokens[token_type.value], \
                    f"Token '{token[:20]}...' not found in provider '{provider}'"
            
            # Verify tokens are NOT in other providers
            for other_provider in PROVIDER_TOKEN_TYPES.keys():
                if other_provider != provider:
                    other_tokens = manager.get_tokens_by_provider(other_provider)
                    for token in tokens:
                        token = token.strip()
                        for type_data in other_tokens.values():
                            assert token not in type_data, \
                                f"Token '{token[:20]}...' found in wrong provider '{other_provider}'"
        finally:
            TokenManager._instance = None
    
    @given(
        providers=two_different_providers_strategy,
        tokens1=token_list_strategy,
        tokens2=token_list_strategy
    )
    @settings(max_examples=100)
    def test_different_providers_have_isolated_pools(
        self,
        providers: tuple,
        tokens1: List[str],
        tokens2: List[str]
    ):
        """
        For any two different providers, adding tokens to one SHALL NOT affect 
        the other's token pool.
        """
        provider1, provider2 = providers
        
        # Ensure tokens are different
        tokens1_set = set(t.strip() for t in tokens1)
        tokens2_set = set(t.strip() for t in tokens2)
        assume(len(tokens1_set & tokens2_set) == 0)
        
        # Reset singleton and create fresh manager
        TokenManager._instance = None
        manager = TokenManager()
        manager.token_data = manager._get_default_data()
        
        try:
            # Get token types
            types1 = PROVIDER_TOKEN_TYPES.get(provider1, [])
            types2 = PROVIDER_TOKEN_TYPES.get(provider2, [])
            assume(len(types1) > 0 and len(types2) > 0)
            
            type1 = types1[0]
            type2 = types2[0]
            
            # Add tokens to both providers
            run_async(manager.add_token(provider1, type1, tokens1))
            run_async(manager.add_token(provider2, type2, tokens2))
            
            # Verify isolation
            p1_tokens = manager.get_tokens_by_provider(provider1)
            p2_tokens = manager.get_tokens_by_provider(provider2)
            
            # Provider 1 should have its tokens
            for token in tokens1:
                token = token.strip()
                assert token in p1_tokens.get(type1.value, {}), \
                    f"Token not found in provider1"
            
            # Provider 2 should have its tokens
            for token in tokens2:
                token = token.strip()
                assert token in p2_tokens.get(type2.value, {}), \
                    f"Token not found in provider2"
            
            # Provider 1 should NOT have provider 2's tokens
            for token in tokens2:
                token = token.strip()
                for type_data in p1_tokens.values():
                    assert token not in type_data, \
                        f"Provider2's token found in provider1"
            
            # Provider 2 should NOT have provider 1's tokens
            for token in tokens1:
                token = token.strip()
                for type_data in p2_tokens.values():
                    assert token not in type_data, \
                        f"Provider1's token found in provider2"
        finally:
            TokenManager._instance = None
    
    @given(
        provider=provider_name_strategy,
        tokens=token_list_strategy
    )
    @settings(max_examples=100)
    def test_get_tokens_flat_includes_provider_field(
        self,
        provider: str,
        tokens: List[str]
    ):
        """
        For any token in the flat list, it SHALL include the correct provider field.
        """
        TokenManager._instance = None
        manager = TokenManager()
        manager.token_data = manager._get_default_data()
        
        try:
            token_types = PROVIDER_TOKEN_TYPES.get(provider, [])
            assume(len(token_types) > 0)
            token_type = token_types[0]
            
            run_async(manager.add_token(provider, token_type, tokens))
            
            # Get flat list filtered by provider
            flat_tokens = manager.get_tokens_flat(provider=provider)
            
            # All tokens should have the correct provider field
            for token_info in flat_tokens:
                assert token_info['provider'] == provider
                assert 'token_type' in token_info
                assert 'token' in token_info
        finally:
            TokenManager._instance = None
    
    @given(
        provider=provider_name_strategy,
        tokens=token_list_strategy
    )
    @settings(max_examples=100)
    def test_token_count_by_provider(
        self,
        provider: str,
        tokens: List[str]
    ):
        """
        For any provider, get_token_count SHALL return the correct count 
        for that provider only.
        """
        TokenManager._instance = None
        manager = TokenManager()
        manager.token_data = manager._get_default_data()
        
        try:
            token_types = PROVIDER_TOKEN_TYPES.get(provider, [])
            assume(len(token_types) > 0)
            token_type = token_types[0]
            
            # Get initial count
            initial_counts = manager.get_token_count()
            initial_count = initial_counts.get(provider, 0)
            
            # Add tokens
            unique_tokens = list(set(t.strip() for t in tokens if t.strip()))
            run_async(manager.add_token(provider, token_type, unique_tokens))
            
            # Verify count increased for this provider
            new_counts = manager.get_token_count()
            new_count = new_counts.get(provider, 0)
            
            assert new_count == initial_count + len(unique_tokens), \
                f"Expected {initial_count + len(unique_tokens)}, got {new_count}"
            
            # Verify other providers' counts unchanged
            for other_provider in PROVIDER_TOKEN_TYPES.keys():
                if other_provider != provider:
                    assert new_counts.get(other_provider, 0) == initial_counts.get(other_provider, 0), \
                        f"Other provider '{other_provider}' count changed unexpectedly"
        finally:
            TokenManager._instance = None
    
    @given(
        provider=provider_name_strategy,
        tokens=token_list_strategy
    )
    @settings(max_examples=100)
    def test_delete_token_only_affects_target_provider(
        self,
        provider: str,
        tokens: List[str]
    ):
        """
        For any token deleted from a provider, it SHALL only be removed from 
        that provider's pool.
        """
        TokenManager._instance = None
        manager = TokenManager()
        manager.token_data = manager._get_default_data()
        
        try:
            token_types = PROVIDER_TOKEN_TYPES.get(provider, [])
            assume(len(token_types) > 0)
            token_type = token_types[0]
            
            # Add tokens
            run_async(manager.add_token(provider, token_type, tokens))
            
            # Delete first token
            token_to_delete = tokens[0].strip()
            run_async(manager.delete_token(provider, token_type, [token_to_delete]))
            
            # Verify token is deleted from this provider
            provider_tokens = manager.get_tokens_by_provider(provider)
            assert token_to_delete not in provider_tokens.get(token_type.value, {}), \
                "Deleted token still exists in provider"
            
            # Verify remaining tokens still exist
            for token in tokens[1:]:
                token = token.strip()
                assert token in provider_tokens.get(token_type.value, {}), \
                    f"Non-deleted token '{token[:20]}...' was removed"
        finally:
            TokenManager._instance = None


class TestTokenManagerDataMigration:
    """Test data migration from old format to new format"""
    
    def test_migrate_old_format_to_new(self):
        """
        Old format data SHALL be migrated to new multi-provider format.
        """
        TokenManager._instance = None
        manager = TokenManager()
        
        try:
            # Simulate old format data
            old_data = {
                "ssoNormal": {
                    "test_token_1": {
                        "createdTime": 1234567890,
                        "status": "active",
                    }
                },
                "ssoSuper": {
                    "test_token_2": {
                        "createdTime": 1234567891,
                        "status": "active",
                    }
                }
            }
            
            # Migrate
            new_data = manager._migrate_data(old_data)
            
            # Verify structure
            assert "grok" in new_data
            assert "ssoNormal" in new_data["grok"]
            assert "ssoSuper" in new_data["grok"]
            assert "test_token_1" in new_data["grok"]["ssoNormal"]
            assert "test_token_2" in new_data["grok"]["ssoSuper"]
            
            # Verify other providers exist
            assert "openai" in new_data
            assert "claude" in new_data
            assert "gemini" in new_data
        finally:
            TokenManager._instance = None
    
    def test_new_format_preserved(self):
        """
        New format data SHALL be preserved without modification.
        """
        TokenManager._instance = None
        manager = TokenManager()
        
        try:
            # New format data
            new_data = {
                "grok": {
                    "ssoNormal": {"token1": {"status": "active"}},
                    "ssoSuper": {}
                },
                "openai": {
                    "keys": {"key1": {"status": "active"}}
                },
                "claude": {"keys": {}},
                "gemini": {"keys": {}}
            }
            
            # Migrate (should preserve)
            result = manager._migrate_data(new_data)
            
            # Verify preserved
            assert result["grok"]["ssoNormal"]["token1"]["status"] == "active"
            assert result["openai"]["keys"]["key1"]["status"] == "active"
        finally:
            TokenManager._instance = None


class TestTokenManagerOperations:
    """Test basic token manager operations"""
    
    @given(
        provider=provider_name_strategy,
        token=token_strategy,
        tags=tags_strategy
    )
    @settings(max_examples=100)
    def test_update_token_tags(
        self,
        provider: str,
        token: str,
        tags: List[str]
    ):
        """
        Updating token tags SHALL only affect the specified token.
        """
        TokenManager._instance = None
        manager = TokenManager()
        manager.token_data = manager._get_default_data()
        
        try:
            token_types = PROVIDER_TOKEN_TYPES.get(provider, [])
            assume(len(token_types) > 0)
            token_type = token_types[0]
            
            # Add token
            run_async(manager.add_token(provider, token_type, [token]))
            
            # Update tags
            run_async(manager.update_token_tags(provider, token_type, token.strip(), tags))
            
            # Verify tags updated
            provider_tokens = manager.get_tokens_by_provider(provider)
            token_data = provider_tokens[token_type.value][token.strip()]
            
            expected_tags = [t.strip() for t in tags if t.strip()]
            assert token_data['tags'] == expected_tags
        finally:
            TokenManager._instance = None
    
    @given(
        provider=provider_name_strategy,
        token=token_strategy,
        note=note_strategy
    )
    @settings(max_examples=100)
    def test_update_token_note(
        self,
        provider: str,
        token: str,
        note: str
    ):
        """
        Updating token note SHALL only affect the specified token.
        """
        TokenManager._instance = None
        manager = TokenManager()
        manager.token_data = manager._get_default_data()
        
        try:
            token_types = PROVIDER_TOKEN_TYPES.get(provider, [])
            assume(len(token_types) > 0)
            token_type = token_types[0]
            
            # Add token
            run_async(manager.add_token(provider, token_type, [token]))
            
            # Update note
            run_async(manager.update_token_note(provider, token_type, token.strip(), note))
            
            # Verify note updated
            provider_tokens = manager.get_tokens_by_provider(provider)
            token_data = provider_tokens[token_type.value][token.strip()]
            
            assert token_data['note'] == note.strip()
        finally:
            TokenManager._instance = None
    
    def test_get_supported_providers(self):
        """
        get_supported_providers SHALL return all configured providers.
        """
        TokenManager._instance = None
        manager = TokenManager()
        
        try:
            providers = manager.get_supported_providers()
            
            assert 'grok' in providers
            assert 'openai' in providers
            assert 'claude' in providers
            assert 'gemini' in providers
        finally:
            TokenManager._instance = None
    
    @given(provider=provider_name_strategy)
    @settings(max_examples=100)
    def test_get_token_types_for_provider(self, provider: str):
        """
        get_token_types_for_provider SHALL return correct types for each provider.
        """
        TokenManager._instance = None
        manager = TokenManager()
        
        try:
            types = manager.get_token_types_for_provider(provider)
            expected = PROVIDER_TOKEN_TYPES.get(provider, [])
            
            assert types == expected
        finally:
            TokenManager._instance = None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
