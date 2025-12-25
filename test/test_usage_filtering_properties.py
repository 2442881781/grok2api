# test/test_usage_filtering_properties.py
"""
Property-Based Tests for Filtering Accuracy

**Property 3: Date Range Filtering Accuracy**
*For any* query with date range filters (start_date, end_date), all returned records 
SHALL have timestamps within the specified range (inclusive).

**Property 4: Model Filtering Accuracy**
*For any* query with model filter, all returned records SHALL have the model field 
matching the filter value.

**Property 5: Provider Filtering Accuracy**
*For any* query with provider filter, all returned records SHALL have the model field 
starting with the provider prefix.

**Validates: Requirements 2.3, 2.4**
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

# Strategy for provider names
provider_name_strategy = st.sampled_from(['openai', 'claude', 'grok', 'gemini'])

# Strategy for full model names (provider/model format)
full_model_name_strategy = st.tuples(
    provider_name_strategy,
    model_name_strategy
).map(lambda x: f"{x[0]}/{x[1]}")

# Strategy for a list of distinct model names
model_list_strategy = st.lists(
    model_name_strategy,
    min_size=2,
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
):
    """Create a record with a specific timestamp"""
    record = UsageRecord(
        id=record_id,
        timestamp=timestamp,
        model=model,
        prompt_tokens=100,
        completion_tokens=50,
        total_tokens=150,
    )
    await storage.save_record(record)
    return record


# ============================================================================
# Property 3: Date Range Filtering Accuracy
# ============================================================================

class TestDateRangeFilteringAccuracy:
    """
    Property 3: Date Range Filtering Accuracy
    
    Feature: usage-statistics
    Property 3: Date Range Filtering Accuracy
    
    *For any* query with date range filters (start_date, end_date), all returned records 
    SHALL have timestamps within the specified range (inclusive).
    
    **Validates: Requirements 2.3**
    """
    
    @given(
        days_before_start=st.integers(min_value=1, max_value=10),
        days_in_range=st.integers(min_value=1, max_value=10),
        days_after_end=st.integers(min_value=1, max_value=10),
    )
    @settings(max_examples=100)
    def test_all_returned_records_within_date_range(
        self,
        days_before_start: int,
        days_in_range: int,
        days_after_end: int,
    ):
        """
        For any date range query, all returned records SHALL have timestamps 
        within [start_date, end_date] inclusive.
        """
        with temp_usage_service() as (service, storage):
            now = datetime.now()
            
            # Define date range
            start_date = now - timedelta(days=days_before_start + days_in_range)
            end_date = now - timedelta(days=days_before_start)
            
            # Create records before the range
            for i in range(days_before_start):
                timestamp = start_date - timedelta(days=i + 1)
                run_async(create_record_with_timestamp(
                    storage, "test-model", timestamp, f"before-{i}"
                ))
            
            # Create records within the range
            in_range_ids = []
            for i in range(days_in_range):
                timestamp = start_date + timedelta(days=i)
                record_id = f"in-range-{i}"
                run_async(create_record_with_timestamp(
                    storage, "test-model", timestamp, record_id
                ))
                in_range_ids.append(record_id)
            
            # Create records after the range
            for i in range(days_after_end):
                timestamp = end_date + timedelta(days=i + 1)
                run_async(create_record_with_timestamp(
                    storage, "test-model", timestamp, f"after-{i}"
                ))
            
            # Query with date range filter
            records, total = run_async(service.get_records(
                start_date=start_date,
                end_date=end_date,
            ))
            
            # Property: all returned records are within the date range
            for record in records:
                assert record.timestamp >= start_date, \
                    f"Record {record.id} timestamp {record.timestamp} is before start_date {start_date}"
                assert record.timestamp <= end_date, \
                    f"Record {record.id} timestamp {record.timestamp} is after end_date {end_date}"
            
            # Verify we got the expected records
            returned_ids = {r.id for r in records}
            expected_ids = set(in_range_ids)
            assert returned_ids == expected_ids, \
                f"Expected records {expected_ids}, got {returned_ids}"
    
    @given(
        total_records=st.integers(min_value=5, max_value=20),
        range_start_offset=st.integers(min_value=0, max_value=10),
        range_days=st.integers(min_value=1, max_value=10),
    )
    @settings(max_examples=100)
    def test_date_filter_excludes_out_of_range_records(
        self,
        total_records: int,
        range_start_offset: int,
        range_days: int,
    ):
        """
        For any date range query, records outside the range SHALL NOT be returned.
        """
        with temp_usage_service() as (service, storage):
            now = datetime.now()
            
            # Create records spread across multiple days
            all_records = []
            for i in range(total_records):
                timestamp = now - timedelta(days=i)
                record_id = f"record-{i}"
                run_async(create_record_with_timestamp(
                    storage, "test-model", timestamp, record_id
                ))
                all_records.append((record_id, timestamp))
            
            # Define a date range that may or may not include some records
            start_date = now - timedelta(days=range_start_offset + range_days)
            end_date = now - timedelta(days=range_start_offset)
            
            # Query with date range filter
            records, _ = run_async(service.get_records(
                start_date=start_date,
                end_date=end_date,
            ))
            
            # Property: no returned record is outside the range
            for record in records:
                assert start_date <= record.timestamp <= end_date, \
                    f"Record {record.id} with timestamp {record.timestamp} is outside range [{start_date}, {end_date}]"
    
    @given(
        days_spread=st.integers(min_value=1, max_value=20),
    )
    @settings(max_examples=100)
    def test_start_date_only_filter(
        self,
        days_spread: int,
    ):
        """
        For a query with only start_date, all returned records SHALL have 
        timestamps >= start_date.
        """
        with temp_usage_service() as (service, storage):
            now = datetime.now()
            
            # Create records spread across days
            for i in range(days_spread):
                timestamp = now - timedelta(days=i)
                run_async(create_record_with_timestamp(
                    storage, "test-model", timestamp, f"record-{i}"
                ))
            
            # Define start_date in the middle
            start_date = now - timedelta(days=days_spread // 2)
            
            # Query with only start_date
            records, _ = run_async(service.get_records(start_date=start_date))
            
            # Property: all returned records have timestamp >= start_date
            for record in records:
                assert record.timestamp >= start_date, \
                    f"Record {record.id} timestamp {record.timestamp} is before start_date {start_date}"
    
    @given(
        days_spread=st.integers(min_value=1, max_value=20),
    )
    @settings(max_examples=100)
    def test_end_date_only_filter(
        self,
        days_spread: int,
    ):
        """
        For a query with only end_date, all returned records SHALL have 
        timestamps <= end_date.
        """
        with temp_usage_service() as (service, storage):
            now = datetime.now()
            
            # Create records spread across days
            for i in range(days_spread):
                timestamp = now - timedelta(days=i)
                run_async(create_record_with_timestamp(
                    storage, "test-model", timestamp, f"record-{i}"
                ))
            
            # Define end_date in the middle
            end_date = now - timedelta(days=days_spread // 2)
            
            # Query with only end_date
            records, _ = run_async(service.get_records(end_date=end_date))
            
            # Property: all returned records have timestamp <= end_date
            for record in records:
                assert record.timestamp <= end_date, \
                    f"Record {record.id} timestamp {record.timestamp} is after end_date {end_date}"


# ============================================================================
# Property 4: Model Filtering Accuracy
# ============================================================================

class TestModelFilteringAccuracy:
    """
    Property 4: Model Filtering Accuracy
    
    Feature: usage-statistics
    Property 4: Model Filtering Accuracy
    
    *For any* query with model filter, all returned records SHALL have the model field 
    matching the filter value.
    
    **Validates: Requirements 2.4**
    """
    
    @given(
        models=model_list_strategy,
        records_per_model=records_per_model_strategy,
    )
    @settings(max_examples=100)
    def test_all_returned_records_match_model_filter(
        self,
        models: list,
        records_per_model: int,
    ):
        """
        For any model filter query, all returned records SHALL have the model field 
        exactly matching the filter value.
        """
        assume(len(models) >= 2)  # Need at least 2 models for meaningful test
        
        with temp_usage_service() as (service, storage):
            # Create records for each model
            for model in models:
                for i in range(records_per_model):
                    run_async(service.record_usage(
                        model=model,
                        prompt_tokens=100,
                        completion_tokens=50,
                    ))
            
            # Test filtering for each model
            for target_model in models:
                records, total = run_async(service.get_records(model=target_model))
                
                # Property: all returned records have matching model
                for record in records:
                    assert record.model == target_model, \
                        f"Record {record.id} has model '{record.model}', expected '{target_model}'"
                
                # Verify count matches expected
                assert total == records_per_model, \
                    f"Expected {records_per_model} records for model '{target_model}', got {total}"
    
    @given(
        models=model_list_strategy,
        records_per_model=records_per_model_strategy,
    )
    @settings(max_examples=100)
    def test_model_filter_excludes_other_models(
        self,
        models: list,
        records_per_model: int,
    ):
        """
        For any model filter query, records with different model names SHALL NOT be returned.
        """
        assume(len(models) >= 2)
        
        with temp_usage_service() as (service, storage):
            # Create records for each model
            for model in models:
                for i in range(records_per_model):
                    run_async(service.record_usage(
                        model=model,
                        prompt_tokens=100,
                        completion_tokens=50,
                    ))
            
            # Filter by first model
            target_model = models[0]
            other_models = models[1:]
            
            records, _ = run_async(service.get_records(model=target_model))
            
            # Property: no returned record has a different model
            for record in records:
                assert record.model not in other_models, \
                    f"Record {record.id} has model '{record.model}' which should be excluded"
    
    @given(
        model=model_name_strategy,
        record_count=st.integers(min_value=1, max_value=20),
    )
    @settings(max_examples=100)
    def test_model_filter_returns_all_matching_records(
        self,
        model: str,
        record_count: int,
    ):
        """
        For any model filter query, all records with matching model SHALL be returned.
        """
        with temp_usage_service() as (service, storage):
            # Create records for the target model
            for i in range(record_count):
                run_async(service.record_usage(
                    model=model,
                    prompt_tokens=100 + i,
                    completion_tokens=50 + i,
                ))
            
            # Create some records for other models
            run_async(service.record_usage(model="other-model-1", prompt_tokens=100, completion_tokens=50))
            run_async(service.record_usage(model="other-model-2", prompt_tokens=100, completion_tokens=50))
            
            # Query with model filter
            records, total = run_async(service.get_records(model=model))
            
            # Property: total matches the number of records created for this model
            assert total == record_count, \
                f"Expected {record_count} records for model '{model}', got {total}"
            
            # Property: all records have the correct model
            assert all(r.model == model for r in records), \
                "Not all returned records have the expected model"
    
    @given(
        models=model_list_strategy,
        records_per_model=records_per_model_strategy,
    )
    @settings(max_examples=100)
    def test_no_filter_returns_all_models(
        self,
        models: list,
        records_per_model: int,
    ):
        """
        For a query without model filter, records from all models SHALL be returned.
        """
        assume(len(models) >= 2)
        
        with temp_usage_service() as (service, storage):
            # Create records for each model
            total_expected = 0
            for model in models:
                for i in range(records_per_model):
                    run_async(service.record_usage(
                        model=model,
                        prompt_tokens=100,
                        completion_tokens=50,
                    ))
                    total_expected += 1
            
            # Query without model filter
            records, total = run_async(service.get_records())
            
            # Property: total includes all records
            assert total == total_expected, \
                f"Expected {total_expected} total records, got {total}"
            
            # Property: records from all models are present
            returned_models = {r.model for r in records}
            for model in models:
                assert model in returned_models, \
                    f"Model '{model}' not found in returned records"


# ============================================================================
# Property 5: Provider Filtering Accuracy
# ============================================================================

class TestProviderFilteringAccuracy:
    """
    Property 5: Provider Filtering Accuracy
    
    Feature: usage-statistics
    Property 5: Provider Filtering Accuracy
    
    *For any* query with provider filter, all returned records SHALL have the model field 
    starting with the provider prefix (provider/model format).
    
    **Validates: Requirements 2.4**
    """
    
    @given(
        target_provider=provider_name_strategy,
        records_per_provider=records_per_model_strategy,
    )
    @settings(max_examples=100)
    def test_all_returned_records_match_provider_filter(
        self,
        target_provider: str,
        records_per_provider: int,
    ):
        """
        For any provider filter query, all returned records SHALL have the model field 
        starting with the provider prefix.
        """
        with temp_usage_service() as (service, storage):
            providers = ['openai', 'claude', 'grok', 'gemini']
            
            # Create records for each provider
            for provider in providers:
                for i in range(records_per_provider):
                    run_async(service.record_usage(
                        model=f"{provider}/model-{i}",
                        prompt_tokens=100,
                        completion_tokens=50,
                    ))
            
            # Query with provider filter
            records, total = run_async(service.get_records(provider=target_provider))
            
            # Property: all returned records have matching provider prefix
            for record in records:
                assert record.model.startswith(f"{target_provider}/"), \
                    f"Record {record.id} has model '{record.model}', expected to start with '{target_provider}/'"
            
            # Verify count matches expected
            assert total == records_per_provider, \
                f"Expected {records_per_provider} records for provider '{target_provider}', got {total}"
    
    @given(
        target_provider=provider_name_strategy,
        records_per_provider=records_per_model_strategy,
    )
    @settings(max_examples=100)
    def test_provider_filter_excludes_other_providers(
        self,
        target_provider: str,
        records_per_provider: int,
    ):
        """
        For any provider filter query, records with different provider prefixes SHALL NOT be returned.
        """
        with temp_usage_service() as (service, storage):
            providers = ['openai', 'claude', 'grok', 'gemini']
            other_providers = [p for p in providers if p != target_provider]
            
            # Create records for each provider
            for provider in providers:
                for i in range(records_per_provider):
                    run_async(service.record_usage(
                        model=f"{provider}/model-{i}",
                        prompt_tokens=100,
                        completion_tokens=50,
                    ))
            
            # Query with provider filter
            records, _ = run_async(service.get_records(provider=target_provider))
            
            # Property: no returned record has a different provider
            for record in records:
                for other_provider in other_providers:
                    assert not record.model.startswith(f"{other_provider}/"), \
                        f"Record {record.id} has model '{record.model}' which should be excluded"
    
    @given(
        target_provider=provider_name_strategy,
        record_count=st.integers(min_value=1, max_value=10),
    )
    @settings(max_examples=100)
    def test_provider_filter_returns_all_matching_records(
        self,
        target_provider: str,
        record_count: int,
    ):
        """
        For any provider filter query, all records with matching provider SHALL be returned.
        """
        with temp_usage_service() as (service, storage):
            # Create records for the target provider
            for i in range(record_count):
                run_async(service.record_usage(
                    model=f"{target_provider}/model-{i}",
                    prompt_tokens=100 + i,
                    completion_tokens=50 + i,
                ))
            
            # Create some records for other providers
            run_async(service.record_usage(model="other-provider/model-1", prompt_tokens=100, completion_tokens=50))
            run_async(service.record_usage(model="another-provider/model-2", prompt_tokens=100, completion_tokens=50))
            
            # Query with provider filter
            records, total = run_async(service.get_records(provider=target_provider))
            
            # Property: total matches the number of records created for this provider
            assert total == record_count, \
                f"Expected {record_count} records for provider '{target_provider}', got {total}"
            
            # Property: all records have the correct provider prefix
            assert all(r.model.startswith(f"{target_provider}/") for r in records), \
                "Not all returned records have the expected provider prefix"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
