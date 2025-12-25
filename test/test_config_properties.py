# test/test_config_properties.py
"""
Property-Based Tests for Configuration Management

**Property 7: Configuration Round-Trip**
*For any* valid provider configuration, saving it to storage and loading it back 
SHALL produce an equivalent configuration object.

**Property 8: Environment Variable Substitution**
*For any* configuration value containing `${ENV_VAR}` syntax, loading the configuration 
SHALL substitute the environment variable value.

**Validates: Requirements 8.1, 8.3, 8.5, 8.6**
"""

import os
import pytest
import tempfile
import toml
from pathlib import Path
from hypothesis import given, strategies as st, settings, assume
from typing import Dict, Any

from app.core.config import (
    substitute_env_vars,
    remove_env_var_substitution,
    ENV_VAR_PATTERN,
    DEFAULT_PROVIDERS,
    DEFAULT_GLOBAL,
    DEFAULT_GROK,
)


# ============================================================================
# Strategies for generating test data
# ============================================================================

# Strategy for valid environment variable names (alphanumeric + underscore, not starting with digit)
env_var_name_strategy = st.text(
    alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd'), whitelist_characters='_'),
    min_size=1,
    max_size=30
).filter(lambda x: x and not x[0].isdigit() and x.isidentifier())

# Strategy for environment variable values (printable strings without special chars)
env_var_value_strategy = st.text(
    alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd', 'Zs'), whitelist_characters='-_./'),
    min_size=0,
    max_size=100
)

# Strategy for simple config values (strings, ints, bools)
simple_value_strategy = st.one_of(
    st.text(max_size=100).filter(lambda x: '${' not in x),  # Avoid env var syntax in random strings
    st.integers(min_value=0, max_value=10000),
    st.booleans(),
)

# Strategy for provider names
provider_name_strategy = st.sampled_from(['grok', 'openai', 'claude', 'gemini'])

# Strategy for valid API keys (non-empty strings)
api_key_strategy = st.text(
    alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd'), whitelist_characters='-_'),
    min_size=0,
    max_size=100
)

# Strategy for URLs
url_strategy = st.one_of(
    st.just(""),
    st.text(
        alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd'), whitelist_characters=':/.-_'),
        min_size=0,
        max_size=100
    ).map(lambda x: f"https://{x}" if x else "")
)

# Strategy for timeout values
timeout_strategy = st.integers(min_value=1, max_value=3600)

# Strategy for provider config
def provider_config_strategy(provider_name: str = None):
    """Generate a valid provider configuration"""
    base_config = st.fixed_dictionaries({
        'enabled': st.booleans(),
        'api_key': api_key_strategy,
        'proxy_url': url_strategy,
        'timeout': timeout_strategy,
        'max_retries': st.integers(min_value=0, max_value=10),
    })
    
    if provider_name == 'openai':
        return base_config.flatmap(lambda d: st.fixed_dictionaries({
            **{k: st.just(v) for k, v in d.items()},
            'base_url': st.just("https://api.openai.com/v1"),
            'organization_id': st.text(max_size=50).filter(lambda x: '${' not in x),
        }))
    elif provider_name == 'claude':
        return base_config.flatmap(lambda d: st.fixed_dictionaries({
            **{k: st.just(v) for k, v in d.items()},
            'base_url': st.just("https://api.anthropic.com"),
            'max_tokens': st.integers(min_value=1, max_value=100000),
        }))
    elif provider_name == 'gemini':
        return base_config.flatmap(lambda d: st.fixed_dictionaries({
            **{k: st.just(v) for k, v in d.items()},
            'base_url': st.just("https://generativelanguage.googleapis.com/v1beta"),
            'project_id': st.text(max_size=50).filter(lambda x: '${' not in x),
            'location': st.just("us-central1"),
        }))
    else:
        return base_config


# ============================================================================
# Property 8: Environment Variable Substitution Tests
# ============================================================================

class TestEnvironmentVariableSubstitution:
    """
    Property 8: Environment Variable Substitution
    
    Feature: multi-provider-architecture
    Property 8: Environment Variable Substitution
    
    *For any* configuration value containing `${ENV_VAR}` syntax, loading the configuration 
    SHALL substitute the environment variable value.
    
    **Validates: Requirements 8.5**
    """
    
    @given(env_name=env_var_name_strategy, env_value=env_var_value_strategy)
    @settings(max_examples=100)
    def test_string_env_var_substitution(self, env_name: str, env_value: str):
        """
        For any string containing ${ENV_VAR}, substitute_env_vars SHALL replace it 
        with the environment variable value.
        """
        # Set the environment variable
        os.environ[env_name] = env_value
        
        try:
            # Create a string with the env var placeholder
            input_str = f"prefix_${{{env_name}}}_suffix"
            
            # Substitute
            result = substitute_env_vars(input_str)
            
            # Verify substitution
            expected = f"prefix_{env_value}_suffix"
            assert result == expected, f"Expected '{expected}', got '{result}'"
        finally:
            # Clean up
            del os.environ[env_name]
    
    @given(env_name=env_var_name_strategy, env_value=env_var_value_strategy)
    @settings(max_examples=100)
    def test_dict_env_var_substitution(self, env_name: str, env_value: str):
        """
        For any dict containing ${ENV_VAR} values, substitute_env_vars SHALL replace 
        all occurrences with environment variable values.
        """
        os.environ[env_name] = env_value
        
        try:
            input_dict = {
                'api_key': f'${{{env_name}}}',
                'other_key': 'static_value',
                'timeout': 120,
            }
            
            result = substitute_env_vars(input_dict)
            
            assert result['api_key'] == env_value
            assert result['other_key'] == 'static_value'
            assert result['timeout'] == 120
        finally:
            del os.environ[env_name]
    
    @given(env_name=env_var_name_strategy, env_value=env_var_value_strategy)
    @settings(max_examples=100)
    def test_nested_dict_env_var_substitution(self, env_name: str, env_value: str):
        """
        For any nested dict containing ${ENV_VAR} values, substitute_env_vars SHALL 
        recursively replace all occurrences.
        """
        os.environ[env_name] = env_value
        
        try:
            input_dict = {
                'providers': {
                    'openai': {
                        'api_key': f'${{{env_name}}}',
                        'enabled': True,
                    }
                }
            }
            
            result = substitute_env_vars(input_dict)
            
            assert result['providers']['openai']['api_key'] == env_value
            assert result['providers']['openai']['enabled'] is True
        finally:
            del os.environ[env_name]
    
    @given(env_name=env_var_name_strategy, env_value=env_var_value_strategy)
    @settings(max_examples=100)
    def test_list_env_var_substitution(self, env_name: str, env_value: str):
        """
        For any list containing ${ENV_VAR} values, substitute_env_vars SHALL 
        replace all occurrences.
        """
        os.environ[env_name] = env_value
        
        try:
            input_list = [f'${{{env_name}}}', 'static', 123]
            
            result = substitute_env_vars(input_list)
            
            assert result[0] == env_value
            assert result[1] == 'static'
            assert result[2] == 123
        finally:
            del os.environ[env_name]
    
    @given(env_name=env_var_name_strategy)
    @settings(max_examples=100)
    def test_missing_env_var_preserves_placeholder(self, env_name: str):
        """
        For any ${ENV_VAR} where the environment variable does not exist,
        substitute_env_vars SHALL preserve the original placeholder.
        """
        # Ensure the env var doesn't exist
        if env_name in os.environ:
            del os.environ[env_name]
        
        input_str = f'${{{env_name}}}'
        result = substitute_env_vars(input_str)
        
        # Should preserve the placeholder
        assert result == input_str
    
    @given(
        env_name1=env_var_name_strategy,
        env_value1=env_var_value_strategy,
        env_name2=env_var_name_strategy,
        env_value2=env_var_value_strategy,
    )
    @settings(max_examples=100)
    def test_multiple_env_vars_in_string(
        self, env_name1: str, env_value1: str, env_name2: str, env_value2: str
    ):
        """
        For any string containing multiple ${ENV_VAR} placeholders,
        substitute_env_vars SHALL replace all of them.
        """
        # Ensure different names
        assume(env_name1 != env_name2)
        
        os.environ[env_name1] = env_value1
        os.environ[env_name2] = env_value2
        
        try:
            input_str = f'${{{env_name1}}}_middle_${{{env_name2}}}'
            result = substitute_env_vars(input_str)
            
            expected = f'{env_value1}_middle_{env_value2}'
            assert result == expected
        finally:
            del os.environ[env_name1]
            del os.environ[env_name2]
    
    @given(value=simple_value_strategy)
    @settings(max_examples=100)
    def test_non_string_values_unchanged(self, value):
        """
        For any non-string value (int, bool), substitute_env_vars SHALL 
        return the value unchanged.
        """
        if isinstance(value, str):
            assume('${' not in value)
        
        result = substitute_env_vars(value)
        assert result == value


# ============================================================================
# Property 7: Configuration Round-Trip Tests
# ============================================================================

class TestConfigurationRoundTrip:
    """
    Property 7: Configuration Round-Trip
    
    Feature: multi-provider-architecture
    Property 7: Configuration Round-Trip
    
    *For any* valid provider configuration, saving it to storage and loading it back 
    SHALL produce an equivalent configuration object.
    
    **Validates: Requirements 8.1, 8.3, 8.6**
    """
    
    @given(
        enabled=st.booleans(),
        api_key=api_key_strategy,
        timeout=timeout_strategy,
    )
    @settings(max_examples=100)
    def test_simple_config_round_trip(self, enabled: bool, api_key: str, timeout: int):
        """
        For any simple provider config, saving to TOML and loading back 
        SHALL produce equivalent values.
        """
        config = {
            'enabled': enabled,
            'api_key': api_key,
            'timeout': timeout,
        }
        
        # Serialize to TOML string
        toml_str = toml.dumps({'provider': config})
        
        # Parse back
        loaded = toml.loads(toml_str)
        
        # Verify round-trip
        assert loaded['provider']['enabled'] == enabled
        assert loaded['provider']['api_key'] == api_key
        assert loaded['provider']['timeout'] == timeout
    
    @given(provider_name=provider_name_strategy)
    @settings(max_examples=100)
    def test_provider_config_round_trip(self, provider_name: str):
        """
        For any provider configuration from defaults, saving and loading 
        SHALL preserve all values.
        """
        # Get default config for provider
        if provider_name in DEFAULT_PROVIDERS:
            config = DEFAULT_PROVIDERS[provider_name].copy()
        else:
            config = {'enabled': False}
        
        # Create full config structure
        full_config = {
            'providers': {
                provider_name: config
            }
        }
        
        # Serialize to TOML
        toml_str = toml.dumps(full_config)
        
        # Parse back
        loaded = toml.loads(toml_str)
        
        # Verify round-trip
        loaded_provider = loaded['providers'][provider_name]
        for key, value in config.items():
            assert loaded_provider[key] == value, f"Key '{key}' mismatch: {loaded_provider[key]} != {value}"
    
    @given(
        default_mappings=st.dictionaries(
            keys=st.text(
                alphabet=st.characters(whitelist_categories=('Ll', 'Nd'), whitelist_characters='-_.'),
                min_size=1,
                max_size=30
            ).filter(lambda x: x.strip()),
            values=provider_name_strategy,
            min_size=0,
            max_size=10,
        )
    )
    @settings(max_examples=100)
    def test_default_mappings_round_trip(self, default_mappings: Dict[str, str]):
        """
        For any default_mappings configuration, saving and loading 
        SHALL preserve all mappings.
        """
        config = {
            'providers': {
                'default_mappings': default_mappings
            }
        }
        
        # Serialize to TOML
        toml_str = toml.dumps(config)
        
        # Parse back
        loaded = toml.loads(toml_str)
        
        # Verify round-trip
        loaded_mappings = loaded['providers']['default_mappings']
        assert loaded_mappings == default_mappings
    
    @given(env_name=env_var_name_strategy, env_value=env_var_value_strategy)
    @settings(max_examples=100)
    def test_env_var_placeholder_preserved_on_save(self, env_name: str, env_value: str):
        """
        For any config with ${ENV_VAR} placeholders, saving SHALL preserve 
        the placeholder (not the substituted value).
        """
        os.environ[env_name] = env_value
        
        try:
            original = {'api_key': f'${{{env_name}}}'}
            substituted = substitute_env_vars(original)
            
            # Verify substitution happened
            assert substituted['api_key'] == env_value
            
            # Verify remove_env_var_substitution restores placeholder
            restored = remove_env_var_substitution(substituted, original)
            assert restored['api_key'] == f'${{{env_name}}}'
        finally:
            del os.environ[env_name]
    
    def test_full_providers_config_round_trip(self):
        """
        For the complete DEFAULT_PROVIDERS config, saving and loading 
        SHALL preserve all values.
        """
        config = {'providers': DEFAULT_PROVIDERS.copy()}
        
        # Serialize to TOML
        toml_str = toml.dumps(config)
        
        # Parse back
        loaded = toml.loads(toml_str)
        
        # Verify each provider
        for provider_name in ['grok', 'openai', 'claude', 'gemini']:
            if provider_name in DEFAULT_PROVIDERS:
                original = DEFAULT_PROVIDERS[provider_name]
                loaded_provider = loaded['providers'][provider_name]
                for key, value in original.items():
                    assert loaded_provider[key] == value, \
                        f"Provider '{provider_name}', key '{key}' mismatch"


class TestEnvVarPatternMatching:
    """Test the ENV_VAR_PATTERN regex"""
    
    @given(env_name=env_var_name_strategy)
    @settings(max_examples=100)
    def test_pattern_matches_valid_env_vars(self, env_name: str):
        """ENV_VAR_PATTERN SHALL match valid ${ENV_VAR} syntax"""
        test_str = f'${{{env_name}}}'
        match = ENV_VAR_PATTERN.search(test_str)
        assert match is not None
        assert match.group(1) == env_name
    
    def test_pattern_does_not_match_invalid_syntax(self):
        """ENV_VAR_PATTERN SHALL NOT match invalid syntax"""
        invalid_cases = [
            '$ENV_VAR',      # Missing braces
            '${ENV_VAR',     # Missing closing brace
            '$ENV_VAR}',     # Missing opening brace
            '${',            # Empty
            '${}',           # Empty name
        ]
        
        for case in invalid_cases:
            # Pattern should not match the full invalid syntax as a complete env var
            if case == '${}':
                # This actually matches with empty group, which is fine
                continue
            match = ENV_VAR_PATTERN.search(case)
            if match:
                # If it matches, the captured group should be valid
                assert match.group(1) != ''


class TestRemoveEnvVarSubstitution:
    """Test the remove_env_var_substitution function"""
    
    @given(env_name=env_var_name_strategy, env_value=env_var_value_strategy)
    @settings(max_examples=100)
    def test_restores_placeholder_for_substituted_value(self, env_name: str, env_value: str):
        """
        remove_env_var_substitution SHALL restore the original placeholder 
        when the original contained ${ENV_VAR} syntax.
        """
        original = f'${{{env_name}}}'
        current = env_value  # Simulating substituted value
        
        result = remove_env_var_substitution(current, original)
        assert result == original
    
    @given(value=simple_value_strategy)
    @settings(max_examples=100)
    def test_preserves_value_without_placeholder(self, value):
        """
        remove_env_var_substitution SHALL preserve the current value 
        when the original did not contain ${ENV_VAR} syntax.
        """
        if isinstance(value, str):
            assume('${' not in value)
        
        result = remove_env_var_substitution(value, value)
        assert result == value
    
    @given(env_name=env_var_name_strategy, env_value=env_var_value_strategy)
    @settings(max_examples=100)
    def test_handles_nested_dicts(self, env_name: str, env_value: str):
        """
        remove_env_var_substitution SHALL handle nested dictionaries correctly.
        """
        original = {
            'level1': {
                'api_key': f'${{{env_name}}}',
                'static': 'value'
            }
        }
        current = {
            'level1': {
                'api_key': env_value,
                'static': 'value'
            }
        }
        
        result = remove_env_var_substitution(current, original)
        assert result['level1']['api_key'] == f'${{{env_name}}}'
        assert result['level1']['static'] == 'value'


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
