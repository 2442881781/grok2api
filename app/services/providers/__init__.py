# Provider abstraction layer
"""
Multi-provider architecture for AI services.
Supports Grok, OpenAI, Claude, Gemini and other providers.
"""

from app.services.providers.base import (
    BaseProvider,
    ProviderCapability,
    ModelInfo,
    ProviderConfig,
)
from app.services.providers.registry import (
    ProviderRegistry,
    provider_registry,
)
from app.services.providers.router import (
    ModelRouter,
    model_router,
)
from app.services.providers.grok import (
    GrokProvider,
    GrokConfig,
)
from app.services.providers.claude import (
    ClaudeProvider,
    ClaudeConfig,
)
from app.services.providers.gemini import (
    GeminiProvider,
    GeminiConfig,
)
from app.services.providers.kiro import (
    KiroProvider,
    KiroConfig,
)
from app.services.providers.vertex import (
    VertexGeminiProvider,
    VertexGeminiConfig,
)
from app.core.logger import logger


async def init_providers():
    """
    初始化并注册所有 Provider
    
    从配置中读取各 Provider 的设置，创建实例并注册到 provider_registry。
    同时初始化 OAuth Token 缓存服务。
    """
    from app.core.config import setting
    from app.services.apikey.service import api_key_service
    
    # 初始化 API Key 服务
    await api_key_service.init()
    logger.info("[ApiKey] ApiKey Service initialized")
    
    # 注册 Grok Provider
    try:
        grok_config = GrokConfig(
            enabled=True,  # Grok 默认启用
        )
        grok_provider = GrokProvider(grok_config)
        provider_registry.register(grok_provider)
        logger.info(f"[Providers] Grok Provider 已注册，启用状态: {grok_provider.is_enabled()}")
    except Exception as e:
        logger.warning(f"[Providers] Grok Provider 注册失败: {e}")
    
    # 注册 Gemini Provider
    try:
        gemini_settings = setting.providers_config.get("gemini", {})
        gemini_config = GeminiConfig(
            enabled=gemini_settings.get("enabled", True),
            api_key=gemini_settings.get("api_key", ""),
            base_url=gemini_settings.get("base_url", "https://generativelanguage.googleapis.com/v1beta"),
            proxy_url=gemini_settings.get("proxy_url", ""),
            timeout=gemini_settings.get("timeout", 120),
        )
        gemini_provider = GeminiProvider(gemini_config)
        provider_registry.register(gemini_provider)
        logger.info(f"[Providers] Gemini Provider 已注册，启用状态: {gemini_provider.is_enabled()}")
        
        # 初始化 Gemini OAuth Token 缓存服务
        _init_gemini_oauth_cache()
    except Exception as e:
        logger.warning(f"[Providers] Gemini Provider 注册失败: {e}")
    
    # 注册 Claude Provider
    try:
        claude_settings = setting.providers_config.get("claude", {})
        claude_config = ClaudeConfig(
            enabled=claude_settings.get("enabled", False),
            api_key=claude_settings.get("api_key", ""),
            base_url=claude_settings.get("base_url", "https://api.anthropic.com"),
            proxy_url=claude_settings.get("proxy_url", ""),
            timeout=claude_settings.get("timeout", 120),
        )
        claude_provider = ClaudeProvider(claude_config)
        provider_registry.register(claude_provider)
        logger.info(f"[Providers] Claude Provider 已注册，启用状态: {claude_provider.is_enabled()}")
    except Exception as e:
        logger.warning(f"[Providers] Claude Provider 注册失败: {e}")
    
    # 注册 Kiro Provider
    try:
        kiro_settings = setting.providers_config.get("kiro", {})
        kiro_config = KiroConfig(
            enabled=kiro_settings.get("enabled", True),
            region=kiro_settings.get("region", "us-east-1"),
            timeout=kiro_settings.get("timeout", 120),
        )
        kiro_provider = KiroProvider(kiro_config)
        provider_registry.register(kiro_provider)
        logger.info(f"[Providers] Kiro Provider 已注册，启用状态: {kiro_provider.is_enabled()}")
    except Exception as e:
        logger.warning(f"[Providers] Kiro Provider 注册失败: {e}")
    
    # 注册 Vertex AI Gemini Provider
    try:
        vertex_settings = setting.providers_config.get("vertex-gemini", {})
        vertex_config = VertexGeminiConfig(
            enabled=vertex_settings.get("enabled", True),
            api_key=vertex_settings.get("api_key", ""),
            project_id=vertex_settings.get("project_id", ""),
            location=vertex_settings.get("location", "us-central1"),
            timeout=vertex_settings.get("timeout", 120),
        )
        vertex_provider = VertexGeminiProvider(vertex_config)
        provider_registry.register(vertex_provider)
        logger.info(f"[Providers] Vertex AI Gemini Provider 已注册，启用状态: {vertex_provider.is_enabled()}")
    except Exception as e:
        logger.warning(f"[Providers] Vertex AI Gemini Provider 注册失败: {e}")
    
    logger.info(f"[Providers] Provider 初始化完成，共注册 {len(provider_registry)} 个 Provider")


def _init_gemini_oauth_cache():
    """
    初始化 Gemini OAuth Token 缓存服务
    
    设置刷新回调和失效标记回调。
    """
    try:
        from app.services.oauth.token_cache import TokenCacheService
        from app.services.oauth.gemini import GeminiOAuthService, OAuthConfig, TokenInfo, OAuthException
        from app.services.token.manager_v2 import credential_manager, TokenType, TokenStatus
        
        token_cache = TokenCacheService.get_instance()
        oauth_service = GeminiOAuthService(OAuthConfig.get_default())
        
        async def refresh_callback(refresh_token: str):
            """刷新 OAuth Token 的回调"""
            try:
                token_info = await oauth_service.refresh_token(refresh_token)
                logger.debug(f"[Providers] Gemini OAuth Token 刷新成功: {refresh_token[:10]}...")
                return token_info
            except OAuthException as e:
                logger.warning(f"[Providers] Gemini OAuth Token 刷新失败: {e.message}")
                # 如果是永久性错误，返回 None 并让缓存服务处理
                if e.details.get("is_permanent"):
                    return None
                raise
            except Exception as e:
                logger.error(f"[Providers] Gemini OAuth Token 刷新异常: {e}")
                raise
        
        async def mark_invalid_callback(credential_key: str):
            """标记凭证失效的回调"""
            try:
                storage = credential_manager._ensure_storage()
                await storage.update_status(
                    "gemini", 
                    TokenType.OAUTH.value, 
                    credential_key, 
                    TokenStatus.EXPIRED.value
                )
                logger.warning(f"[Providers] Gemini OAuth 凭证已标记失效: {credential_key[:10]}...")
            except Exception as e:
                logger.error(f"[Providers] 标记 Gemini OAuth 凭证失效失败: {e}")
        
        token_cache.set_refresh_callback(refresh_callback)
        token_cache.set_mark_invalid_callback(mark_invalid_callback)
        
        logger.info("[Providers] Gemini OAuth Token 缓存服务初始化完成")
    except Exception as e:
        logger.warning(f"[Providers] Gemini OAuth Token 缓存服务初始化失败: {e}")


__all__ = [
    "BaseProvider",
    "ProviderCapability",
    "ModelInfo",
    "ProviderConfig",
    "ProviderRegistry",
    "provider_registry",
    "ModelRouter",
    "model_router",
    "GrokProvider",
    "GrokConfig",
    "ClaudeProvider",
    "ClaudeConfig",
    "GeminiProvider",
    "GeminiConfig",
    "KiroProvider",
    "KiroConfig",
    "VertexGeminiProvider",
    "VertexGeminiConfig",
    "init_providers",
]
