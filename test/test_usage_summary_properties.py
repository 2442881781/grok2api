# test/test_usage_summary_properties.py
"""
Property-Based Tests for Summary Aggregation Correctness

**Property 5: Summary Aggregation Correctness**
*For any* set of usage records, the summary totals SHALL equal the sum of individual 
record values, and the by_model grouping SHALL correctly partition records by model name.

**Validates: Requirements 2.5, 2.6**
"""

import pytest
import asyncio
import tempfile
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from contextlib import contextmanager
from hypothesis import given, strategies as st, settings, assume

from app.services.usage.service import UsageStatisticsService
from app.services.usage.storage import FileUsageStorage
from app.models.usage_models import UsageRecord


# ============================================================================
# Strategies for generating test data
# ============================================================================

# Strategy for model names
model_name_strategy = st.text(
    alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd'), whitelist_characters='-_.'),
    min_size=1,
    max_size=20
).filter(lambda x: x.strip())

# Strategy for a list of distinct model names
model_list_strategy = st.lists(
    model_name_strategy,
    min_size=1,
    max_size=5,
    unique=True
)

# Strategy for token counts
token_count_strategy = st.integers(min_value=0, max_value=10000)

# Strategy for number of records per model
records_per_model_strategy = st.integers(min_value=1, max_value=10)

# Strategy for days offset (for creating records at different dates)
days_offset_strategy = st.integers(min_value=0, max_value=30)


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
        yield service, storage
    finally:
        run_async(storage.close())
        shutil.rmtree(temp_dir, ignore_errors=True)


async def create_record_with_timestamp(
    storage: FileUsageStorage,
    model: str,
    timestamp: datetime,
    record_id: str,
    prompt_tokens: int,
    completion_tokens: int,
):
    """Create a record with specific values"""
    record = UsageRecord(
        id=record_id,
        timestamp=timestamp,
        model=model,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=prompt_tokens + completion_tokens,
    )
    await storage.save_record(record)
    return record


# ============================================================================
# Property 5: Summary Aggregation Correctness
# ============================================================================

class TestSummaryAggregationCorrectness:
    """
    Property 5: Summary Aggregation Correctness
    
    Feature: usage-statistics
    Property 5: Summary Aggregation Correctness
    
    *For any* set of usage records, the summary totals SHALL equal the sum of individual 
    record values, and the by_model grouping SHALL correctly partition records by model name.
    
    **Validates: Requirements 2.5, 2.6**
    """
    
    @given(
        models=model_list_strategy,
        records_per_model=records_per_model_strategy,
        prompt_tokens=token_count_strategy,
        completion_tokens=token_count_strategy,
    )
    @settings(max_examples=100)
    def test_summary_totals_equal_sum_of_records(
        self,
        models: list,
        records_per_model: int,
        prompt_tokens: int,
        completion_tokens: int,
    ):
        """
        For any set of records, summary totals SHALL equal the sum of individual record values.
        """
        assume(len(models) >= 1)
        
        with temp_usage_service() as (service, storage):
            # Track expected totals
            expected_prompt_total = 0
            expected_completion_total = 0
            expected_total_tokens = 0
            expected_requests = 0
            
            # Create records for each model
            for model in models:
                for i in range(records_per_model):
                    run_async(service.record_usage(
                        model=model,
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                    ))
                    expected_prompt_total += prompt_tokens
                    expected_completion_total += completion_tokens
                    expected_total_tokens += prompt_tokens + completion_tokens
                    expected_requests += 1
            
            # Get summary
            summary = run_async(service.get_summary())
            
            # Property: totals match sum of individual records
            assert summary.total_prompt_tokens == expected_prompt_total, \
                f"Expected prompt_tokens {expected_prompt_total}, got {summary.total_prompt_tokens}"
            assert summary.total_completion_tokens == expected_completion_total, \
                f"Expected completion_tokens {expected_completion_total}, got {summary.total_completion_tokens}"
            assert summary.total_tokens == expected_total_tokens, \
                f"Expected total_tokens {expected_total_tokens}, got {summary.total_tokens}"
            assert summary.total_requests == expected_requests, \
                f"Expected requests {expected_requests}, got {summary.total_requests}"
    
    @given(
        models=model_list_strategy,
        records_per_model=records_per_model_strategy,
    )
    @settings(max_examples=100)
    def test_by_model_grouping_partitions_correctly(
        self,
        models: list,
        records_per_model: int,
    ):
        """
        For any set of records, by_model grouping SHALL correctly partition records by model name.
        """
        assume(len(models) >= 1)
        
        with temp_usage_service() as (service, storage):
            # Track expected values per model
            expected_by_model = {}
            
            # Create records with varying token counts per model
            for idx, model in enumerate(models):
                expected_by_model[model] = {
                    'prompt_tokens': 0,
                    'completion_tokens': 0,
                    'total_tokens': 0,
                    'request_count': 0,
                }
                for i in range(records_per_model):
                    prompt = 100 * (idx + 1) + i
                    completion = 50 * (idx + 1) + i
                    run_async(service.record_usage(
                        model=model,
                        prompt_tokens=prompt,
                        completion_tokens=completion,
                    ))
                    expected_by_model[model]['prompt_tokens'] += prompt
                    expected_by_model[model]['completion_tokens'] += completion
                    expected_by_model[model]['total_tokens'] += prompt + completion
                    expected_by_model[model]['request_count'] += 1
            
            # Get summary
            summary = run_async(service.get_summary())
            
            # Property: all models are present in by_model
            for model in models:
                assert model in summary.by_model, \
                    f"Model '{model}' not found in by_model grouping"
            
            # Property: each model's totals match expected
            for model, expected in expected_by_model.items():
                actual = summary.by_model[model]
                assert actual.prompt_tokens == expected['prompt_tokens'], \
                    f"Model '{model}': expected prompt_tokens {expected['prompt_tokens']}, got {actual.prompt_tokens}"
                assert actual.completion_tokens == expected['completion_tokens'], \
                    f"Model '{model}': expected completion_tokens {expected['completion_tokens']}, got {actual.completion_tokens}"
                assert actual.total_tokens == expected['total_tokens'], \
                    f"Model '{model}': expected total_tokens {expected['total_tokens']}, got {actual.total_tokens}"
                assert actual.request_count == expected['request_count'], \
                    f"Model '{model}': expected request_count {expected['request_count']}, got {actual.request_count}"
    
    @given(
        models=model_list_strategy,
        records_per_model=records_per_model_strategy,
    )
    @settings(max_examples=100)
    def test_by_model_sum_equals_total(
        self,
        models: list,
        records_per_model: int,
    ):
        """
        For any set of records, the sum of by_model values SHALL equal the total values.
        """
        assume(len(models) >= 1)
        
        with temp_usage_service() as (service, storage):
            # Create records
            for model in models:
                for i in range(records_per_model):
                    run_async(service.record_usage(
                        model=model,
                        prompt_tokens=100 + i,
                        completion_tokens=50 + i,
                    ))
            
            # Get summary
            summary = run_async(service.get_summary())
            
            # Calculate sum of by_model values
            sum_prompt = sum(m.prompt_tokens for m in summary.by_model.values())
            sum_completion = sum(m.completion_tokens for m in summary.by_model.values())
            sum_total = sum(m.total_tokens for m in summary.by_model.values())
            sum_requests = sum(m.request_count for m in summary.by_model.values())
            
            # Property: sum of by_model equals totals
            assert sum_prompt == summary.total_prompt_tokens, \
                f"Sum of by_model prompt_tokens ({sum_prompt}) != total ({summary.total_prompt_tokens})"
            assert sum_completion == summary.total_completion_tokens, \
                f"Sum of by_model completion_tokens ({sum_completion}) != total ({summary.total_completion_tokens})"
            assert sum_total == summary.total_tokens, \
                f"Sum of by_model total_tokens ({sum_total}) != total ({summary.total_tokens})"
            assert sum_requests == summary.total_requests, \
                f"Sum of by_model request_count ({sum_requests}) != total ({summary.total_requests})"
    
    @given(
        days_spread=st.integers(min_value=1, max_value=10),
        records_per_day=st.integers(min_value=1, max_value=5),
    )
    @settings(max_examples=100)
    def test_by_date_grouping_partitions_correctly(
        self,
        days_spread: int,
        records_per_day: int,
    ):
        """
        For any set of records, by_date grouping SHALL correctly partition records by date.
        """
        with temp_usage_service() as (service, storage):
            now = datetime.now()
            expected_by_date = {}
            
            # Create records spread across days
            record_idx = 0
            for day_offset in range(days_spread):
                timestamp = now - timedelta(days=day_offset)
                date_key = timestamp.strftime("%Y-%m-%d")
                
                if date_key not in expected_by_date:
                    expected_by_date[date_key] = {
                        'prompt_tokens': 0,
                        'completion_tokens': 0,
                        'total_tokens': 0,
                        'request_count': 0,
                    }
                
                for i in range(records_per_day):
                    prompt = 100 + record_idx
                    completion = 50 + record_idx
                    run_async(create_record_with_timestamp(
                        storage,
                        model="test-model",
                        timestamp=timestamp,
                        record_id=f"record-{record_idx}",
                        prompt_tokens=prompt,
                        completion_tokens=completion,
                    ))
                    expected_by_date[date_key]['prompt_tokens'] += prompt
                    expected_by_date[date_key]['completion_tokens'] += completion
                    expected_by_date[date_key]['total_tokens'] += prompt + completion
                    expected_by_date[date_key]['request_count'] += 1
                    record_idx += 1
            
            # Get summary
            summary = run_async(service.get_summary())
            
            # Property: all dates are present in by_date
            for date_key in expected_by_date:
                assert date_key in summary.by_date, \
                    f"Date '{date_key}' not found in by_date grouping"
            
            # Property: each date's totals match expected
            for date_key, expected in expected_by_date.items():
                actual = summary.by_date[date_key]
                assert actual.prompt_tokens == expected['prompt_tokens'], \
                    f"Date '{date_key}': expected prompt_tokens {expected['prompt_tokens']}, got {actual.prompt_tokens}"
                assert actual.completion_tokens == expected['completion_tokens'], \
                    f"Date '{date_key}': expected completion_tokens {expected['completion_tokens']}, got {actual.completion_tokens}"
                assert actual.total_tokens == expected['total_tokens'], \
                    f"Date '{date_key}': expected total_tokens {expected['total_tokens']}, got {actual.total_tokens}"
                assert actual.request_count == expected['request_count'], \
                    f"Date '{date_key}': expected request_count {expected['request_count']}, got {actual.request_count}"
    
    @given(
        days_spread=st.integers(min_value=1, max_value=10),
        records_per_day=st.integers(min_value=1, max_value=5),
    )
    @settings(max_examples=100)
    def test_by_date_sum_equals_total(
        self,
        days_spread: int,
        records_per_day: int,
    ):
        """
        For any set of records, the sum of by_date values SHALL equal the total values.
        """
        with temp_usage_service() as (service, storage):
            now = datetime.now()
            
            # Create records spread across days
            record_idx = 0
            for day_offset in range(days_spread):
                timestamp = now - timedelta(days=day_offset)
                for i in range(records_per_day):
                    run_async(create_record_with_timestamp(
                        storage,
                        model="test-model",
                        timestamp=timestamp,
                        record_id=f"record-{record_idx}",
                        prompt_tokens=100 + record_idx,
                        completion_tokens=50 + record_idx,
                    ))
                    record_idx += 1
            
            # Get summary
            summary = run_async(service.get_summary())
            
            # Calculate sum of by_date values
            sum_prompt = sum(d.prompt_tokens for d in summary.by_date.values())
            sum_completion = sum(d.completion_tokens for d in summary.by_date.values())
            sum_total = sum(d.total_tokens for d in summary.by_date.values())
            sum_requests = sum(d.request_count for d in summary.by_date.values())
            
            # Property: sum of by_date equals totals
            assert sum_prompt == summary.total_prompt_tokens, \
                f"Sum of by_date prompt_tokens ({sum_prompt}) != total ({summary.total_prompt_tokens})"
            assert sum_completion == summary.total_completion_tokens, \
                f"Sum of by_date completion_tokens ({sum_completion}) != total ({summary.total_completion_tokens})"
            assert sum_total == summary.total_tokens, \
                f"Sum of by_date total_tokens ({sum_total}) != total ({summary.total_tokens})"
            assert sum_requests == summary.total_requests, \
                f"Sum of by_date request_count ({sum_requests}) != total ({summary.total_requests})"
    
    @given(
        models=model_list_strategy,
        records_per_model=records_per_model_strategy,
    )
    @settings(max_examples=100)
    def test_empty_summary_for_nonexistent_model_filter(
        self,
        models: list,
        records_per_model: int,
    ):
        """
        For any model filter that doesn't match any records, summary SHALL have zero totals.
        """
        assume(len(models) >= 1)
        
        with temp_usage_service() as (service, storage):
            # Create records
            for model in models:
                for i in range(records_per_model):
                    run_async(service.record_usage(
                        model=model,
                        prompt_tokens=100,
                        completion_tokens=50,
                    ))
            
            # Query with non-existent model
            summary = run_async(service.get_summary(model="nonexistent-model-xyz"))
            
            # Property: summary should be empty
            assert summary.total_prompt_tokens == 0
            assert summary.total_completion_tokens == 0
            assert summary.total_tokens == 0
            assert summary.total_requests == 0
            assert len(summary.by_model) == 0
            assert len(summary.by_date) == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
