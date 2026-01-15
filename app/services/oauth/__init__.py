# app/services/oauth/__init__.py
"""
OAuth 服务模块

提供 OAuth 2.0 授权流程支持，包括：
- GeminiOAuthService: Gemini OAuth 授权服务 (CLI 方式)
- GeminiWebOAuthService: Gemini Web OAuth 服务 (Cookie 方式)
- ClaudeOAuthService: Claude OAuth 授权服务
- TokenCacheService: Token 缓存和自动刷新服务

Requirements:
- 1.1: OAuth 授权流程
- 2.1-2.5: Token 自动刷新
- 7.2: PKCE 安全扩展
- 7.3: State 参数验证
"""

from app.services.oauth.gemini import (
    GeminiOAuthService,
    OAuthConfig,
    OAuthState,
    TokenInfo,
    OAuthException,
    mask_token,
)
from app.services.oauth.gemini_web import (
    GeminiWebOAuthService,
    GeminiWebCredential,
    GeminiWebOAuthException,
    get_gemini_web_service,
    mask_cookie,
)
from app.services.oauth.claude import (
    ClaudeOAuthService,
    ClaudeOAuthConfig,
    ClaudeOAuthState,
    ClaudeTokenInfo,
    ClaudeOAuthException,
    OAuthCallbackResult,
    mask_token as claude_mask_token,
)
from app.services.oauth.token_cache import (
    TokenCacheService,
    CachedToken,
    REFRESH_THRESHOLD,
    CHECK_INTERVAL,
    CONSECUTIVE_FAILURE_THRESHOLD,
)

__all__ = [
    # Gemini OAuth (CLI)
    "GeminiOAuthService",
    "OAuthConfig",
    "OAuthState",
    "TokenInfo",
    "OAuthException",
    "mask_token",
    # Gemini Web OAuth (Cookie)
    "GeminiWebOAuthService",
    "GeminiWebCredential",
    "GeminiWebOAuthException",
    "get_gemini_web_service",
    "mask_cookie",
    # Claude OAuth
    "ClaudeOAuthService",
    "ClaudeOAuthConfig",
    "ClaudeOAuthState",
    "ClaudeTokenInfo",
    "ClaudeOAuthException",
    "OAuthCallbackResult",
    # Token Cache
    "TokenCacheService",
    "CachedToken",
    "REFRESH_THRESHOLD",
    "CHECK_INTERVAL",
    "CONSECUTIVE_FAILURE_THRESHOLD",
]

# Gemini HAR Parser
from app.services.oauth.gemini_har_parser import (
    parse_and_extract_cookies,
    validate_gemini_cookies,
)

__all__.extend([
    "parse_and_extract_cookies",
    "validate_gemini_cookies",
])
