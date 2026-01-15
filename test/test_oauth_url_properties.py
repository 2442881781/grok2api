# test/test_oauth_url_properties.py
"""
Property-Based Tests for OAuth URL Generation

**Property 1: OAuth URL Generation Contains Required Parameters**
*For any* valid OAuth configuration (client_id, redirect_uri, scopes), the generated 
authorization URL SHALL contain all required OAuth 2.0 + PKCE parameters: client_id, 
redirect_uri, response_type, scope, state, code_challenge, and code_challenge_method.

**Validates: Requirements 1.1, 7.2**
"""

import pytest
from hypothesis import given, strategies as st, settings, assume
from urllib.parse import urlparse, parse_qs
from typing import List

from app.services.oauth.gemini import (
    GeminiOAuthService,
    OAuthConfig,
    OAuthState,
    TokenInfo,
    mask_token,
)


# ============================================================================
# Strategies for generating test data
# ============================================================================

# Strategy for valid client IDs (non-empty alphanumeric strings)
client_id_strategy = st.text(
    alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd'), whitelist_characters='-_.'),
    min_size=1,
    max_size=100
).filter(lambda x: x.strip())

# Strategy for valid client secrets
client_secret_strategy = st.text(
    alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd'), whitelist_characters='-_.'),
    min_size=1,
    max_size=100
).filter(lambda x: x.strip())

# Strategy for valid redirect URIs (must start with http:// or https://)
redirect_uri_strategy = st.one_of(
    st.just("http://localhost:8000/callback"),
    st.just("https://example.com/oauth/callback"),
    st.text(
        alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd'), whitelist_characters=':/.-_'),
        min_size=5,
        max_size=100
    ).map(lambda x: f"https://{x.replace('://', '').replace(':', '')}/callback" if x else "https://example.com/callback")
)

# Strategy for OAuth scopes (non-empty strings)
scope_strategy = st.text(
    alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd'), whitelist_characters=':/.-_'),
    min_size=1,
    max_size=100
).filter(lambda x: x.strip() and ' ' not in x)

# Strategy for lists of scopes
scopes_list_strategy = st.lists(
    scope_strategy,
    min_size=1,
    max_size=5
)


# ============================================================================
# Property 1: OAuth URL Generation Contains Required Parameters
# ============================================================================

class TestOAuthURLGeneration:
    """
    Property 1: OAuth URL Generation Contains Required Parameters
    
    Feature: gemini-oauth-credential
    Property 1: OAuth URL Generation Contains Required Parameters
    
    *For any* valid OAuth configuration (client_id, redirect_uri, scopes), the generated 
    authorization URL SHALL contain all required OAuth 2.0 + PKCE parameters.
    
    **Validates: Requirements 1.1, 7.2**
    """
    
    @given(
        client_id=client_id_strategy,
        client_secret=client_secret_strategy,
        redirect_uri=redirect_uri_strategy,
        scopes=scopes_list_strategy,
    )
    @settings(max_examples=100)
    def test_oauth_url_contains_required_params(
        self,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        scopes: List[str],
    ):
        """
        Feature: gemini-oauth-credential, Property 1: OAuth URL Generation Contains Required Parameters
        
        For any valid OAuth configuration, the generated authorization URL SHALL contain
        all required OAuth 2.0 + PKCE parameters.
        
        **Validates: Requirements 1.1, 7.2**
        """
        # Create config
        config = OAuthConfig(
            client_id=client_id,
            client_secret=client_secret,
            redirect_uri=redirect_uri,
            scopes=scopes,
        )
        
        # Create service
        service = GeminiOAuthService(config)
        
        # Generate auth URL
        auth_url, state = service.generate_auth_url()
        
        # Parse URL
        parsed = urlparse(auth_url)
        params = parse_qs(parsed.query)
        
        # Verify all required OAuth 2.0 parameters are present
        assert "client_id" in params, "Missing client_id parameter"
        assert "redirect_uri" in params, "Missing redirect_uri parameter"
        assert "response_type" in params, "Missing response_type parameter"
        assert "scope" in params, "Missing scope parameter"
        assert "state" in params, "Missing state parameter"
        
        # Verify PKCE parameters (Requirements: 7.2)
        assert "code_challenge" in params, "Missing code_challenge parameter"
        assert "code_challenge_method" in params, "Missing code_challenge_method parameter"
        
        # Verify parameter values
        assert params["client_id"][0] == client_id, "client_id mismatch"
        assert params["redirect_uri"][0] == redirect_uri, "redirect_uri mismatch"
        assert params["response_type"][0] == "code", "response_type should be 'code'"
        assert params["code_challenge_method"][0] == "S256", "code_challenge_method should be 'S256'"
        
        # Verify state matches returned state
        assert params["state"][0] == state, "state parameter mismatch"
        
        # Verify scopes are included
        scope_param = params["scope"][0]
        for scope in scopes:
            assert scope in scope_param, f"Missing scope: {scope}"
    
    @given(
        client_id=client_id_strategy,
        client_secret=client_secret_strategy,
        redirect_uri=redirect_uri_strategy,
    )
    @settings(max_examples=100)
    def test_code_challenge_is_valid_base64url(
        self,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
    ):
        """
        Feature: gemini-oauth-credential, Property 1: OAuth URL Generation Contains Required Parameters
        
        For any valid OAuth configuration, the code_challenge SHALL be a valid 
        Base64 URL encoded string (no padding).
        
        **Validates: Requirements 7.2**
        """
        config = OAuthConfig(
            client_id=client_id,
            client_secret=client_secret,
            redirect_uri=redirect_uri,
        )
        
        service = GeminiOAuthService(config)
        auth_url, _ = service.generate_auth_url()
        
        parsed = urlparse(auth_url)
        params = parse_qs(parsed.query)
        
        code_challenge = params["code_challenge"][0]
        
        # Base64 URL encoding uses only these characters (no padding '=')
        valid_chars = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")
        
        for char in code_challenge:
            assert char in valid_chars, f"Invalid character in code_challenge: {char}"
        
        # SHA256 produces 32 bytes, Base64 encodes to ~43 characters
        assert 40 <= len(code_challenge) <= 50, f"Unexpected code_challenge length: {len(code_challenge)}"
    
    @given(
        client_id=client_id_strategy,
        client_secret=client_secret_strategy,
        redirect_uri=redirect_uri_strategy,
    )
    @settings(max_examples=100)
    def test_state_is_unique_per_call(
        self,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
    ):
        """
        Feature: gemini-oauth-credential, Property 1: OAuth URL Generation Contains Required Parameters
        
        For any OAuth configuration, each call to generate_auth_url SHALL produce 
        a unique state parameter.
        
        **Validates: Requirements 7.3**
        """
        config = OAuthConfig(
            client_id=client_id,
            client_secret=client_secret,
            redirect_uri=redirect_uri,
        )
        
        service = GeminiOAuthService(config)
        
        # Generate multiple URLs
        states = set()
        for _ in range(5):
            _, state = service.generate_auth_url()
            states.add(state)
        
        # All states should be unique
        assert len(states) == 5, "States should be unique for each call"
    
    @given(
        client_id=client_id_strategy,
        client_secret=client_secret_strategy,
        redirect_uri=redirect_uri_strategy,
    )
    @settings(max_examples=100)
    def test_state_is_stored_for_validation(
        self,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
    ):
        """
        Feature: gemini-oauth-credential, Property 1: OAuth URL Generation Contains Required Parameters
        
        For any generated auth URL, the state SHALL be stored in pending states 
        for later validation.
        
        **Validates: Requirements 7.3**
        """
        config = OAuthConfig(
            client_id=client_id,
            client_secret=client_secret,
            redirect_uri=redirect_uri,
        )
        
        service = GeminiOAuthService(config)
        
        # Clear any existing states
        service.clear_pending_states()
        
        # Generate URL
        _, state = service.generate_auth_url()
        
        # State should be stored
        assert service.get_pending_state_count() == 1, "State should be stored"
        
        # Validate state should succeed
        oauth_state = service.validate_state(state)
        assert oauth_state.state == state, "Stored state should match"
        assert oauth_state.code_verifier, "code_verifier should be stored"


class TestPKCEGeneration:
    """
    Tests for PKCE code_verifier and code_challenge generation
    
    **Validates: Requirements 7.2**
    """
    
    @given(length=st.integers(min_value=43, max_value=128))
    @settings(max_examples=100)
    def test_code_verifier_length(self, length: int):
        """
        Feature: gemini-oauth-credential, Property 1: OAuth URL Generation Contains Required Parameters
        
        For any valid length, generate_code_verifier SHALL produce a string 
        of the specified length.
        
        **Validates: Requirements 7.2**
        """
        verifier = GeminiOAuthService.generate_code_verifier(length)
        assert len(verifier) == length, f"Expected length {length}, got {len(verifier)}"
    
    @given(st.data())
    @settings(max_examples=100)
    def test_code_verifier_is_url_safe(self, data):
        """
        Feature: gemini-oauth-credential, Property 1: OAuth URL Generation Contains Required Parameters
        
        For any generated code_verifier, it SHALL contain only URL-safe characters.
        
        **Validates: Requirements 7.2**
        """
        length = data.draw(st.integers(min_value=43, max_value=128))
        verifier = GeminiOAuthService.generate_code_verifier(length)
        
        # URL-safe Base64 characters
        valid_chars = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")
        
        for char in verifier:
            assert char in valid_chars, f"Invalid character in code_verifier: {char}"
    
    @given(
        verifier=st.text(
            alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_",
            min_size=43,
            max_size=128
        )
    )
    @settings(max_examples=100)
    def test_code_challenge_deterministic(self, verifier: str):
        """
        Feature: gemini-oauth-credential, Property 1: OAuth URL Generation Contains Required Parameters
        
        For any code_verifier, generate_code_challenge SHALL produce the same 
        code_challenge when called multiple times.
        
        **Validates: Requirements 7.2**
        """
        challenge1 = GeminiOAuthService.generate_code_challenge(verifier)
        challenge2 = GeminiOAuthService.generate_code_challenge(verifier)
        
        assert challenge1 == challenge2, "code_challenge should be deterministic"
    
    @given(
        verifier1=st.text(
            alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_",
            min_size=43,
            max_size=128
        ),
        verifier2=st.text(
            alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_",
            min_size=43,
            max_size=128
        ),
    )
    @settings(max_examples=100)
    def test_different_verifiers_produce_different_challenges(self, verifier1: str, verifier2: str):
        """
        Feature: gemini-oauth-credential, Property 1: OAuth URL Generation Contains Required Parameters
        
        For any two different code_verifiers, generate_code_challenge SHALL produce 
        different code_challenges (with high probability due to SHA256).
        
        **Validates: Requirements 7.2**
        """
        assume(verifier1 != verifier2)
        
        challenge1 = GeminiOAuthService.generate_code_challenge(verifier1)
        challenge2 = GeminiOAuthService.generate_code_challenge(verifier2)
        
        assert challenge1 != challenge2, "Different verifiers should produce different challenges"


class TestTokenMasking:
    """
    Tests for token masking utility
    
    **Validates: Requirements 7.4**
    """
    
    @given(
        token=st.text(min_size=10, max_size=200),
        visible_chars=st.integers(min_value=1, max_value=10),
    )
    @settings(max_examples=100)
    def test_mask_token_hides_middle(self, token: str, visible_chars: int):
        """
        Feature: gemini-oauth-credential, Property 15: Token Masking in Logs
        
        For any token longer than 2*visible_chars, mask_token SHALL hide 
        the middle portion.
        
        **Validates: Requirements 7.4**
        """
        assume(len(token) > visible_chars * 2)
        
        masked = mask_token(token, visible_chars)
        
        # Should start with first visible_chars
        assert masked.startswith(token[:visible_chars]), "Should preserve start"
        
        # Should end with last visible_chars
        assert masked.endswith(token[-visible_chars:]), "Should preserve end"
        
        # Should contain "..."
        assert "..." in masked, "Should contain ellipsis"
    
    @given(token=st.text(min_size=0, max_size=8))
    @settings(max_examples=100)
    def test_mask_token_short_tokens(self, token: str):
        """
        Feature: gemini-oauth-credential, Property 15: Token Masking in Logs
        
        For any token shorter than or equal to 2*visible_chars, mask_token 
        SHALL return all asterisks.
        
        **Validates: Requirements 7.4**
        """
        masked = mask_token(token, visible_chars=4)
        
        if len(token) <= 8:
            assert masked == "*" * len(token), "Short tokens should be fully masked"
    
    def test_mask_token_empty(self):
        """
        Feature: gemini-oauth-credential, Property 15: Token Masking in Logs
        
        For an empty token, mask_token SHALL return an empty string.
        
        **Validates: Requirements 7.4**
        """
        assert mask_token("") == "", "Empty token should return empty string"
        assert mask_token(None) == "", "None should return empty string"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
