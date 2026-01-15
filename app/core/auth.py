"""认证模块 - API令牌验证"""

from typing import Optional
from fastapi import Depends, Request
from fastapi.responses import JSONResponse

from app.core.config import setting
from app.core.logger import logger
from app.core.context import set_request_context


def _build_error(message: str, code: str = "invalid_token") -> dict:
    """构建认证错误"""
    return {
        "error": {
            "message": message,
            "type": "authentication_error",
            "code": code
        }
    }


class AuthException(Exception):
    """认证异常 - 不触发浏览器密码保存提示"""
    def __init__(self, message: str, code: str = "invalid_token"):
        self.message = message
        self.code = code
        super().__init__(message)


def _extract_token_from_request(request: Request) -> Optional[str]:
    """
    从请求中提取认证令牌，兼容多种格式：
    1. Authorization: Bearer <token>
    2. Header: x-goog-api-key (Google SDK 默认)
    3. Query Param: key (Google API 标准)
    4. Query Param: token
    """
    # 1. Check Bearer Token
    auth_header = request.headers.get("Authorization")
    if auth_header:
        parts = auth_header.split()
        if len(parts) == 2 and parts[0].lower() == "bearer":
            return parts[1]
    
    # 2. Check x-goog-api-key header (Standard Google Client)
    google_key = request.headers.get("x-goog-api-key")
    if google_key:
        return google_key

    # 3. Check Query Parameters
    # Request.query_params is available in FastAPI
    query_key = request.query_params.get("key") or request.query_params.get("token")
    if query_key:
        return query_key
        
    return None


class AuthManager:
    """认证管理器 - 验证API令牌"""

    @staticmethod
    async def verify(request: Request): # type: ignore
        """验证令牌"""
        from app.services.apikey.service import api_key_service

        api_key = setting.grok_config.get("api_key")
        token = _extract_token_from_request(request)

        # 未设置全局Key且无Token时 -> 认为是开放模式或不需要鉴权?
        # 原逻辑: if not api_key: return token.
        # 新逻辑: 全局Key用于超级管理员。如果没有全局Key，是否允许任何人访问?
        # 保持原逻辑兼容性: 如果服务端没设api_key, 则不做强校验 (但通常生产环境会设)
        if not api_key:
             # 如果配置中没配 key，暂时放行 (兼容旧逻辑)
             # 但我们要查 ApiKeyService 吗? 如果用户配了 ApiKey, 应该也可以用 ApiKey 访问
             # 这里简化: 优先匹配 Global Key
             pass

        if not token:
            # 同样兼容旧逻辑: 如果服务端设置了key但客户端没传
            if api_key: 
                raise AuthException("缺少认证令牌(Auth Header, x-goog-api-key, or key param)", "missing_token")
            return None

        # 1. Check Global Admin Key
        if api_key and token == api_key:
            logger.debug("[Auth] 全局管理员令牌认证成功")
            request.state.current_user = "admin"
            set_request_context(api_key_name="admin", cache_enabled=True)
            return "admin"

        # 2. Check User Api Keys (only if service is available)
        try:
            key_obj = await api_key_service.validate_key(token)
            if key_obj:
                logger.debug(f"[Auth] API Key 认证成功: {key_obj.name}")
                request.state.current_user = key_obj
                set_request_context(api_key_name=key_obj.name, cache_enabled=key_obj.cache_enabled)
                return key_obj
        except Exception as e:
            # Don't fail auth just because api_key_service had an issue
            logger.warning(f"[Auth] api_key_service.validate_key failed: {e}")

        # 3. Failed - only raise if a global api_key is configured (meaning auth is required)
        if api_key:
            raise AuthException(f"令牌无效: {token[:4]}***", "invalid_token")
        
        # No global key set, allow passthrough (open mode)
        return token


# 全局实例
auth_manager = AuthManager()
