# test/test_token_masking_properties.py
"""
Property-Based Tests for Token Masking

**Property 15: Token Masking in Logs**
*For any* log message containing token values, the token SHALL be masked 
(e.g., showing only first/last few characters or replaced with asterisks).

**Validates: Requirements 7.4**
"""

import pytest
from hypothesis import given, strategies as st, settings, assume

from app.services.oauth.gemini import mask_token


# ============================================================================
# Strategies for generating test data
# ============================================================================

# Strategy for generating token-like strings (alphanumeric with some special chars)
token_strategy = st.text(
    alphabet=st.characters(
        whitelist_categories=('Lu', 'Ll', 'Nd'),
        whitelist_characters='-_.'
    ),
    min_size=0,
    max_size=500
)

# Strategy for realistic OAuth tokens (longer strings)
oauth_token_strategy = st.text(
    alphabet=st.characters(
        whitelist_categories=('Lu', 'Ll', 'Nd'),
        whitelist_characters='-_.'
    ),
    min_size=20,
    max_size=500
)

# Strategy for visible_chars parameter
visible_chars_strategy = st.integers(min_value=1, max_value=20)


# ============================================================================
# Property 15: Token Masking in Logs
# ============================================================================

class TestTokenMaskingProperties:
    """
    Property 15: Token Masking in Logs
    
    Feature: gemini-oauth-credential
    Property 15: Token Masking in Logs
    
    *For any* log message containing token values, the token SHALL be masked 
    (e.g., showing only first/last few characters or replaced with asterisks).
    
    **Validates: Requirements 7.4**
    """
    
    @given(
        token=oauth_token_strategy,
        visible_chars=visible_chars_strategy,
    )
    @settings(max_examples=100)
    def test_long_token_preserves_prefix_and_suffix(
        self,
        token: str,
        visible_chars: int,
    ):
        """
        Feature: gemini-oauth-credential, Property 15: Token Masking in Logs
        
        For any token longer than 2*visible_chars, mask_token SHALL preserve
        the first and last visible_chars characters.
        
        **Validates: Requirements 7.4**
        """
        assume(len(token) > visible_chars * 2)
        
        masked = mask_token(token, visible_chars)
        
        # Should start with first visible_chars characters
        assert masked.startswith(token[:visible_chars]), \
            f"Masked token should start with '{token[:visible_chars]}', got '{masked}'"
        
        # Should end with last visible_chars characters
        assert masked.endswith(token[-visible_chars:]), \
            f"Masked token should end with '{token[-visible_chars:]}', got '{masked}'"
    
    @given(
        token=oauth_token_strategy,
        visible_chars=visible_chars_strategy,
    )
    @settings(max_examples=100)
    def test_long_token_contains_ellipsis(
        self,
        token: str,
        visible_chars: int,
    ):
        """
        Feature: gemini-oauth-credential, Property 15: Token Masking in Logs
        
        For any token longer than 2*visible_chars, mask_token SHALL contain
        an ellipsis ("...") to indicate hidden content.
        
        **Validates: Requirements 7.4**
        """
        assume(len(token) > visible_chars * 2)
        
        masked = mask_token(token, visible_chars)
        
        assert "..." in masked, \
            f"Masked token should contain '...', got '{masked}'"
    
    @given(
        token=oauth_token_strategy,
        visible_chars=visible_chars_strategy,
    )
    @settings(max_examples=100)
    def test_long_token_hides_middle_content(
        self,
        token: str,
        visible_chars: int,
    ):
        """
        Feature: gemini-oauth-credential, Property 15: Token Masking in Logs
        
        For any token longer than 2*visible_chars, mask_token SHALL NOT expose
        any characters from the middle portion of the token.
        
        **Validates: Requirements 7.4**
        """
        assume(len(token) > visible_chars * 2)
        
        masked = mask_token(token, visible_chars)
        
        # The middle portion should not appear in the masked output
        middle_start = visible_chars
        middle_end = len(token) - visible_chars
        middle_portion = token[middle_start:middle_end]
        
        # The masked output should be: prefix + "..." + suffix
        # So the middle portion should not be present
        if len(middle_portion) > 3:  # Only check if middle is substantial
            # Check that the middle portion is not in the masked string
            # (excluding the prefix and suffix which might overlap)
            masked_middle = masked[visible_chars:-visible_chars] if len(masked) > visible_chars * 2 else masked
            assert middle_portion not in masked_middle, \
                f"Middle portion '{middle_portion}' should be hidden"
    
    @given(token=st.text(min_size=1, max_size=8))
    @settings(max_examples=100)
    def test_short_token_fully_masked(self, token: str):
        """
        Feature: gemini-oauth-credential, Property 15: Token Masking in Logs
        
        For any token with length <= 2*visible_chars (default 8), mask_token 
        SHALL return a string of asterisks with the same length.
        
        **Validates: Requirements 7.4**
        """
        masked = mask_token(token, visible_chars=4)
        
        # Short tokens should be fully masked with asterisks
        assert masked == "*" * len(token), \
            f"Short token should be fully masked, got '{masked}'"
    
    @given(
        token=token_strategy,
        visible_chars=visible_chars_strategy,
    )
    @settings(max_examples=100)
    def test_short_token_length_preserved(
        self,
        token: str,
        visible_chars: int,
    ):
        """
        Feature: gemini-oauth-credential, Property 15: Token Masking in Logs
        
        For any token with length <= 2*visible_chars, mask_token SHALL return
        a string of asterisks with the same length as the original token.
        
        **Validates: Requirements 7.4**
        """
        assume(0 < len(token) <= visible_chars * 2)
        
        masked = mask_token(token, visible_chars)
        
        assert len(masked) == len(token), \
            f"Masked length should equal original length {len(token)}, got {len(masked)}"
        assert all(c == '*' for c in masked), \
            f"All characters should be asterisks, got '{masked}'"
    
    @given(visible_chars=visible_chars_strategy)
    @settings(max_examples=100)
    def test_empty_token_returns_empty(self, visible_chars: int):
        """
        Feature: gemini-oauth-credential, Property 15: Token Masking in Logs
        
        For an empty token, mask_token SHALL return an empty string.
        
        **Validates: Requirements 7.4**
        """
        assert mask_token("", visible_chars) == "", \
            "Empty token should return empty string"
    
    @given(visible_chars=visible_chars_strategy)
    @settings(max_examples=100)
    def test_none_token_returns_empty(self, visible_chars: int):
        """
        Feature: gemini-oauth-credential, Property 15: Token Masking in Logs
        
        For a None token, mask_token SHALL return an empty string.
        
        **Validates: Requirements 7.4**
        """
        assert mask_token(None, visible_chars) == "", \
            "None token should return empty string"
    
    @given(
        token=oauth_token_strategy,
        visible_chars=st.integers(min_value=1, max_value=5),  # Limit visible_chars to ensure masked is shorter
    )
    @settings(max_examples=100)
    def test_masked_token_expected_length(
        self,
        token: str,
        visible_chars: int,
    ):
        """
        Feature: gemini-oauth-credential, Property 15: Token Masking in Logs
        
        For any token longer than 2*visible_chars, the masked token SHALL have
        a predictable length of 2*visible_chars + 3 (for the ellipsis).
        
        **Validates: Requirements 7.4**
        """
        assume(len(token) > visible_chars * 2)
        
        masked = mask_token(token, visible_chars)
        
        # Masked format: prefix (visible_chars) + "..." (3) + suffix (visible_chars)
        expected_length = visible_chars * 2 + 3
        
        assert len(masked) == expected_length, \
            f"Masked token should have length {expected_length}, got {len(masked)}"
    
    @given(
        token=oauth_token_strategy,
    )
    @settings(max_examples=100)
    def test_masked_token_deterministic(self, token: str):
        """
        Feature: gemini-oauth-credential, Property 15: Token Masking in Logs
        
        For any token, mask_token SHALL produce the same output when called
        multiple times with the same input.
        
        **Validates: Requirements 7.4**
        """
        masked1 = mask_token(token)
        masked2 = mask_token(token)
        
        assert masked1 == masked2, \
            "mask_token should be deterministic"
    
    @given(
        token1=oauth_token_strategy,
        token2=oauth_token_strategy,
        visible_chars=visible_chars_strategy,
    )
    @settings(max_examples=100)
    def test_different_tokens_different_masks(
        self,
        token1: str,
        token2: str,
        visible_chars: int,
    ):
        """
        Feature: gemini-oauth-credential, Property 15: Token Masking in Logs
        
        For any two different tokens (with different prefix or suffix),
        mask_token SHALL produce different masked outputs.
        
        **Validates: Requirements 7.4**
        """
        assume(len(token1) > visible_chars * 2)
        assume(len(token2) > visible_chars * 2)
        # Ensure tokens have different prefix or suffix
        assume(
            token1[:visible_chars] != token2[:visible_chars] or
            token1[-visible_chars:] != token2[-visible_chars:]
        )
        
        masked1 = mask_token(token1, visible_chars)
        masked2 = mask_token(token2, visible_chars)
        
        assert masked1 != masked2, \
            "Different tokens should produce different masked outputs"


class TestTokenMaskingEdgeCases:
    """
    Edge case tests for token masking
    
    **Validates: Requirements 7.4**
    """
    
    def test_mask_token_with_zero_visible_chars(self):
        """
        Feature: gemini-oauth-credential, Property 15: Token Masking in Logs
        
        When visible_chars is 0 or negative, mask_token SHALL use a minimum
        of 1 visible character.
        
        **Validates: Requirements 7.4**
        """
        token = "abcdefghij"
        
        # With 0 visible chars, should default to 1
        masked = mask_token(token, visible_chars=0)
        assert masked.startswith("a"), "Should show at least 1 char at start"
        assert masked.endswith("j"), "Should show at least 1 char at end"
    
    def test_mask_token_with_special_characters(self):
        """
        Feature: gemini-oauth-credential, Property 15: Token Masking in Logs
        
        mask_token SHALL handle tokens with special characters correctly.
        
        **Validates: Requirements 7.4**
        """
        token = "ya29.a0AfH6SMBx-test_token.xyz"
        masked = mask_token(token, visible_chars=4)
        
        assert masked.startswith("ya29"), "Should preserve prefix with special chars"
        assert masked.endswith(".xyz"), "Should preserve suffix with special chars"
        assert "..." in masked, "Should contain ellipsis"
    
    def test_mask_token_with_unicode(self):
        """
        Feature: gemini-oauth-credential, Property 15: Token Masking in Logs
        
        mask_token SHALL handle tokens with unicode characters correctly.
        
        **Validates: Requirements 7.4**
        """
        token = "token_with_中文_characters_测试"
        masked = mask_token(token, visible_chars=4)
        
        assert masked.startswith("toke"), "Should preserve prefix"
        assert masked.endswith("s_测试"), "Should preserve suffix with unicode"
        assert "..." in masked, "Should contain ellipsis"
    
    def test_mask_token_exact_boundary(self):
        """
        Feature: gemini-oauth-credential, Property 15: Token Masking in Logs
        
        For a token with length exactly 2*visible_chars, mask_token SHALL
        return all asterisks.
        
        **Validates: Requirements 7.4**
        """
        token = "12345678"  # Exactly 8 chars = 2 * 4
        masked = mask_token(token, visible_chars=4)
        
        assert masked == "********", \
            f"Token at boundary should be fully masked, got '{masked}'"
    
    def test_mask_token_one_char_over_boundary(self):
        """
        Feature: gemini-oauth-credential, Property 15: Token Masking in Logs
        
        For a token with length exactly 2*visible_chars + 1, mask_token SHALL
        show prefix and suffix with ellipsis.
        
        **Validates: Requirements 7.4**
        """
        token = "123456789"  # 9 chars = 2 * 4 + 1
        masked = mask_token(token, visible_chars=4)
        
        assert masked == "1234...6789", \
            f"Token just over boundary should be masked with ellipsis, got '{masked}'"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
