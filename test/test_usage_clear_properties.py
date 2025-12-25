# test/test_usage_clear_properties.py
"""
Property-Based Tests for Clear Operation Selectivity

**Property 6: Clear Operation Selectivity**
*For any* clear operation with before_date parameter, only records with timestamp 
before the specified date SHALL be deleted, and records after SHALL remain unchanged.

**Validates: Requirements 5.2**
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

# Strategy for token counts
token_count_strategy = st.integers(min_value=0, max_value=10000)

# Strategy for number of records
record_count_strategy = st.integers(min_value=1, max_value=10)

# Strategy for days offset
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
    prompt_tokens: int = 100,
    completion_tokens: int = 50,
):
    """Create a record with specific timestamp"""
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
# Property 6: Clear Operation Selectivity
# ============================================================================

class TestClearOperationSelectivity:
    """
    Property 6: Clear Operation Selectivity
    
    Feature: usage-statistics
    Property 6: Clear Operation Selectivity
    
    *For any* clear operation with before_date parameter, only records with timestamp 
    before the specified date SHALL be deleted, and records after SHALL remain unchanged.
    
    **Validates: Requirements 5.2**
    """
    
    @given(
        records_before=st.integers(min_value=1, max_value=10),
        records_after=st.integers(min_value=1, max_value=10),
        days_before_cutoff=st.integers(min_value=1, max_value=10),
    )
    @settings(max_examples=100)
    def test_clear_only_deletes_records_before_date(
        self,
        records_before: int,
        records_after: int,
        days_before_cutoff: int,
    ):
        """
        For any clear operation with before_date, only records with timestamp 
        before the specified date SHALL be deleted.
        """
        with temp_usage_service() as (service, storage):
            now = datetime.now()
            cutoff_date = now - timedelta(days=days_before_cutoff)
            
            # Create records before the cutoff date
            before_ids = []
            for i in range(records_before):
                timestamp = cutoff_date - timedelta(days=i + 1)
                record_id = f"before-{i}"
                run_async(create_record_with_timestamp(
                    storage, "test-model", timestamp, record_id
                ))
                before_ids.append(record_id)
            
            # Create records after the cutoff date
            after_ids = []
            for i in range(records_after):
                timestamp = cutoff_date + timedelta(days=i + 1)
                record_id = f"after-{i}"
                run_async(create_record_with_timestamp(
                    storage, "test-model", timestamp, record_id
                ))
                after_ids.append(record_id)
            
            # Clear records before cutoff date
            deleted_count = run_async(service.clear_records(before_date=cutoff_date))
            
            # Property: deleted count equals records before cutoff
            assert deleted_count == records_before, \
                f"Expected {records_before} deleted, got {deleted_count}"
            
            # Get remaining records
            remaining_records, total = run_async(service.get_records())
            remaining_ids = {r.id for r in remaining_records}
            
            # Property: all records before cutoff are deleted
            for record_id in before_ids:
                assert record_id not in remaining_ids, \
                    f"Record '{record_id}' should have been deleted (before cutoff)"
            
            # Property: all records after cutoff remain
            for record_id in after_ids:
                assert record_id in remaining_ids, \
                    f"Record '{record_id}' should remain (after cutoff)"
    
    @given(
        records_after=st.integers(min_value=1, max_value=10),
        days_before_cutoff=st.integers(min_value=1, max_value=10),
    )
    @settings(max_examples=100)
    def test_records_after_cutoff_remain_unchanged(
        self,
        records_after: int,
        days_before_cutoff: int,
    ):
        """
        For any clear operation, records after the cutoff date SHALL remain unchanged.
        """
        with temp_usage_service() as (service, storage):
            now = datetime.now()
            cutoff_date = now - timedelta(days=days_before_cutoff)
            
            # Create records after the cutoff date with specific values
            expected_records = {}
            for i in range(records_after):
                timestamp = cutoff_date + timedelta(days=i + 1)
                record_id = f"after-{i}"
                prompt = 100 + i * 10
                completion = 50 + i * 5
                run_async(create_record_with_timestamp(
                    storage, "test-model", timestamp, record_id,
                    prompt_tokens=prompt, completion_tokens=completion
                ))
                expected_records[record_id] = {
                    'prompt_tokens': prompt,
                    'completion_tokens': completion,
                    'total_tokens': prompt + completion,
                }
            
            # Also create some records before cutoff
            for i in range(3):
                timestamp = cutoff_date - timedelta(days=i + 1)
                run_async(create_record_with_timestamp(
                    storage, "test-model", timestamp, f"before-{i}"
                ))
            
            # Clear records before cutoff date
            run_async(service.clear_records(before_date=cutoff_date))
            
            # Get remaining records
            remaining_records, _ = run_async(service.get_records())
            
            # Property: remaining records have unchanged values
            for record in remaining_records:
                if record.id in expected_records:
                    expected = expected_records[record.id]
                    assert record.prompt_tokens == expected['prompt_tokens'], \
                        f"Record '{record.id}' prompt_tokens changed"
                    assert record.completion_tokens == expected['completion_tokens'], \
                        f"Record '{record.id}' completion_tokens changed"
                    assert record.total_tokens == expected['total_tokens'], \
                        f"Record '{record.id}' total_tokens changed"
    
    @given(
        total_records=st.integers(min_value=5, max_value=20),
        cutoff_position=st.floats(min_value=0.1, max_value=0.9),
    )
    @settings(max_examples=100)
    def test_clear_preserves_record_count_after_cutoff(
        self,
        total_records: int,
        cutoff_position: float,
    ):
        """
        For any clear operation, the count of remaining records SHALL equal 
        the count of records after the cutoff date.
        """
        with temp_usage_service() as (service, storage):
            now = datetime.now()
            
            # Calculate how many records should be before/after cutoff
            records_before = max(1, int(total_records * cutoff_position))
            records_after = total_records - records_before
            
            assume(records_after >= 1)  # Ensure at least one record after
            
            # Create records spread across time
            cutoff_date = now - timedelta(days=records_before)
            
            for i in range(records_before):
                timestamp = cutoff_date - timedelta(days=i + 1)
                run_async(create_record_with_timestamp(
                    storage, "test-model", timestamp, f"before-{i}"
                ))
            
            for i in range(records_after):
                timestamp = cutoff_date + timedelta(days=i + 1)
                run_async(create_record_with_timestamp(
                    storage, "test-model", timestamp, f"after-{i}"
                ))
            
            # Clear records before cutoff
            run_async(service.clear_records(before_date=cutoff_date))
            
            # Get remaining records
            _, total = run_async(service.get_records())
            
            # Property: remaining count equals records after cutoff
            assert total == records_after, \
                f"Expected {records_after} remaining records, got {total}"
    
    @given(
        total_records=st.integers(min_value=1, max_value=20),
    )
    @settings(max_examples=100)
    def test_clear_all_removes_all_records(
        self,
        total_records: int,
    ):
        """
        For a clear operation without before_date, all records SHALL be deleted.
        """
        with temp_usage_service() as (service, storage):
            now = datetime.now()
            
            # Create records
            for i in range(total_records):
                timestamp = now - timedelta(days=i)
                run_async(create_record_with_timestamp(
                    storage, "test-model", timestamp, f"record-{i}"
                ))
            
            # Clear all records (no before_date)
            deleted_count = run_async(service.clear_records())
            
            # Property: all records deleted
            assert deleted_count == total_records, \
                f"Expected {total_records} deleted, got {deleted_count}"
            
            # Property: no records remain
            _, total = run_async(service.get_records())
            assert total == 0, f"Expected 0 remaining records, got {total}"
    
    @given(
        records_count=st.integers(min_value=1, max_value=10),
    )
    @settings(max_examples=100)
    def test_clear_with_future_date_deletes_all(
        self,
        records_count: int,
    ):
        """
        For a clear operation with before_date in the future, all records SHALL be deleted.
        """
        with temp_usage_service() as (service, storage):
            now = datetime.now()
            future_date = now + timedelta(days=30)
            
            # Create records in the past
            for i in range(records_count):
                timestamp = now - timedelta(days=i)
                run_async(create_record_with_timestamp(
                    storage, "test-model", timestamp, f"record-{i}"
                ))
            
            # Clear records before future date
            deleted_count = run_async(service.clear_records(before_date=future_date))
            
            # Property: all records deleted
            assert deleted_count == records_count, \
                f"Expected {records_count} deleted, got {deleted_count}"
            
            # Property: no records remain
            _, total = run_async(service.get_records())
            assert total == 0, f"Expected 0 remaining records, got {total}"
    
    @given(
        records_count=st.integers(min_value=1, max_value=10),
    )
    @settings(max_examples=100)
    def test_clear_with_past_date_deletes_none(
        self,
        records_count: int,
    ):
        """
        For a clear operation with before_date before all records, no records SHALL be deleted.
        """
        with temp_usage_service() as (service, storage):
            now = datetime.now()
            past_date = now - timedelta(days=100)
            
            # Create records after the past date
            for i in range(records_count):
                timestamp = now - timedelta(days=i)
                run_async(create_record_with_timestamp(
                    storage, "test-model", timestamp, f"record-{i}"
                ))
            
            # Clear records before past date (should delete none)
            deleted_count = run_async(service.clear_records(before_date=past_date))
            
            # Property: no records deleted
            assert deleted_count == 0, \
                f"Expected 0 deleted, got {deleted_count}"
            
            # Property: all records remain
            _, total = run_async(service.get_records())
            assert total == records_count, \
                f"Expected {records_count} remaining records, got {total}"
    
    @given(
        records_before=st.integers(min_value=1, max_value=5),
        records_after=st.integers(min_value=1, max_value=5),
    )
    @settings(max_examples=100)
    def test_clear_idempotent_on_second_call(
        self,
        records_before: int,
        records_after: int,
    ):
        """
        For any clear operation, calling clear again with the same date SHALL delete 0 records.
        """
        with temp_usage_service() as (service, storage):
            now = datetime.now()
            cutoff_date = now - timedelta(days=5)
            
            # Create records before and after cutoff
            for i in range(records_before):
                timestamp = cutoff_date - timedelta(days=i + 1)
                run_async(create_record_with_timestamp(
                    storage, "test-model", timestamp, f"before-{i}"
                ))
            
            for i in range(records_after):
                timestamp = cutoff_date + timedelta(days=i + 1)
                run_async(create_record_with_timestamp(
                    storage, "test-model", timestamp, f"after-{i}"
                ))
            
            # First clear
            first_deleted = run_async(service.clear_records(before_date=cutoff_date))
            assert first_deleted == records_before
            
            # Second clear with same date (idempotent)
            second_deleted = run_async(service.clear_records(before_date=cutoff_date))
            
            # Property: second clear deletes nothing
            assert second_deleted == 0, \
                f"Expected 0 deleted on second call, got {second_deleted}"
            
            # Property: records after cutoff still remain
            _, total = run_async(service.get_records())
            assert total == records_after, \
                f"Expected {records_after} remaining records, got {total}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
