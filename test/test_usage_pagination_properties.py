# test/test_usage_pagination_properties.py
"""
Property-Based Tests for Pagination Consistency

**Property 2: Pagination Consistency**
*For any* query with pagination parameters (page, page_size), the returned records count 
SHALL be less than or equal to page_size, and the total count SHALL equal the sum of 
all pages' records.

**Validates: Requirements 2.2**
"""

import pytest
import asyncio
import tempfile
import shutil
from pathlib import Path
from contextlib import contextmanager
from hypothesis import given, strategies as st, settings, assume

from app.services.usage.service import UsageStatisticsService
from app.services.usage.storage import FileUsageStorage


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

# Strategy for number of records to create
record_count_strategy = st.integers(min_value=0, max_value=50)

# Strategy for page number (1-based)
page_strategy = st.integers(min_value=1, max_value=100)

# Strategy for page size
page_size_strategy = st.integers(min_value=1, max_value=100)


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


async def create_test_records(service: UsageStatisticsService, count: int):
    """Create a specified number of test records"""
    for i in range(count):
        await service.record_usage(
            model=f"model-{i % 5}",  # Cycle through 5 models
            prompt_tokens=100 + i,
            completion_tokens=50 + i,
        )


# ============================================================================
# Property 2: Pagination Consistency
# ============================================================================

class TestPaginationConsistency:
    """
    Property 2: Pagination Consistency
    
    Feature: usage-statistics
    Property 2: Pagination Consistency
    
    *For any* query with pagination parameters (page, page_size), the returned records count 
    SHALL be less than or equal to page_size, and the total count SHALL equal the sum of 
    all pages' records.
    
    **Validates: Requirements 2.2**
    """
    
    @given(
        record_count=record_count_strategy,
        page_size=page_size_strategy,
    )
    @settings(max_examples=100)
    def test_page_records_count_bounded_by_page_size(
        self,
        record_count: int,
        page_size: int,
    ):
        """
        For any page query, the number of returned records SHALL be less than or 
        equal to page_size.
        """
        with temp_usage_service() as service:
            # Create test records
            run_async(create_test_records(service, record_count))
            
            # Query first page
            records, total = run_async(service.get_records(page=1, page_size=page_size))
            
            # Property: records count <= page_size
            assert len(records) <= page_size, \
                f"Records count ({len(records)}) exceeds page_size ({page_size})"
            
            # Also verify total matches actual record count
            assert total == record_count, \
                f"Total ({total}) doesn't match created records ({record_count})"
    
    @given(
        record_count=st.integers(min_value=1, max_value=50),
        page_size=st.integers(min_value=1, max_value=20),
    )
    @settings(max_examples=100)
    def test_all_pages_sum_equals_total(
        self,
        record_count: int,
        page_size: int,
    ):
        """
        For any pagination, the sum of records across all pages SHALL equal the total count.
        """
        with temp_usage_service() as service:
            # Create test records
            run_async(create_test_records(service, record_count))
            
            # Calculate expected number of pages
            total_pages = (record_count + page_size - 1) // page_size
            
            # Collect all records across all pages
            all_records = []
            for page in range(1, total_pages + 1):
                records, total = run_async(service.get_records(page=page, page_size=page_size))
                all_records.extend(records)
                
                # Verify total is consistent across pages
                assert total == record_count, \
                    f"Total ({total}) inconsistent on page {page}, expected {record_count}"
            
            # Property: sum of all pages' records == total
            assert len(all_records) == record_count, \
                f"Sum of all pages ({len(all_records)}) != total ({record_count})"
    
    @given(
        record_count=st.integers(min_value=1, max_value=30),
        page_size=st.integers(min_value=1, max_value=10),
    )
    @settings(max_examples=100)
    def test_no_duplicate_records_across_pages(
        self,
        record_count: int,
        page_size: int,
    ):
        """
        For any pagination, records SHALL NOT appear on multiple pages (no duplicates).
        """
        with temp_usage_service() as service:
            # Create test records
            run_async(create_test_records(service, record_count))
            
            # Calculate expected number of pages
            total_pages = (record_count + page_size - 1) // page_size
            
            # Collect all record IDs across all pages
            all_record_ids = []
            for page in range(1, total_pages + 1):
                records, _ = run_async(service.get_records(page=page, page_size=page_size))
                all_record_ids.extend([r.id for r in records])
            
            # Property: no duplicate IDs
            unique_ids = set(all_record_ids)
            assert len(unique_ids) == len(all_record_ids), \
                f"Found duplicate records: {len(all_record_ids)} total, {len(unique_ids)} unique"
    
    @given(
        record_count=st.integers(min_value=0, max_value=30),
        page=st.integers(min_value=1, max_value=100),
        page_size=st.integers(min_value=1, max_value=20),
    )
    @settings(max_examples=100)
    def test_page_beyond_data_returns_empty(
        self,
        record_count: int,
        page: int,
        page_size: int,
    ):
        """
        For any page number beyond the available data, the returned records SHALL be empty
        but total SHALL still reflect the actual count.
        """
        with temp_usage_service() as service:
            # Create test records
            run_async(create_test_records(service, record_count))
            
            # Calculate the last valid page
            if record_count == 0:
                last_valid_page = 1
            else:
                last_valid_page = (record_count + page_size - 1) // page_size
            
            # Query a page beyond the data
            beyond_page = last_valid_page + page
            records, total = run_async(service.get_records(page=beyond_page, page_size=page_size))
            
            # Property: records should be empty for pages beyond data
            assert len(records) == 0, \
                f"Page {beyond_page} should be empty but got {len(records)} records"
            
            # Property: total should still be accurate
            assert total == record_count, \
                f"Total ({total}) should still equal record_count ({record_count})"
    
    @given(
        record_count=st.integers(min_value=1, max_value=50),
        page_size=st.integers(min_value=1, max_value=20),
    )
    @settings(max_examples=100)
    def test_last_page_has_correct_remainder(
        self,
        record_count: int,
        page_size: int,
    ):
        """
        For any pagination, the last page SHALL contain exactly the remaining records
        (record_count mod page_size, or page_size if evenly divisible).
        """
        with temp_usage_service() as service:
            # Create test records
            run_async(create_test_records(service, record_count))
            
            # Calculate expected last page size
            remainder = record_count % page_size
            expected_last_page_size = remainder if remainder > 0 else page_size
            
            # Calculate last page number
            last_page = (record_count + page_size - 1) // page_size
            
            # Query last page
            records, total = run_async(service.get_records(page=last_page, page_size=page_size))
            
            # Property: last page has correct number of records
            assert len(records) == expected_last_page_size, \
                f"Last page should have {expected_last_page_size} records, got {len(records)}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
