# test/test_oauth_api.py
"""
Tests for OAuth API Endpoints

Tests the OAuth API endpoints:
- GET /api/oauth/gemini/config - Get OAuth configuration status
- POST /api/oauth/gemini/start - Start OAuth flow
- GET /api/oauth/gemini/callback - Handle OAuth callback
- POST /api/oauth/gemini/refresh/{credential_key} - Manual token refresh

**Validates: Requirements 1.1, 1.2, 1.3, 4.3, 6.3, 6.4**
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient
from urllib.parse import urlparse, parse_qs

from app.api.oauth import (
    router,
    get_oauth_config,
    get_oauth_service,
    reset_oauth_service,
    OAuthStartResponse,
    OAuthRefreshResponse,
    OAuthConfigResponse,
)
from app.services.oauth.gemini import (
    GeminiOAuthService,
    OAuthConfig,
    TokenInfo,
    OAuthException,
)


# ============================================================================
# Test Fixtures
# ============================================================================

@pytest.fixture(autouse=True)
def reset_oauth_state():
    """Reset OAuth service state before each test"""
    reset_oauth_service()
    yield
    reset_oauth_service()


@pytest.fixture
def mock_oauth_config():
    """Create a mock OAuth configuration"""
    return OAuthConfig(
        client_id="test-client-id",
        client_secret="test-client-secret",
        redirect_uri="https://example.com/api/oauth/gemini/callback",
    )


@pytest.fixture
def mock_admin_session():
    """Mock admin session verification - returns a dependency override"""
    return True


# ============================================================================
# Test OAuth Config Status Endpoint
# ============================================================================

class TestOAuthConfigEndpoint:
    """
    Tests for GET /api/oauth/gemini/config
    
    **Validates: Requirements 6.3**
    """
    
    def test_config_status_when_configured(self, mock_oauth_config):
        """
        Test that config endpoint returns configured=True when OAuth is configured.
        
        **Validates: Requirements 6.3**
        """
        with patch('app.api.oauth.get_oauth_config', return_value=mock_oauth_config):
            from fastapi import FastAPI
            app = FastAPI()
            app.include_router(router)
            
            client = TestClient(app)
            response = client.get("/api/oauth/gemini/config")
            
            assert response.status_code == 200
            data = response.json()
            assert data["configured"] is True
            assert "message" in data
    
    def test_config_status_when_not_configured(self):
        """
        Test that config endpoint returns configured=False when OAuth is not configured.
        
        **Validates: Requirements 6.3**
        """
        with patch('app.api.oauth.get_oauth_config', return_value=None):
            from fastapi import FastAPI
            app = FastAPI()
            app.include_router(router)
            
            client = TestClient(app)
            response = client.get("/api/oauth/gemini/config")
            
            assert response.status_code == 200
            data = response.json()
            assert data["configured"] is False


# ============================================================================
# Test OAuth Start Endpoint
# ============================================================================

class TestOAuthStartEndpoint:
    """
    Tests for POST /api/oauth/gemini/start
    
    **Validates: Requirements 1.1**
    """
    
    def test_start_oauth_returns_auth_url(self, mock_oauth_config):
        """
        Test that start endpoint returns a valid auth URL with required parameters.
        
        **Validates: Requirements 1.1**
        """
        from app.api.admin.manage import verify_admin_session
        
        service = GeminiOAuthService(mock_oauth_config)
        
        with patch('app.api.oauth.get_oauth_service', return_value=service):
            from fastapi import FastAPI
            app = FastAPI()
            app.include_router(router)
            
            # Override the admin session dependency
            app.dependency_overrides[verify_admin_session] = lambda: True
            
            client = TestClient(app)
            response = client.post("/api/oauth/gemini/start")
            
            assert response.status_code == 200
            data = response.json()
            
            assert data["success"] is True
            assert "auth_url" in data
            assert "state" in data
            
            # Verify auth URL contains required OAuth parameters
            parsed = urlparse(data["auth_url"])
            params = parse_qs(parsed.query)
            
            assert "client_id" in params
            assert "redirect_uri" in params
            assert "response_type" in params
            assert "scope" in params
            assert "state" in params
            assert "code_challenge" in params
            assert "code_challenge_method" in params
    
    def test_start_oauth_fails_when_not_configured(self):
        """
        Test that start endpoint returns 503 when OAuth is not configured.
        
        **Validates: Requirements 6.3**
        """
        from app.api.admin.manage import verify_admin_session
        
        with patch('app.api.oauth.get_oauth_config', return_value=None):
            from fastapi import FastAPI
            app = FastAPI()
            app.include_router(router)
            
            # Override the admin session dependency
            app.dependency_overrides[verify_admin_session] = lambda: True
            
            client = TestClient(app)
            response = client.post("/api/oauth/gemini/start")
            
            assert response.status_code == 503
            data = response.json()
            assert "OAUTH_NOT_CONFIGURED" in str(data)


# ============================================================================
# Test OAuth Callback Endpoint
# ============================================================================

class TestOAuthCallbackEndpoint:
    """
    Tests for GET /api/oauth/gemini/callback
    
    **Validates: Requirements 1.2, 1.3, 7.3**
    """
    
    def test_callback_with_error_returns_error_page(self, mock_oauth_config):
        """
        Test that callback with error parameter returns error HTML page.
        
        **Validates: Requirements 1.5**
        """
        service = GeminiOAuthService(mock_oauth_config)
        
        with patch('app.api.oauth.get_oauth_service', return_value=service):
            from fastapi import FastAPI
            app = FastAPI()
            app.include_router(router)
            
            client = TestClient(app)
            response = client.get(
                "/api/oauth/gemini/callback",
                params={
                    "code": "test-code",
                    "state": "test-state",
                    "error": "access_denied",
                    "error_description": "User denied access"
                }
            )
            
            assert response.status_code == 200
            assert "text/html" in response.headers["content-type"]
            assert "授权失败" in response.text or "error" in response.text.lower()
    
    def test_callback_with_invalid_state_returns_error(self, mock_oauth_config):
        """
        Test that callback with invalid state returns error HTML page.
        
        **Validates: Requirements 7.3**
        """
        service = GeminiOAuthService(mock_oauth_config)
        
        with patch('app.api.oauth.get_oauth_service', return_value=service):
            from fastapi import FastAPI
            app = FastAPI()
            app.include_router(router)
            
            client = TestClient(app)
            response = client.get(
                "/api/oauth/gemini/callback",
                params={
                    "code": "test-code",
                    "state": "invalid-state-that-was-never-generated"
                }
            )
            
            assert response.status_code == 200
            assert "text/html" in response.headers["content-type"]
            # Should contain error indication
            assert "OAUTH_STATE_INVALID" in response.text or "失败" in response.text
    
    def test_callback_with_valid_state_processes_token(self, mock_oauth_config):
        """
        Test that callback with valid state processes token exchange.
        
        **Validates: Requirements 1.2, 1.3**
        """
        service = GeminiOAuthService(mock_oauth_config)
        
        # Generate a valid state first
        auth_url, valid_state = service.generate_auth_url()
        
        # Mock the token exchange
        mock_token_info = TokenInfo(
            access_token="test-access-token",
            refresh_token="test-refresh-token",
            expires_at=9999999999.0,
            email="test@example.com"
        )
        
        with patch('app.api.oauth.get_oauth_service', return_value=service), \
             patch.object(service, '_exchange_token', new_callable=AsyncMock, return_value=mock_token_info), \
             patch.object(service, '_get_user_email', new_callable=AsyncMock, return_value="test@example.com"), \
             patch('app.api.oauth._store_oauth_credential', new_callable=AsyncMock, return_value="test-credential-id"):
            
            from fastapi import FastAPI
            app = FastAPI()
            app.include_router(router)
            
            client = TestClient(app)
            response = client.get(
                "/api/oauth/gemini/callback",
                params={
                    "code": "test-authorization-code",
                    "state": valid_state
                }
            )
            
            assert response.status_code == 200
            assert "text/html" in response.headers["content-type"]
            # Should contain success indication
            assert "授权成功" in response.text or "success" in response.text.lower()


# ============================================================================
# Test OAuth Refresh Endpoint
# ============================================================================

class TestOAuthRefreshEndpoint:
    """
    Tests for POST /api/oauth/gemini/refresh/{credential_key}
    
    **Validates: Requirements 4.3**
    """
    
    def test_refresh_token_success(self, mock_oauth_config):
        """
        Test that refresh endpoint successfully refreshes token.
        
        **Validates: Requirements 4.3**
        """
        from app.api.admin.manage import verify_admin_session
        
        service = GeminiOAuthService(mock_oauth_config)
        
        mock_token_info = TokenInfo(
            access_token="new-access-token",
            refresh_token="test-refresh-token",
            expires_at=9999999999.0,
        )
        
        with patch('app.api.oauth.get_oauth_service', return_value=service), \
             patch.object(service, 'refresh_token', new_callable=AsyncMock, return_value=mock_token_info), \
             patch('app.api.oauth.TokenCacheService') as mock_cache_class:
            
            mock_cache = MagicMock()
            mock_cache.set_token = AsyncMock()
            mock_cache_class.get_instance.return_value = mock_cache
            
            from fastapi import FastAPI
            app = FastAPI()
            app.include_router(router)
            
            # Override the admin session dependency
            app.dependency_overrides[verify_admin_session] = lambda: True
            
            client = TestClient(app)
            response = client.post("/api/oauth/gemini/refresh/test-refresh-token")
            
            assert response.status_code == 200
            data = response.json()
            
            assert data["success"] is True
            assert "expires_at" in data
            assert data["expires_at"] == mock_token_info.expires_at
    
    def test_refresh_token_failure(self, mock_oauth_config):
        """
        Test that refresh endpoint handles refresh failure correctly.
        
        **Validates: Requirements 4.3**
        """
        from app.api.admin.manage import verify_admin_session
        
        service = GeminiOAuthService(mock_oauth_config)
        
        with patch('app.api.oauth.get_oauth_service', return_value=service), \
             patch.object(service, 'refresh_token', new_callable=AsyncMock, 
                         side_effect=OAuthException("Invalid grant", "OAUTH_REFRESH_FAILED", {"is_permanent": False})), \
             patch('app.api.oauth._mark_credential_invalid', new_callable=AsyncMock):
            
            from fastapi import FastAPI
            app = FastAPI()
            app.include_router(router)
            
            # Override the admin session dependency
            app.dependency_overrides[verify_admin_session] = lambda: True
            
            client = TestClient(app)
            response = client.post("/api/oauth/gemini/refresh/invalid-refresh-token")
            
            assert response.status_code == 400
            data = response.json()
            assert "OAUTH_REFRESH_FAILED" in str(data)
    
    def test_refresh_token_not_configured(self):
        """
        Test that refresh endpoint returns 503 when OAuth is not configured.
        
        **Validates: Requirements 6.3**
        """
        from app.api.admin.manage import verify_admin_session
        
        with patch('app.api.oauth.get_oauth_config', return_value=None):
            from fastapi import FastAPI
            app = FastAPI()
            app.include_router(router)
            
            # Override the admin session dependency
            app.dependency_overrides[verify_admin_session] = lambda: True
            
            client = TestClient(app)
            response = client.post("/api/oauth/gemini/refresh/test-refresh-token")
            
            assert response.status_code == 503


# ============================================================================
# Test OAuth Configuration Validation
# ============================================================================

class TestOAuthConfigValidation:
    """
    Tests for OAuth configuration validation
    
    **Validates: Requirements 6.4**
    """
    
    def test_validate_oauth_config_returns_true_when_configured(self, mock_oauth_config):
        """
        Test that validate_oauth_config returns True when properly configured.
        
        **Validates: Requirements 6.4**
        """
        from app.api.oauth import validate_oauth_config
        
        with patch('app.api.oauth.get_oauth_config', return_value=mock_oauth_config):
            result = validate_oauth_config()
            assert result is True
    
    def test_validate_oauth_config_returns_false_when_not_configured(self):
        """
        Test that validate_oauth_config returns False when not configured.
        
        **Validates: Requirements 6.4**
        """
        from app.api.oauth import validate_oauth_config
        
        with patch('app.api.oauth.get_oauth_config', return_value=None):
            result = validate_oauth_config()
            assert result is False
    
    def test_validate_oauth_config_returns_false_for_incomplete_config(self):
        """
        Test that validate_oauth_config returns False for incomplete configuration.
        
        **Validates: Requirements 6.4**
        """
        from app.api.oauth import validate_oauth_config
        
        incomplete_config = OAuthConfig(
            client_id="",  # Empty client_id
            client_secret="test-secret",
            redirect_uri="https://example.com/callback",
        )
        
        with patch('app.api.oauth.get_oauth_config', return_value=incomplete_config):
            result = validate_oauth_config()
            assert result is False


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
