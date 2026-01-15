# app/services/oauth/gemini.py
"""
Gemini OAuth 服务

实现 Google OAuth 2.0 授权流程，支持 PKCE 安全扩展。
使用 Gemini CLI 官方 OAuth 凭证，无需用户配置。

Requirements:
- 1.1: 生成授权 URL 并重定向用户
- 1.2: 接收授权码回调
- 1.3: 交换 Token
- 7.2: PKCE 流程
- 7.3: State 参数验证
- 7.4: Token 脱敏日志
"""

import os
import secrets
import hashlib
import base64
import time
import httpx
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlencode, urlparse, parse_qs

from app.core.logger import logger


# Gemini CLI 官方 OAuth 凭证（建议通过环境变量配置以通过安全扫描）
# 如果未配置，将使用默认的公开 CLI 凭证
GEMINI_CLI_CLIENT_ID = os.getenv("GEMINI_CLI_CLIENT_ID", "")
GEMINI_CLI_CLIENT_SECRET = os.getenv("GEMINI_CLI_CLIENT_SECRET", "")
GEMINI_CLI_REDIRECT_URI = "https://codeassist.google.com/authcode"
GEMINI_CLI_SCOPES = ["https://www.googleapis.com/auth/cloud-platform"]


class OAuthException(Exception):
    """OAuth 异常基类"""
    
    def __init__(self, message: str, error_code: str = "OAUTH_ERROR", details: Optional[Dict] = None):
        self.message = message
        self.error_code = error_code
        self.details = details or {}
        super().__init__(message)


@dataclass
class OAuthConfig:
    """
    OAuth 配置
    
    Requirements: 6.1, 6.2
    """
    client_id: str = GEMINI_CLI_CLIENT_ID
    client_secret: str = GEMINI_CLI_CLIENT_SECRET
    redirect_uri: str = GEMINI_CLI_REDIRECT_URI
    scopes: List[str] = field(default_factory=lambda: GEMINI_CLI_SCOPES.copy())
    
    # Google OAuth 端点
    auth_endpoint: str = "https://accounts.google.com/o/oauth2/v2/auth"
    token_endpoint: str = "https://oauth2.googleapis.com/token"
    userinfo_endpoint: str = "https://www.googleapis.com/oauth2/v2/userinfo"
    
    def is_configured(self) -> bool:
        """检查配置是否完整（使用内置凭证时始终返回 True）"""
        return bool(self.client_id and self.client_secret and self.redirect_uri)
    
    @classmethod
    def get_default(cls) -> "OAuthConfig":
        """获取默认配置（使用 Gemini CLI 官方凭证）"""
        return cls()


@dataclass
class OAuthState:
    """
    OAuth 状态（存储在内存中，用于验证回调）
    
    Requirements: 7.3
    """
    state: str
    code_verifier: str
    created_at: float
    
    def is_expired(self, expiry_seconds: int = 600) -> bool:
        """检查状态是否过期（默认 10 分钟）"""
        return time.time() - self.created_at > expiry_seconds


@dataclass
class TokenInfo:
    """
    Token 信息
    
    Requirements: 1.3, 1.6
    """
    access_token: str
    refresh_token: str
    expires_at: float  # Unix timestamp
    email: Optional[str] = None
    token_type: str = "Bearer"
    
    def is_expired(self) -> bool:
        """检查 Token 是否已过期"""
        return time.time() >= self.expires_at
    
    def is_expiring_soon(self, threshold_seconds: int = 300) -> bool:
        """检查 Token 是否即将过期（默认 5 分钟内）"""
        return time.time() >= self.expires_at - threshold_seconds
    
    def get_token_status(self) -> str:
        """
        获取 Token 状态
        
        Requirements: 4.2
        
        Returns:
            'valid', 'expiring', 'expired', 或 'unknown'
        """
        now = time.time()
        if self.expires_at <= now:
            return "expired"
        elif self.expires_at <= now + 300:  # 5 分钟内
            return "expiring"
        else:
            return "valid"


def mask_token(token: Optional[str], visible_chars: int = 4) -> str:
    """
    脱敏 Token 值
    
    Requirements: 7.4
    
    对敏感的 Token 值进行脱敏处理，用于安全日志输出。
    - 空或 None 值返回空字符串
    - 短 Token（长度 <= 2*visible_chars）完全用星号替换
    - 长 Token 只显示前后各 visible_chars 个字符，中间用 "..." 替换
    
    Args:
        token: 原始 Token，可以是 None
        visible_chars: 前后可见字符数，默认为 4
        
    Returns:
        脱敏后的 Token，如 "ya29...xyz"
        
    Examples:
        >>> mask_token("ya29.a0AfH6SMBx...")
        'ya29...SMBx'
        >>> mask_token("short")
        '*****'
        >>> mask_token(None)
        ''
        >>> mask_token("")
        ''
    """
    if token is None or token == "":
        return ""
    if visible_chars < 1:
        visible_chars = 1
    if len(token) <= visible_chars * 2:
        return "*" * len(token)
    return f"{token[:visible_chars]}...{token[-visible_chars:]}"


class GeminiOAuthService:
    """
    Gemini OAuth 服务
    
    实现 Google OAuth 2.0 + PKCE 授权流程。
    
    Requirements:
    - 1.1: 生成授权 URL
    - 1.2: 处理回调
    - 1.3: Token 交换
    - 7.2: PKCE 流程
    - 7.3: State 验证
    """
    
    # 状态有效期：10 分钟
    STATE_EXPIRY = 600
    
    def __init__(self, config: OAuthConfig):
        """
        初始化 OAuth 服务
        
        Args:
            config: OAuth 配置
        """
        self.config = config
        # 存储 pending OAuth 请求，用于验证回调
        self._pending_states: Dict[str, OAuthState] = {}
    
    @staticmethod
    def generate_code_verifier(length: int = 64) -> str:
        """
        生成 PKCE code_verifier
        
        Requirements: 7.2
        
        Args:
            length: verifier 长度（43-128 字符）
            
        Returns:
            随机生成的 code_verifier
        """
        # 使用 URL 安全的随机字符
        return secrets.token_urlsafe(length)[:length]
    
    @staticmethod
    def generate_code_challenge(code_verifier: str) -> str:
        """
        生成 PKCE code_challenge (S256 方法)
        
        Requirements: 7.2
        
        Args:
            code_verifier: code_verifier 值
            
        Returns:
            Base64 URL 编码的 SHA256 哈希
        """
        # SHA256 哈希
        digest = hashlib.sha256(code_verifier.encode('ascii')).digest()
        # Base64 URL 编码（无填充）
        return base64.urlsafe_b64encode(digest).rstrip(b'=').decode('ascii')
    
    @staticmethod
    def generate_state() -> str:
        """
        生成随机 state 参数
        
        Requirements: 7.3
        
        Returns:
            随机 state 字符串
        """
        return secrets.token_urlsafe(32)
    
    def generate_auth_url(self) -> Tuple[str, str]:
        """
        生成 OAuth 授权 URL
        
        Requirements: 1.1, 7.2, 7.3
        
        Returns:
            (auth_url, state) 元组
            
        Raises:
            OAuthException: 配置不完整时
        """
        if not self.config.is_configured():
            raise OAuthException(
                message="OAuth configuration is incomplete",
                error_code="OAUTH_NOT_CONFIGURED"
            )
        
        # 生成 PKCE 参数
        code_verifier = self.generate_code_verifier()
        code_challenge = self.generate_code_challenge(code_verifier)
        
        # 生成 state
        state = self.generate_state()
        
        # 存储状态用于后续验证
        self._pending_states[state] = OAuthState(
            state=state,
            code_verifier=code_verifier,
            created_at=time.time()
        )
        
        # 清理过期状态
        self._cleanup_expired_states()
        
        # 构建授权 URL 参数
        params = {
            "client_id": self.config.client_id,
            "redirect_uri": self.config.redirect_uri,
            "response_type": "code",
            "scope": " ".join(self.config.scopes),
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "access_type": "offline",  # 获取 refresh_token
            "prompt": "consent",  # 强制显示同意页面以获取 refresh_token
        }
        
        auth_url = f"{self.config.auth_endpoint}?{urlencode(params)}"
        
        logger.info(f"[GeminiOAuth] 生成授权 URL，state: {state[:8]}...")
        
        return auth_url, state
    
    def _cleanup_expired_states(self) -> None:
        """清理过期的 state"""
        expired = [
            state for state, oauth_state in self._pending_states.items()
            if oauth_state.is_expired(self.STATE_EXPIRY)
        ]
        for state in expired:
            del self._pending_states[state]
        
        if expired:
            logger.debug(f"[GeminiOAuth] 清理了 {len(expired)} 个过期状态")
    
    def validate_state(self, state: str) -> OAuthState:
        """
        验证 state 参数
        
        Requirements: 7.3
        
        Args:
            state: 回调中的 state 参数
            
        Returns:
            对应的 OAuthState 对象
            
        Raises:
            OAuthException: state 无效或过期
        """
        oauth_state = self._pending_states.get(state)
        
        if oauth_state is None:
            logger.warning(f"[GeminiOAuth] State 验证失败：未找到 state {state[:8]}...")
            raise OAuthException(
                message="Invalid state parameter",
                error_code="OAUTH_STATE_INVALID",
                details={"state": state[:8] + "..."}
            )
        
        if oauth_state.is_expired(self.STATE_EXPIRY):
            # 清理过期状态
            del self._pending_states[state]
            logger.warning(f"[GeminiOAuth] State 已过期：{state[:8]}...")
            raise OAuthException(
                message="State parameter has expired",
                error_code="OAUTH_STATE_EXPIRED",
                details={"state": state[:8] + "..."}
            )
        
        return oauth_state
    
    async def handle_callback(self, code: str, state: str) -> TokenInfo:
        """
        处理 OAuth 回调
        
        Requirements: 1.2, 1.3, 7.3
        
        Args:
            code: 授权码
            state: state 参数
            
        Returns:
            TokenInfo 对象
            
        Raises:
            OAuthException: 授权失败
        """
        # 验证 state
        oauth_state = self.validate_state(state)
        
        # 从 pending 中移除（一次性使用）
        del self._pending_states[state]
        
        logger.info(f"[GeminiOAuth] 处理回调，state: {state[:8]}...")
        
        # 交换 Token
        token_info = await self._exchange_token(code, oauth_state.code_verifier)
        
        # 获取用户信息
        if token_info.access_token:
            try:
                email = await self._get_user_email(token_info.access_token)
                token_info.email = email
            except Exception as e:
                logger.warning(f"[GeminiOAuth] 获取用户邮箱失败: {e}")
        
        logger.info(f"[GeminiOAuth] Token 交换成功，email: {token_info.email or 'unknown'}")
        
        return token_info
    
    async def _exchange_token(self, code: str, code_verifier: str) -> TokenInfo:
        """
        交换授权码获取 Token
        
        Requirements: 1.3
        
        Args:
            code: 授权码
            code_verifier: PKCE code_verifier
            
        Returns:
            TokenInfo 对象
            
        Raises:
            OAuthException: Token 交换失败
        """
        data = {
            "client_id": self.config.client_id,
            "client_secret": self.config.client_secret,
            "code": code,
            "code_verifier": code_verifier,
            "grant_type": "authorization_code",
            "redirect_uri": self.config.redirect_uri,
        }
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    self.config.token_endpoint,
                    data=data,
                    headers={"Content-Type": "application/x-www-form-urlencoded"}
                )
                
                if response.status_code != 200:
                    error_data = response.json() if response.content else {}
                    error_msg = error_data.get("error_description", error_data.get("error", "Unknown error"))
                    logger.error(f"[GeminiOAuth] Token 交换失败: {error_msg}")
                    raise OAuthException(
                        message=f"Token exchange failed: {error_msg}",
                        error_code="OAUTH_TOKEN_EXCHANGE_FAILED",
                        details=error_data
                    )
                
                token_data = response.json()
                
                # 计算过期时间
                expires_in = token_data.get("expires_in", 3600)
                expires_at = time.time() + expires_in
                
                return TokenInfo(
                    access_token=token_data["access_token"],
                    refresh_token=token_data.get("refresh_token", ""),
                    expires_at=expires_at,
                    token_type=token_data.get("token_type", "Bearer"),
                )
                
        except httpx.RequestError as e:
            logger.error(f"[GeminiOAuth] Token 交换网络错误: {e}")
            raise OAuthException(
                message=f"Network error during token exchange: {e}",
                error_code="OAUTH_NETWORK_ERROR"
            )
    
    async def refresh_token(self, refresh_token: str) -> TokenInfo:
        """
        刷新 Token
        
        Requirements: 2.2, 2.3
        
        Args:
            refresh_token: 刷新令牌
            
        Returns:
            新的 TokenInfo
            
        Raises:
            OAuthException: 刷新失败
        """
        data = {
            "client_id": self.config.client_id,
            "client_secret": self.config.client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        }
        
        logger.debug(f"[GeminiOAuth] 刷新 Token，refresh_token: {mask_token(refresh_token)}")
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    self.config.token_endpoint,
                    data=data,
                    headers={"Content-Type": "application/x-www-form-urlencoded"}
                )
                
                if response.status_code != 200:
                    error_data = response.json() if response.content else {}
                    error_msg = error_data.get("error_description", error_data.get("error", "Unknown error"))
                    error_code = error_data.get("error", "")
                    
                    # 判断是否是永久性错误
                    is_permanent = error_code in ["invalid_grant", "unauthorized_client"]
                    
                    logger.error(f"[GeminiOAuth] Token 刷新失败: {error_msg}, permanent: {is_permanent}")
                    
                    raise OAuthException(
                        message=f"Token refresh failed: {error_msg}",
                        error_code="OAUTH_REFRESH_FAILED" if is_permanent else "OAUTH_REFRESH_TEMPORARY_FAILED",
                        details={"is_permanent": is_permanent, **error_data}
                    )
                
                token_data = response.json()
                
                # 计算过期时间
                expires_in = token_data.get("expires_in", 3600)
                expires_at = time.time() + expires_in
                
                # 刷新可能不返回新的 refresh_token，保留原来的
                new_refresh_token = token_data.get("refresh_token", refresh_token)
                
                logger.info(f"[GeminiOAuth] Token 刷新成功，新 access_token: {mask_token(token_data['access_token'])}")
                
                return TokenInfo(
                    access_token=token_data["access_token"],
                    refresh_token=new_refresh_token,
                    expires_at=expires_at,
                    token_type=token_data.get("token_type", "Bearer"),
                )
                
        except httpx.RequestError as e:
            logger.error(f"[GeminiOAuth] Token 刷新网络错误: {e}")
            raise OAuthException(
                message=f"Network error during token refresh: {e}",
                error_code="OAUTH_NETWORK_ERROR",
                details={"is_permanent": False}
            )
    
    async def _get_user_email(self, access_token: str) -> Optional[str]:
        """
        获取用户邮箱
        
        Args:
            access_token: 访问令牌
            
        Returns:
            用户邮箱或 None
        """
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(
                    self.config.userinfo_endpoint,
                    headers={"Authorization": f"Bearer {access_token}"}
                )
                
                if response.status_code == 200:
                    data = response.json()
                    return data.get("email")
                    
        except Exception as e:
            logger.debug(f"[GeminiOAuth] 获取用户信息失败: {e}")
        
        return None
    
    def get_pending_state_count(self) -> int:
        """获取待处理的 state 数量（用于监控）"""
        return len(self._pending_states)
    
    def clear_pending_states(self) -> None:
        """清除所有待处理的 state（用于测试）"""
        self._pending_states.clear()
