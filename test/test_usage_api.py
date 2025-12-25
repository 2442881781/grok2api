# test/test_usage_api.py
"""
Unit Tests for Usage Statistics API Endpoints

Tests for the usage API endpoints: summary, records, and clear.

**Validates: Requirements 2.1, 2.2, 5.1**
"""

import pytest
import asyncio
import tempfile
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch, MagicMock, AsyncMock

from fastapi.testclient import TestClient
from fastapi import FastAPI

from app.api.admin.usage import router, _parse_date
from app.api.admin.manage import _sessions
from app.services.usage.service import UsageStatisticsService
from app.services.usage.storage import FileUsageStorage
from app.models.usage_models import UsageRecord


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


@pytest.fixture
def valid_session_token():
    """Create a valid session token for testing"""
    token = "test-session-token-12345"
    _sessions[token] = datetime.now() + timedelta(hours=24)
    yield token
    if token in _sessions:
        del _sessions[token]


@pytest.fixture
def app(service):
    """Create a test FastAPI app with the usage router"""
    test_app = FastAPI()
    test_app.include_router(router)
    
    # Mock the get_usage_service to return our test service
    async def mock_get_service():
        return service
    
    with patch('app.api.admin.usage.get_usage_service', mock_get_service):
        yield test_app


@pytest.fixture
def client(app, valid_session_token):
    """Create a test client with valid auth"""
    with TestClient(app) as c:
        c.headers["Authorization"] = f"Bearer {valid_session_token}"
        yield c


def run_async(coro):
    """Helper to run async code in sync tests"""
    return asyncio.get_event_loop().run_until_complete(coro)


# ============================================================================
# Test: _parse_date helper function
# ============================================================================

class TestParseDateHelper:
    """Tests for the date parsing helper function"""
    
    def test_parse_date_none(self):
        """None input should return None"""
        result = _parse_date(None, "test_param")
        assert result is None
    
    def test_parse_date_valid_date_format(self):
        """Valid YYYY-MM-DD format should parse correctly"""
        result = _parse_date("2025-12-25", "test_param")
        assert result == datetime(2025, 12, 25)
    
    def test_parse_date_valid_iso_format(self):
        """Valid ISO format should parse correctly"""
        result = _parse_date("2025-12-25T10:30:00", "test_param")
        assert result == datetime(2025, 12, 25, 10, 30, 0)
    
    def test_parse_date_invalid_format(self):
        """Invalid format should raise HTTPException"""
        from fastapi import HTTPException
        
        with pytest.raises(HTTPException) as exc_info:
            _parse_date("invalid-date", "test_param")
        
        assert exc_info.value.status_code == 400
        assert "INVALID_DATE_FORMAT" in str(exc_info.value.detail)


# ============================================================================
# Test: GET /api/usage/summary - Requirements 2.1, 2.5, 2.6
# ============================================================================

class TestGetUsageSummary:
    """Tests for the usage summary endpoint"""
    
    def test_get_summary_empty(self, client, service):
        """Empty storage should return zero summary"""
        response = client.get("/api/usage/summary")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["success"] is True
        assert data["data"]["total_prompt_tokens"] == 0
        assert data["data"]["total_completion_tokens"] == 0
        assert data["data"]["total_tokens"] == 0
        assert data["data"]["total_requests"] == 0
        assert data["data"]["by_model"] == {}
        assert data["data"]["by_date"] == {}
    
    def test_get_summary_with_data(self, client, service):
        """Summary should return correct totals"""
        run_async(service.record_usage(model="grok-4", prompt_tokens=100, completion_tokens=50))
        run_async(service.record_usage(model="gpt-4", prompt_tokens=200, completion_tokens=100))
        
        response = client.get("/api/usage/summary")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["success"] is True
        assert data["data"]["total_prompt_tokens"] == 300
        assert data["data"]["total_completion_tokens"] == 150
        assert data["data"]["total_tokens"] == 450
        assert data["data"]["total_requests"] == 2
    
    def test_get_summary_by_model_grouping(self, client, service):
        """Summary should include by_model grouping"""
        run_async(service.record_usage(model="grok-4", prompt_tokens=100, completion_tokens=50))
        run_async(service.record_usage(model="grok-4", prompt_tokens=150, completion_tokens=75))
        run_async(service.record_usage(model="gpt-4", prompt_tokens=200, completion_tokens=100))
        
        response = client.get("/api/usage/summary")
        
        assert response.status_code == 200
        data = response.json()
        
        by_model = data["data"]["by_model"]
        assert "grok-4" in by_model
        assert "gpt-4" in by_model
        
        assert by_model["grok-4"]["prompt_tokens"] == 250
        assert by_model["grok-4"]["request_count"] == 2
        assert by_model["gpt-4"]["prompt_tokens"] == 200
        assert by_model["gpt-4"]["request_count"] == 1
    
    def test_get_summary_with_model_filter(self, client, service):
        """Summary with model filter should only include matching records"""
        run_async(service.record_usage(model="grok-4", prompt_tokens=100, completion_tokens=50))
        run_async(service.record_usage(model="gpt-4", prompt_tokens=200, completion_tokens=100))
        
        response = client.get("/api/usage/summary?model=grok-4")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["data"]["total_prompt_tokens"] == 100
        assert data["data"]["total_requests"] == 1
    
    def test_get_summary_unauthorized(self, app):
        """Request without auth should return 401"""
        with TestClient(app) as c:
            response = c.get("/api/usage/summary")
            assert response.status_code == 401
    
    def test_get_summary_invalid_date_format(self, client):
        """Invalid date format should return 400"""
        response = client.get("/api/usage/summary?start_date=invalid")
        
        assert response.status_code == 400
        assert "INVALID_DATE_FORMAT" in response.json()["detail"]["code"]


# ============================================================================
# Test: GET /api/usage/records - Requirements 2.2, 2.3, 2.4
# ============================================================================

class TestGetUsageRecords:
    """Tests for the usage records endpoint"""
    
    def test_get_records_empty(self, client, service):
        """Empty storage should return empty list"""
        response = client.get("/api/usage/records")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["success"] is True
        assert data["data"]["records"] == []
        assert data["data"]["total"] == 0
        assert data["data"]["page"] == 1
        assert data["data"]["total_pages"] == 1
    
    def test_get_records_with_data(self, client, service):
        """Records endpoint should return stored records"""
        run_async(service.record_usage(model="grok-4", prompt_tokens=100, completion_tokens=50))
        run_async(service.record_usage(model="gpt-4", prompt_tokens=200, completion_tokens=100))
        
        response = client.get("/api/usage/records")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["success"] is True
        assert len(data["data"]["records"]) == 2
        assert data["data"]["total"] == 2
    
    def test_get_records_pagination(self, client, service):
        """Pagination should work correctly"""
        for i in range(15):
            run_async(service.record_usage(
                model="test-model",
                prompt_tokens=100,
                completion_tokens=50
            ))
        
        # First page
        response = client.get("/api/usage/records?page=1&page_size=10")
        data = response.json()
        
        assert len(data["data"]["records"]) == 10
        assert data["data"]["total"] == 15
        assert data["data"]["page"] == 1
        assert data["data"]["total_pages"] == 2
        
        # Second page
        response = client.get("/api/usage/records?page=2&page_size=10")
        data = response.json()
        
        assert len(data["data"]["records"]) == 5
        assert data["data"]["page"] == 2
    
    def test_get_records_filter_by_model(self, client, service):
        """Model filter should return only matching records"""
        run_async(service.record_usage(model="grok-4", prompt_tokens=100, completion_tokens=50))
        run_async(service.record_usage(model="gpt-4", prompt_tokens=200, completion_tokens=100))
        run_async(service.record_usage(model="grok-4", prompt_tokens=150, completion_tokens=75))
        
        response = client.get("/api/usage/records?model=grok-4")
        data = response.json()
        
        assert data["data"]["total"] == 2
        assert all(r["model"] == "grok-4" for r in data["data"]["records"])
    
    def test_get_records_unauthorized(self, app):
        """Request without auth should return 401"""
        with TestClient(app) as c:
            response = c.get("/api/usage/records")
            assert response.status_code == 401
    
    def test_get_records_invalid_page(self, client):
        """Invalid page parameter should use default or return error"""
        response = client.get("/api/usage/records?page=0")
        # FastAPI validation should reject page < 1
        assert response.status_code == 422
    
    def test_get_records_page_size_limit(self, client):
        """Page size should be limited to 100"""
        response = client.get("/api/usage/records?page_size=200")
        # FastAPI validation should reject page_size > 100
        assert response.status_code == 422


# ============================================================================
# Test: DELETE /api/usage/clear - Requirements 5.1, 5.2
# ============================================================================

class TestClearUsageRecords:
    """Tests for the clear records endpoint"""
    
    def test_clear_all_records(self, client, service):
        """Clear without date should remove all records"""
        run_async(service.record_usage(model="test", prompt_tokens=100, completion_tokens=50))
        run_async(service.record_usage(model="test", prompt_tokens=200, completion_tokens=100))
        
        response = client.delete("/api/usage/clear")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["success"] is True
        assert data["data"]["deleted_count"] == 2
        
        # Verify records are cleared
        records_response = client.get("/api/usage/records")
        assert records_response.json()["data"]["total"] == 0
    
    def test_clear_records_with_date(self, client, service, storage):
        """Clear with date should only remove older records"""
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
        before_date = yesterday.strftime("%Y-%m-%d")
        response = client.delete(f"/api/usage/clear?before_date={before_date}")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["success"] is True
        assert data["data"]["deleted_count"] == 1
        
        # Verify only new record remains
        records_response = client.get("/api/usage/records")
        records_data = records_response.json()["data"]
        assert records_data["total"] == 1
        assert records_data["records"][0]["id"] == "new-rec"
    
    def test_clear_empty_storage(self, client, service):
        """Clear on empty storage should return 0"""
        response = client.delete("/api/usage/clear")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["success"] is True
        assert data["data"]["deleted_count"] == 0
    
    def test_clear_unauthorized(self, app):
        """Request without auth should return 401"""
        with TestClient(app) as c:
            response = c.delete("/api/usage/clear")
            assert response.status_code == 401
    
    def test_clear_invalid_date_format(self, client):
        """Invalid date format should return 400"""
        response = client.delete("/api/usage/clear?before_date=invalid")
        
        assert response.status_code == 400
        assert "INVALID_DATE_FORMAT" in response.json()["detail"]["code"]


# ============================================================================
# Test: Response Format
# ============================================================================

class TestResponseFormat:
    """Tests for API response format consistency"""
    
    def test_summary_response_structure(self, client, service):
        """Summary response should have correct structure"""
        run_async(service.record_usage(model="test", prompt_tokens=100, completion_tokens=50))
        
        response = client.get("/api/usage/summary")
        data = response.json()
        
        assert "success" in data
        assert "data" in data
        assert "total_prompt_tokens" in data["data"]
        assert "total_completion_tokens" in data["data"]
        assert "total_tokens" in data["data"]
        assert "total_requests" in data["data"]
        assert "by_model" in data["data"]
        assert "by_date" in data["data"]
    
    def test_records_response_structure(self, client, service):
        """Records response should have correct structure"""
        run_async(service.record_usage(model="test", prompt_tokens=100, completion_tokens=50))
        
        response = client.get("/api/usage/records")
        data = response.json()
        
        assert "success" in data
        assert "data" in data
        assert "records" in data["data"]
        assert "total" in data["data"]
        assert "page" in data["data"]
        assert "page_size" in data["data"]
        assert "total_pages" in data["data"]
        
        # Check record structure
        record = data["data"]["records"][0]
        assert "id" in record
        assert "timestamp" in record
        assert "model" in record
        assert "prompt_tokens" in record
        assert "completion_tokens" in record
        assert "total_tokens" in record
    
    def test_clear_response_structure(self, client, service):
        """Clear response should have correct structure"""
        response = client.delete("/api/usage/clear")
        data = response.json()
        
        assert "success" in data
        assert "message" in data
        assert "data" in data
        assert "deleted_count" in data["data"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
