# test/test_usage_record_properties.py
"""
Property-Based Tests for Usage Record Completeness

**Property 1: Usage Record Completeness**
*For any* API call that completes successfully, the recorded usage record SHALL contain 
all required fields (id, timestamp, model, prompt_tokens, completion_tokens, total_tokens) 
with valid values.

**Validates: Requirements 1.1, 1.2**
"""

import pytest
import asyncio
import tempfile
import shutil
import uuid
from datetime import datetime
from pathlib import Path
from contextlib import contextmanager
from hypothesis import given, strategies as st, settings

from app.services.usage.service import UsageStatisticsService
from app.services.usage.storage import FileUsageStorage


# ============================================================================
# Strategies for generating test data
# ============================================================================

# Strategy for model names (non-empty strings with valid characters)
model_name_strategy = st.text(
    alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd'), whitelist_characters='-_.'),
    min_size=1,
    max_size=50
).filter(lambda x: x.strip())

# Strategy for token counts (non-negative integers)
token_count_strategy = st.integers(min_value=0, max_value=1_000_000)

# Strategy for negative token counts (to test normalization)
negative_token_strategy = st.integers(min_value=-1_000_000, max_value=-1)

# Strategy for request IDs (optional, can be None or a valid string)
request_id_strategy = st.one_of(
    st.none(),
    st.text(
        alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd'), whitelist_characters='-_'),
        min_size=1,
        max_size=100
    ).filter(lambda x: x.strip())
)


# ============================================================================
# Helper functions
# ============================================================================

def run_async(coro):
    """Helper to run async code in sync tests"""
    return asyncio.get_event_loop().run_until_complete(coro)


@contextmanager
def temp_usage_service():
    """Context manager that creates a fresh storage and service for each test"""
    temp_dir = tempfile.mkdtemp()
    temp_path = Path(temp_dir)
    storage = FileUsageStorage(data_dir=temp_path)
    run_async(storage.init())
    service = UsageStatisticsService(storage=storage)
    
    try:
        yield service
    finally:
        run_async(storage.close())
        shutil.rmtree(temp_dir, ignore_errors=True)


# ============================================================================
# Property 1: Usage Record Completeness
# ============================================================================

class TestUsageRecordCompleteness:
    """
    Property 1: Usage Record Completeness
    
    Feature: usage-statistics
    Property 1: Usage Record Completeness
    
    *For any* API call that completes successfully, the recorded usage record SHALL contain 
    all required fields (id, timestamp, model, prompt_tokens, completion_tokens, total_tokens) 
    with valid values.
    
    **Validates: Requirements 1.1, 1.2**
    """
    
    @given(
        model=model_name_strategy,
        prompt_tokens=token_count_strategy,
        completion_tokens=token_count_strategy,
        request_id=request_id_strategy,
    )
    @settings(max_examples=100)
    def test_record_contains_all_required_fields(
        self,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        request_id: str,
    ):
        """
        For any valid usage recording, the resulting record SHALL contain all required fields:
        - id: non-empty UUID string
        - timestamp: valid datetime
        - model: matches input model name
        - prompt_tokens: non-negative integer
        - completion_tokens: non-negative integer
        - total_tokens: equals prompt_tokens + completion_tokens
        """
        with temp_usage_service() as service:
            # Record the usage
            run_async(service.record_usage(
                model=model,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                request_id=request_id,
            ))
            
            # Retrieve the record
            records, total = run_async(service.get_records())
            
            # Verify exactly one record was created
            assert total == 1, f"Expected 1 record, got {total}"
            assert len(records) == 1
            
            record = records[0]
            
            # Verify id field: non-empty string, valid UUID format
            assert record.id is not None, "id should not be None"
            assert isinstance(record.id, str), "id should be a string"
            assert len(record.id) > 0, "id should not be empty"
            # Verify it's a valid UUID
            try:
                uuid.UUID(record.id)
            except ValueError:
                pytest.fail(f"id '{record.id}' is not a valid UUID")
            
            # Verify timestamp field: valid datetime
            assert record.timestamp is not None, "timestamp should not be None"
            assert isinstance(record.timestamp, datetime), "timestamp should be a datetime"
            
            # Verify model field: matches input
            assert record.model == model, f"model mismatch: expected '{model}', got '{record.model}'"
            
            # Verify prompt_tokens field: non-negative integer
            assert record.prompt_tokens is not None, "prompt_tokens should not be None"
            assert isinstance(record.prompt_tokens, int), "prompt_tokens should be an integer"
            assert record.prompt_tokens >= 0, f"prompt_tokens should be non-negative, got {record.prompt_tokens}"
            assert record.prompt_tokens == prompt_tokens, f"prompt_tokens mismatch"
            
            # Verify completion_tokens field: non-negative integer
            assert record.completion_tokens is not None, "completion_tokens should not be None"
            assert isinstance(record.completion_tokens, int), "completion_tokens should be an integer"
            assert record.completion_tokens >= 0, f"completion_tokens should be non-negative, got {record.completion_tokens}"
            assert record.completion_tokens == completion_tokens, f"completion_tokens mismatch"
            
            # Verify total_tokens field: equals sum of prompt and completion tokens
            assert record.total_tokens is not None, "total_tokens should not be None"
            assert isinstance(record.total_tokens, int), "total_tokens should be an integer"
            assert record.total_tokens >= 0, f"total_tokens should be non-negative, got {record.total_tokens}"
            expected_total = prompt_tokens + completion_tokens
            assert record.total_tokens == expected_total, \
                f"total_tokens should equal prompt_tokens + completion_tokens: expected {expected_total}, got {record.total_tokens}"
            
            # Verify request_id field: matches input (can be None)
            assert record.request_id == request_id, f"request_id mismatch"
    
    @given(
        model=model_name_strategy,
        prompt_tokens=negative_token_strategy,
        completion_tokens=negative_token_strategy,
    )
    @settings(max_examples=100)
    def test_negative_tokens_normalized_to_zero(
        self,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
    ):
        """
        For any usage recording with negative token values, the service SHALL normalize 
        them to 0 and the resulting record SHALL have valid non-negative values.
        
        This tests the error handling aspect of Requirements 1.1, 1.2.
        """
        with temp_usage_service() as service:
            # Record with negative tokens
            run_async(service.record_usage(
                model=model,
                prompt_tokens=prompt_tokens,  # negative
                completion_tokens=completion_tokens,  # negative
            ))
            
            # Retrieve the record
            records, total = run_async(service.get_records())
            
            assert total == 1
            record = records[0]
            
            # Verify tokens are normalized to 0
            assert record.prompt_tokens == 0, \
                f"Negative prompt_tokens should be normalized to 0, got {record.prompt_tokens}"
            assert record.completion_tokens == 0, \
                f"Negative completion_tokens should be normalized to 0, got {record.completion_tokens}"
            assert record.total_tokens == 0, \
                f"total_tokens should be 0 when both inputs are negative, got {record.total_tokens}"
            
            # All other required fields should still be valid
            assert record.id is not None
            assert record.timestamp is not None
            assert record.model == model
    
    @given(
        model=model_name_strategy,
        prompt_tokens=token_count_strategy,
        completion_tokens=token_count_strategy,
    )
    @settings(max_examples=100)
    def test_total_tokens_invariant(
        self,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
    ):
        """
        For any usage recording, the total_tokens field SHALL always equal 
        the sum of prompt_tokens and completion_tokens (invariant property).
        """
        with temp_usage_service() as service:
            run_async(service.record_usage(
                model=model,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
            ))
            
            records, _ = run_async(service.get_records())
            record = records[0]
            
            # Invariant: total_tokens == prompt_tokens + completion_tokens
            assert record.total_tokens == record.prompt_tokens + record.completion_tokens, \
                f"Invariant violated: total_tokens ({record.total_tokens}) != " \
                f"prompt_tokens ({record.prompt_tokens}) + completion_tokens ({record.completion_tokens})"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
