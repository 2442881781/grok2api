# test/test_usage_service.py
"""
Unit Tests for Usage Statistics Service

Tests for recording, querying, summarizing, and clearing usage data.

**Validates: Requirements 1.1, 1.2, 1.3**
"""

import pytest
import asyncio
import tempfile
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from typing import List

from app.services.usage.service import UsageStatisticsService
from app.services.usage.storage import FileUsageStorage
from app.models.usage_models import UsageRecord, UsageSummary


# ============================================================================
# Fixtures
# ============================================================================

@pytest.fixture
def temp_data_dir():
    """Create a temporary directory for test data"""
    temp_dir = tempfile.mkdtemp()
    yield Path(temp_dir)
    shutil.rmtree(temp_dir, ignore_errors=True)


@pytest.fixture
def storage(temp_data_dir):
    """Create a fresh FileUsageStorage instance for each test"""
    storage = FileUsageStorage(data_dir=temp_data_dir)
    asyncio.get_event_loop().run_until_complete(storage.init())
    yield storage
    asyncio.get_event_loop().run_until_complete(storage.close())


@pytest.fixture
def service(storage):
    """Create a fresh UsageStatisticsService instance for each test"""
    return UsageStatisticsService(storage=storage)


def run_async(coro):
    """Helper to run async code in sync tests"""
    return asyncio.get_event_loop().run_until_complete(coro)


# ============================================================================
# Test: record_usage - Requirements 1.1, 1.2
# ============================================================================

class TestRecordUsage:
    """Tests for recording usage data"""
    
    def test_record_usage_creates_record(self, service):
        """Recording usage should create a new record with all required fields"""
        run_async(service.record_usage(
            model="grok-4",
            prompt_tokens=100,
            completion_tokens=200,
            request_id="test-req-001"
        ))
        
        records, total = run_async(service.get_records())
        
        assert total == 1
        assert len(records) == 1
        
        record = records[0]
        assert record.model == "grok-4"
        assert record.prompt_tokens == 100
        assert record.completion_tokens == 200
        assert record.total_tokens == 300
        assert record.request_id == "test-req-001"
        assert record.id is not None
        assert record.timestamp is not None
    
    def test_record_usage_calculates_total_tokens(self, service):
        """Total tokens should be sum of prompt and completion tokens"""
        run_async(service.record_usage(
            model="gpt-4",
            prompt_tokens=150,
            completion_tokens=250
        ))
        
        records, _ = run_async(service.get_records())
        assert records[0].total_tokens == 400
    
    def test_record_usage_handles_negative_tokens(self, service):
        """Negative token values should be converted to 0"""
        run_async(service.record_usage(
            model="claude-3",
            prompt_tokens=-50,
            completion_tokens=-100
        ))
        
        records, _ = run_async(service.get_records())
        record = records[0]
        
        assert record.prompt_tokens == 0
        assert record.completion_tokens == 0
        assert record.total_tokens == 0
    
    def test_record_usage_without_request_id(self, service):
        """Recording without request_id should work"""
        run_async(service.record_usage(
            model="gemini-pro",
            prompt_tokens=50,
            completion_tokens=75
        ))
        
        records, _ = run_async(service.get_records())
        assert records[0].request_id is None
    
    def test_record_multiple_usages(self, service):
        """Multiple records should be stored correctly"""
        for i in range(5):
            run_async(service.record_usage(
                model=f"model-{i}",
                prompt_tokens=100 * (i + 1),
                completion_tokens=50 * (i + 1)
            ))
        
        records, total = run_async(service.get_records())
        
        assert total == 5
        assert len(records) == 5


# ============================================================================
# Test: get_records - Requirements 1.3, 2.2, 2.3, 2.4
# ============================================================================

class TestGetRecords:
    """Tests for querying usage records"""
    
    def test_get_records_empty(self, service):
        """Empty storage should return empty list"""
        records, total = run_async(service.get_records())
        
        assert records == []
        assert total == 0
    
    def test_get_records_pagination(self, service):
        """Pagination should work correctly"""
        # Add 15 records
        for i in range(15):
            run_async(service.record_usage(
                model="test-model",
                prompt_tokens=100,
                completion_tokens=50
            ))
        
        # Get first page (10 items)
        page1, total = run_async(service.get_records(page=1, page_size=10))
        assert len(page1) == 10
        assert total == 15
        
        # Get second page (5 items)
        page2, total = run_async(service.get_records(page=2, page_size=10))
        assert len(page2) == 5
        assert total == 15
    
    def test_get_records_filter_by_model(self, service):
        """Filtering by model should return only matching records"""
        run_async(service.record_usage(model="grok-4", prompt_tokens=100, completion_tokens=50))
        run_async(service.record_usage(model="gpt-4", prompt_tokens=200, completion_tokens=100))
        run_async(service.record_usage(model="grok-4", prompt_tokens=150, completion_tokens=75))
        
        records, total = run_async(service.get_records(model="grok-4"))
        
        assert total == 2
        assert all(r.model == "grok-4" for r in records)
    
    def test_get_records_filter_by_date_range(self, service, storage):
        """Filtering by date range should return only matching records"""
        now = datetime.now()
        yesterday = now - timedelta(days=1)
        two_days_ago = now - timedelta(days=2)
        
        # Manually create records with specific timestamps
        record1 = UsageRecord(
            id="rec-1",
            timestamp=two_days_ago,
            model="test",
            prompt_tokens=100,
            completion_tokens=50,
            total_tokens=150
        )
        record2 = UsageRecord(
            id="rec-2",
            timestamp=yesterday,
            model="test",
            prompt_tokens=200,
            completion_tokens=100,
            total_tokens=300
        )
        record3 = UsageRecord(
            id="rec-3",
            timestamp=now,
            model="test",
            prompt_tokens=300,
            completion_tokens=150,
            total_tokens=450
        )
        
        run_async(storage.save_record(record1))
        run_async(storage.save_record(record2))
        run_async(storage.save_record(record3))
        
        # Filter: yesterday to now
        records, total = run_async(service.get_records(
            start_date=yesterday,
            end_date=now
        ))
        
        assert total == 2
        assert all(r.timestamp >= yesterday for r in records)


# ============================================================================
# Test: get_summary - Requirements 2.5, 2.6
# ============================================================================

class TestGetSummary:
    """Tests for usage summary aggregation"""
    
    def test_get_summary_empty(self, service):
        """Empty storage should return zero summary"""
        summary = run_async(service.get_summary())
        
        assert summary.total_prompt_tokens == 0
        assert summary.total_completion_tokens == 0
        assert summary.total_tokens == 0
        assert summary.total_requests == 0
        assert summary.by_model == {}
        assert summary.by_date == {}
    
    def test_get_summary_totals(self, service):
        """Summary totals should be correct"""
        run_async(service.record_usage(model="grok-4", prompt_tokens=100, completion_tokens=50))
        run_async(service.record_usage(model="gpt-4", prompt_tokens=200, completion_tokens=100))
        run_async(service.record_usage(model="claude-3", prompt_tokens=150, completion_tokens=75))
        
        summary = run_async(service.get_summary())
        
        assert summary.total_prompt_tokens == 450
        assert summary.total_completion_tokens == 225
        assert summary.total_tokens == 675
        assert summary.total_requests == 3
    
    def test_get_summary_by_model(self, service):
        """Summary should group by model correctly"""
        run_async(service.record_usage(model="grok-4", prompt_tokens=100, completion_tokens=50))
        run_async(service.record_usage(model="grok-4", prompt_tokens=200, completion_tokens=100))
        run_async(service.record_usage(model="gpt-4", prompt_tokens=150, completion_tokens=75))
        
        summary = run_async(service.get_summary())
        
        assert "grok-4" in summary.by_model
        assert "gpt-4" in summary.by_model
        
        grok_summary = summary.by_model["grok-4"]
        assert grok_summary.prompt_tokens == 300
        assert grok_summary.completion_tokens == 150
        assert grok_summary.total_tokens == 450
        assert grok_summary.request_count == 2
        
        gpt_summary = summary.by_model["gpt-4"]
        assert gpt_summary.prompt_tokens == 150
        assert gpt_summary.completion_tokens == 75
        assert gpt_summary.total_tokens == 225
        assert gpt_summary.request_count == 1
    
    def test_get_summary_by_date(self, service):
        """Summary should group by date correctly"""
        # All records created today
        run_async(service.record_usage(model="test", prompt_tokens=100, completion_tokens=50))
        run_async(service.record_usage(model="test", prompt_tokens=200, completion_tokens=100))
        
        summary = run_async(service.get_summary())
        
        today = datetime.now().strftime("%Y-%m-%d")
        assert today in summary.by_date
        
        date_summary = summary.by_date[today]
        assert date_summary.prompt_tokens == 300
        assert date_summary.completion_tokens == 150
        assert date_summary.total_tokens == 450
        assert date_summary.request_count == 2
    
    def test_get_summary_with_model_filter(self, service):
        """Summary with model filter should only include matching records"""
        run_async(service.record_usage(model="grok-4", prompt_tokens=100, completion_tokens=50))
        run_async(service.record_usage(model="gpt-4", prompt_tokens=200, completion_tokens=100))
        
        summary = run_async(service.get_summary(model="grok-4"))
        
        assert summary.total_prompt_tokens == 100
        assert summary.total_completion_tokens == 50
        assert summary.total_requests == 1
        assert "grok-4" in summary.by_model
        assert "gpt-4" not in summary.by_model


# ============================================================================
# Test: clear_records - Requirements 5.1, 5.2
# ============================================================================

class TestClearRecords:
    """Tests for clearing usage records"""
    
    def test_clear_all_records(self, service):
        """Clearing without date should remove all records"""
        run_async(service.record_usage(model="test", prompt_tokens=100, completion_tokens=50))
        run_async(service.record_usage(model="test", prompt_tokens=200, completion_tokens=100))
        
        deleted = run_async(service.clear_records())
        
        assert deleted == 2
        
        records, total = run_async(service.get_records())
        assert total == 0
    
    def test_clear_records_before_date(self, service, storage):
        """Clearing with date should only remove older records"""
        now = datetime.now()
        yesterday = now - timedelta(days=1)
        two_days_ago = now - timedelta(days=2)
        
        # Create records with specific timestamps
        old_record = UsageRecord(
            id="old-rec",
            timestamp=two_days_ago,
            model="test",
            prompt_tokens=100,
            completion_tokens=50,
            total_tokens=150
        )
        new_record = UsageRecord(
            id="new-rec",
            timestamp=now,
            model="test",
            prompt_tokens=200,
            completion_tokens=100,
            total_tokens=300
        )
        
        run_async(storage.save_record(old_record))
        run_async(storage.save_record(new_record))
        
        # Clear records before yesterday
        deleted = run_async(service.clear_records(before_date=yesterday))
        
        assert deleted == 1
        
        records, total = run_async(service.get_records())
        assert total == 1
        assert records[0].id == "new-rec"
    
    def test_clear_empty_storage(self, service):
        """Clearing empty storage should return 0"""
        deleted = run_async(service.clear_records())
        assert deleted == 0


# ============================================================================
# Test: Storage Persistence - Requirements 1.3
# ============================================================================

class TestStoragePersistence:
    """Tests for data persistence"""
    
    def test_data_persists_across_service_instances(self, temp_data_dir):
        """Data should persist when creating new service instance"""
        # First service instance
        storage1 = FileUsageStorage(data_dir=temp_data_dir)
        run_async(storage1.init())
        service1 = UsageStatisticsService(storage=storage1)
        
        run_async(service1.record_usage(
            model="persist-test",
            prompt_tokens=100,
            completion_tokens=50
        ))
        
        run_async(storage1.close())
        
        # Second service instance
        storage2 = FileUsageStorage(data_dir=temp_data_dir)
        run_async(storage2.init())
        service2 = UsageStatisticsService(storage=storage2)
        
        records, total = run_async(service2.get_records())
        
        assert total == 1
        assert records[0].model == "persist-test"
        
        run_async(storage2.close())


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
