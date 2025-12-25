"""认证模块 - API令牌验证"""

from typing import Optional
from fastapi import Depends, Request
from fastapi.responses import JSONResponse

from app.core.config import setting
from app.core.logger import logger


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


def _get_bearer_token(request: Request) -> Optional[str]:
    """从请求头中提取 Bearer token"""
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        return None
    
    parts = auth_header.split()
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1]
    return None


class AuthManager:
    """认证管理器 - 验证API令牌"""

    @staticmethod
    def verify(request: Request) -> Optional[str]:
        """验证令牌"""
        api_key = setting.grok_config.get("api_key")
        token = _get_bearer_token(request)

        # 未设置时跳过
        if not api_key:
            logger.debug("[Auth] 未设置API_KEY，跳过验证")
            return token

        # 检查令牌
        if not token:
            raise AuthException("缺少认证令牌", "missing_token")

        # 验证令牌
        if token != api_key:
            raise AuthException(f"令牌无效，长度: {len(token)}", "invalid_token")

        logger.debug("[Auth] 令牌认证成功")
        return token


# 全局实例
auth_manager = AuthManager()
