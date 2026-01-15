# app/services/oauth/claude.py
"""
Claude OAuth 服务

实现 Claude OAuth 2.0 授权流程，支持 PKCE 安全扩展。
使用 Anthropic Console OAuth 凭证。

特性:
- OAuth 2.0 + PKCE (S256, 32 bytes)
- 本地 HTTP 服务器自动接收回调
- JSON 请求格式 (非 form-urlencoded)
- 指数退避重试 (1s, 2s, 4s)
"""

import secrets
import hashlib
import base64
import time
import socket
import asyncio
import httpx
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Callable, Any
from urllib.parse import urlencode, parse_qs
from aiohttp import web

from app.core.logger import logger


# Claude OAuth 常量
CLAUDE_CLIENT_ID = "9d1c250a-e61b-44d9-88ed-5944d1962f5e"
CLAUDE_AUTH_URL = "https://claude.ai/oauth/authorize"
CLAUDE_TOKEN_URL = "https://console.anthropic.com/v1/oauth/token"
CLAUDE_SCOPES = ["user:inference", "user:profile"]

# 回调路径
CALLBACK_PATH = "/oauth-callback"


class ClaudeOAuthException(Exception):
    """Claude OAuth 异常基类"""
    
    def __init__(self, message: str, error_code: str = "OAUTH_ERROR", details: Optional[Dict] = None):
        self.message = message
        self.error_code = error_code
        self.details = details or {}
        super().__init__(message)


@dataclass
class ClaudeOAuthConfig:
    """Claude OAuth 配置"""
    client_id: str = CLAUDE_CLIENT_ID
    auth_url: str = CLAUDE_AUTH_URL
    token_url: str = CLAUDE_TOKEN_URL
    scopes: List[str] = field(default_factory=lambda: CLAUDE_SCOPES.copy())
    callback_path: str = CALLBACK_PATH
    # 回调端口范围
    callback_port_start: int = 54545
    callback_port_end: int = 54555
    
    def is_configured(self) -> bool:
        """检查配置是否完整"""
        return bool(self.client_id)
    
    def get_redirect_uri(self, port: int) -> str:
        """获取回调 URI"""
        return f"http://localhost:{port}{self.callback_path}"
    
    @classmethod
    def get_default(cls) -> "ClaudeOAuthConfig":
        """获取默认配置"""
        return cls()


@dataclass
class ClaudeOAuthState:
    """OAuth 状态（存储在内存中，用于验证回调）"""
    state: str
    code_verifier: str
    port: int
    created_at: float
    
    def is_expired(self, expiry_seconds: int = 600) -> bool:
        """检查状态是否过期（默认 10 分钟）"""
        return time.time() - self.created_at > expiry_seconds


@dataclass
class ClaudeTokenInfo:
    """Token 信息"""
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
        """获取 Token 状态"""
        now = time.time()
        if self.expires_at <= now:
            return "expired"
        elif self.expires_at <= now + 300:
            return "expiring"
        else:
            return "valid"


def mask_token(token: Optional[str], visible_chars: int = 4) -> str:
    """脱敏 Token 值"""
    if token is None or token == "":
        return ""
    if visible_chars < 1:
        visible_chars = 1
    if len(token) <= visible_chars * 2:
        return "*" * len(token)
    return f"{token[:visible_chars]}...{token[-visible_chars:]}"


@dataclass
class OAuthCallbackResult:
    """OAuth 回调结果"""
    success: bool
    code: Optional[str] = None
    state: Optional[str] = None
    error: Optional[str] = None
    error_description: Optional[str] = None


class ClaudeOAuthService:
    """
    Claude OAuth 服务
    
    实现 Claude OAuth 2.0 + PKCE 授权流程。
    支持本地 HTTP 服务器自动接收回调。
    """
    
    # 状态有效期：10 分钟
    STATE_EXPIRY = 600
    # 重试延迟（指数退避）
    RETRY_DELAYS = [1, 2, 4]
    # 回调等待超时：5 分钟
    CALLBACK_TIMEOUT = 300
    
    def __init__(self, config: ClaudeOAuthConfig = None):
        """初始化 OAuth 服务"""
        self.config = config or ClaudeOAuthConfig.get_default()
        self._pending_states: Dict[str, ClaudeOAuthState] = {}
        # 存储回调结果的 Future
        self._callback_futures: Dict[str, asyncio.Future] = {}
        # 运行中的服务器
        self._running_servers: Dict[int, web.AppRunner] = {}
    
    @staticmethod
    def generate_code_verifier() -> str:
        """
        生成 PKCE code_verifier (32 bytes)
        
        Claude OAuth 使用 32 字节随机数
        """
        random_bytes = secrets.token_bytes(32)
        return base64.urlsafe_b64encode(random_bytes).rstrip(b'=').decode()
    
    @staticmethod
    def generate_code_challenge(code_verifier: str) -> str:
        """
        生成 PKCE code_challenge (S256 方法)
        """
        sha256_hash = hashlib.sha256(code_verifier.encode('ascii')).digest()
        return base64.urlsafe_b64encode(sha256_hash).rstrip(b'=').decode('ascii')
    
    @staticmethod
    def generate_state() -> str:
        """生成随机 state 参数"""
        random_bytes = secrets.token_bytes(32)
        return base64.urlsafe_b64encode(random_bytes).rstrip(b'=').decode()
    
    def _find_available_port(self) -> int:
        """查找可用端口"""
        for port in range(self.config.callback_port_start, self.config.callback_port_end + 1):
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                    s.bind(("127.0.0.1", port))
                    return port
            except OSError:
                continue
        
        raise ClaudeOAuthException(
            message=f"无法找到可用端口 ({self.config.callback_port_start}-{self.config.callback_port_end})",
            error_code="OAUTH_PORT_UNAVAILABLE"
        )
    
    def generate_auth_url(self) -> Tuple[str, str, int]:
        """
        生成 OAuth 授权 URL
        
        Returns:
            (auth_url, state, port) 元组
        """
        if not self.config.is_configured():
            raise ClaudeOAuthException(
                message="OAuth configuration is incomplete",
                error_code="OAUTH_NOT_CONFIGURED"
            )
        
        # 查找可用端口
        port = self._find_available_port()
        redirect_uri = self.config.get_redirect_uri(port)
        
        # 生成 PKCE 参数
        code_verifier = self.generate_code_verifier()
        code_challenge = self.generate_code_challenge(code_verifier)
        
        # 生成 state
        state = self.generate_state()
        
        # 存储状态用于后续验证
        self._pending_states[state] = ClaudeOAuthState(
            state=state,
            code_verifier=code_verifier,
            port=port,
            created_at=time.time()
        )
        
        # 清理过期状态
        self._cleanup_expired_states()
        
        # 构建授权 URL 参数
        params = {
            "client_id": self.config.client_id,
            "response_type": "code",
            "redirect_uri": redirect_uri,
            "scope": " ".join(self.config.scopes),
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
        
        auth_url = f"{self.config.auth_url}?{urlencode(params)}"
        
        logger.info(f"[ClaudeOAuth] 生成授权 URL，state: {state[:8]}..., port: {port}")
        
        return auth_url, state, port
    
    def _cleanup_expired_states(self) -> None:
        """清理过期的 state"""
        expired = [
            state for state, oauth_state in self._pending_states.items()
            if oauth_state.is_expired(self.STATE_EXPIRY)
        ]
        for state in expired:
            del self._pending_states[state]
        
        if expired:
            logger.debug(f"[ClaudeOAuth] 清理了 {len(expired)} 个过期状态")
    
    async def start_callback_server(self, state: str, port: int) -> asyncio.Future:
        """
        启动本地 HTTP 服务器等待回调
        
        Args:
            state: OAuth state 参数
            port: 监听端口
            
        Returns:
            Future，完成时返回 OAuthCallbackResult
        """
        # 创建 Future 用于存储回调结果
        loop = asyncio.get_event_loop()
        callback_future: asyncio.Future = loop.create_future()
        self._callback_futures[state] = callback_future
        
        # 创建 aiohttp 应用
        app = web.Application()
        
        async def handle_oauth_callback(request: web.Request) -> web.Response:
            """处理 OAuth 回调请求"""
            # 获取查询参数
            code = request.query.get("code")
            callback_state = request.query.get("state")
            error = request.query.get("error")
            error_description = request.query.get("error_description")
            
            logger.info(f"[ClaudeOAuth] 收到回调请求，state: {callback_state[:8] if callback_state else 'none'}...")
            
            # 构建回调结果
            result = OAuthCallbackResult(
                success=bool(code and not error),
                code=code,
                state=callback_state,
                error=error,
                error_description=error_description
            )
            
            # 设置 Future 结果
            if callback_state and callback_state in self._callback_futures:
                future = self._callback_futures[callback_state]
                if not future.done():
                    future.set_result(result)
            
            # 返回 HTML 响应
            if result.success:
                html = self._render_success_html()
            else:
                html = self._render_error_html(error_description or error or "授权失败")
            
            return web.Response(text=html, content_type="text/html")
        
        # 注册路由
        app.router.add_get(self.config.callback_path, handle_oauth_callback)
        
        # 启动服务器
        runner = web.AppRunner(app)
        await runner.setup()
        
        site = web.TCPSite(runner, "127.0.0.1", port)
        await site.start()
        
        self._running_servers[port] = runner
        logger.info(f"[ClaudeOAuth] 回调服务器已启动，监听 http://127.0.0.1:{port}{self.config.callback_path}")
        
        return callback_future
    
    async def stop_callback_server(self, port: int) -> None:
        """
        停止回调服务器
        
        Args:
            port: 服务器端口
        """
        if port in self._running_servers:
            runner = self._running_servers.pop(port)
            await runner.cleanup()
            logger.info(f"[ClaudeOAuth] 回调服务器已停止，端口: {port}")
    
    async def wait_for_callback(self, state: str, timeout: float = None) -> OAuthCallbackResult:
        """
        等待 OAuth 回调
        
        Args:
            state: OAuth state 参数
            timeout: 超时时间（秒），默认使用 CALLBACK_TIMEOUT
            
        Returns:
            OAuthCallbackResult
        """
        if state not in self._callback_futures:
            raise ClaudeOAuthException(
                message="No callback server running for this state",
                error_code="OAUTH_NO_CALLBACK_SERVER"
            )
        
        timeout = timeout or self.CALLBACK_TIMEOUT
        future = self._callback_futures[state]
        
        try:
            result = await asyncio.wait_for(future, timeout=timeout)
            return result
        except asyncio.TimeoutError:
            raise ClaudeOAuthException(
                message=f"等待回调超时（{timeout}秒）",
                error_code="OAUTH_CALLBACK_TIMEOUT"
            )
        finally:
            # 清理 Future
            self._callback_futures.pop(state, None)
    
    async def start_oauth_flow(self) -> Tuple[str, str, int]:
        """
        启动完整的 OAuth 流程（生成 URL + 启动回调服务器）
        
        Returns:
            (auth_url, state, port) 元组
        """
        # 生成授权 URL
        auth_url, state, port = self.generate_auth_url()
        
        # 启动回调服务器
        await self.start_callback_server(state, port)
        
        return auth_url, state, port
    
    async def complete_oauth_flow(self, state: str, port: int, timeout: float = None) -> ClaudeTokenInfo:
        """
        完成 OAuth 流程（等待回调 + 交换 Token）
        
        Args:
            state: OAuth state 参数
            port: 回调服务器端口
            timeout: 超时时间
            
        Returns:
            ClaudeTokenInfo
        """
        try:
            # 等待回调
            result = await self.wait_for_callback(state, timeout)
            
            if not result.success:
                raise ClaudeOAuthException(
                    message=result.error_description or result.error or "授权失败",
                    error_code="OAUTH_CANCELLED"
                )
            
            # 处理回调，交换 Token
            token_info = await self.handle_callback(result.code, result.state)
            
            return token_info
            
        finally:
            # 停止回调服务器
            await self.stop_callback_server(port)
    
    def _render_success_html(self) -> str:
        """渲染成功页面 HTML"""
        return """
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Claude OAuth 授权成功</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: linear-gradient(135deg, #d97706 0%, #b45309 100%);
            min-height: 100vh;
            display: flex;
            align-items: center;
            justify-content: center;
        }
        .container {
            background: white;
            border-radius: 16px;
            padding: 40px;
            max-width: 400px;
            text-align: center;
            box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3);
        }
        .icon {
            width: 80px;
            height: 80px;
            border-radius: 50%;
            background: linear-gradient(135deg, #d97706 0%, #f59e0b 100%);
            color: white;
            display: flex;
            align-items: center;
            justify-content: center;
            margin: 0 auto 24px;
            font-size: 40px;
        }
        h1 { font-size: 24px; color: #333; margin-bottom: 12px; }
        p { color: #666; font-size: 16px; }
    </style>
</head>
<body>
    <div class="container">
        <div class="icon">✓</div>
        <h1>授权成功</h1>
        <p>您可以关闭此窗口</p>
    </div>
</body>
</html>
"""
    
    def _render_error_html(self, error_message: str) -> str:
        """渲染错误页面 HTML"""
        return f"""
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Claude OAuth 授权失败</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: linear-gradient(135deg, #dc2626 0%, #b91c1c 100%);
            min-height: 100vh;
            display: flex;
            align-items: center;
            justify-content: center;
        }}
        .container {{
            background: white;
            border-radius: 16px;
            padding: 40px;
            max-width: 400px;
            text-align: center;
            box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3);
        }}
        .icon {{
            width: 80px;
            height: 80px;
            border-radius: 50%;
            background: linear-gradient(135deg, #dc2626 0%, #ef4444 100%);
            color: white;
            display: flex;
            align-items: center;
            justify-content: center;
            margin: 0 auto 24px;
            font-size: 40px;
        }}
        h1 {{ font-size: 24px; color: #333; margin-bottom: 12px; }}
        p {{ color: #666; font-size: 16px; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="icon">✗</div>
        <h1>授权失败</h1>
        <p>{error_message}</p>
    </div>
</body>
</html>
"""
    
    def validate_state(self, state: str) -> ClaudeOAuthState:
        """验证 state 参数"""
        oauth_state = self._pending_states.get(state)
        
        if oauth_state is None:
            logger.warning(f"[ClaudeOAuth] State 验证失败：未找到 state {state[:8]}...")
            raise ClaudeOAuthException(
                message="Invalid state parameter",
                error_code="OAUTH_STATE_INVALID",
                details={"state": state[:8] + "..."}
            )
        
        if oauth_state.is_expired(self.STATE_EXPIRY):
            del self._pending_states[state]
            logger.warning(f"[ClaudeOAuth] State 已过期：{state[:8]}...")
            raise ClaudeOAuthException(
                message="State parameter has expired",
                error_code="OAUTH_STATE_EXPIRED",
                details={"state": state[:8] + "..."}
            )
        
        return oauth_state
    
    async def handle_callback(self, code: str, state: str) -> ClaudeTokenInfo:
        """
        处理 OAuth 回调
        
        Args:
            code: 授权码
            state: state 参数
            
        Returns:
            ClaudeTokenInfo 对象
        """
        # 验证 state
        oauth_state = self.validate_state(state)
        
        # 从 pending 中移除（一次性使用）
        del self._pending_states[state]
        
        logger.info(f"[ClaudeOAuth] 处理回调，state: {state[:8]}...")
        
        # 交换 Token
        token_info = await self._exchange_token(code, oauth_state)
        
        logger.info(f"[ClaudeOAuth] Token 交换成功，email: {token_info.email or 'unknown'}")
        
        return token_info
    
    async def _exchange_token(self, code: str, oauth_state: ClaudeOAuthState) -> ClaudeTokenInfo:
        """
        交换授权码获取 Token
        
        注意：Claude OAuth 使用 JSON 格式请求
        """
        redirect_uri = self.config.get_redirect_uri(oauth_state.port)
        
        # Claude 使用 JSON 格式
        body = {
            "grant_type": "authorization_code",
            "client_id": self.config.client_id,
            "code": code,
            "redirect_uri": redirect_uri,
            "code_verifier": oauth_state.code_verifier,
        }
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    self.config.token_url,
                    json=body,  # JSON 格式
                    headers={
                        "Content-Type": "application/json",
                        "Accept": "application/json",
                    }
                )
                
                if response.status_code != 200:
                    error_data = response.json() if response.content else {}
                    error_msg = error_data.get("error_description", error_data.get("error", "Unknown error"))
                    logger.error(f"[ClaudeOAuth] Token 交换失败: {error_msg}")
                    raise ClaudeOAuthException(
                        message=f"Token exchange failed: {error_msg}",
                        error_code="OAUTH_TOKEN_EXCHANGE_FAILED",
                        details=error_data
                    )
                
                token_data = response.json()
                
                # 计算过期时间
                expires_in = token_data.get("expires_in", 3600)
                expires_at = time.time() + expires_in
                
                # 提取用户邮箱（从 account.email_address 字段）
                email = None
                account = token_data.get("account", {})
                if account:
                    email = account.get("email_address")
                
                return ClaudeTokenInfo(
                    access_token=token_data["access_token"],
                    refresh_token=token_data.get("refresh_token", ""),
                    expires_at=expires_at,
                    email=email,
                    token_type=token_data.get("token_type", "Bearer"),
                )
                
        except httpx.RequestError as e:
            logger.error(f"[ClaudeOAuth] Token 交换网络错误: {e}")
            raise ClaudeOAuthException(
                message=f"Network error during token exchange: {e}",
                error_code="OAUTH_NETWORK_ERROR"
            )
    
    async def refresh_token(self, refresh_token: str) -> ClaudeTokenInfo:
        """
        刷新 Token
        
        注意：Claude OAuth 使用 JSON 格式请求
        """
        # Claude 使用 JSON 格式
        body = {
            "client_id": self.config.client_id,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        }
        
        logger.debug(f"[ClaudeOAuth] 刷新 Token，refresh_token: {mask_token(refresh_token)}")
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    self.config.token_url,
                    json=body,  # JSON 格式
                    headers={
                        "Content-Type": "application/json",
                        "Accept": "application/json",
                    }
                )
                
                if response.status_code != 200:
                    error_data = response.json() if response.content else {}
                    error_msg = error_data.get("error_description", error_data.get("error", "Unknown error"))
                    error_code = error_data.get("error", "")
                    
                    # 判断是否是永久性错误
                    is_permanent = error_code in ["invalid_grant", "unauthorized_client"]
                    
                    logger.error(f"[ClaudeOAuth] Token 刷新失败: {error_msg}, permanent: {is_permanent}")
                    
                    raise ClaudeOAuthException(
                        message=self._parse_refresh_error(response.status_code, error_msg),
                        error_code="OAUTH_REFRESH_FAILED" if is_permanent else "OAUTH_REFRESH_TEMPORARY_FAILED",
                        details={"is_permanent": is_permanent, **error_data}
                    )
                
                token_data = response.json()
                
                # 计算过期时间
                expires_in = token_data.get("expires_in", 3600)
                expires_at = time.time() + expires_in
                
                # 刷新可能不返回新的 refresh_token，保留原来的
                new_refresh_token = token_data.get("refresh_token", refresh_token)
                
                # 提取用户邮箱
                email = None
                account = token_data.get("account", {})
                if account:
                    email = account.get("email_address")
                
                logger.info(f"[ClaudeOAuth] Token 刷新成功，新 access_token: {mask_token(token_data['access_token'])}")
                
                return ClaudeTokenInfo(
                    access_token=token_data["access_token"],
                    refresh_token=new_refresh_token,
                    expires_at=expires_at,
                    email=email,
                    token_type=token_data.get("token_type", "Bearer"),
                )
                
        except httpx.RequestError as e:
            logger.error(f"[ClaudeOAuth] Token 刷新网络错误: {e}")
            raise ClaudeOAuthException(
                message=f"Network error during token refresh: {e}",
                error_code="OAUTH_NETWORK_ERROR",
                details={"is_permanent": False}
            )
    
    def _parse_refresh_error(self, status_code: int, error_msg: str) -> str:
        """解析刷新错误，提供友好的错误信息"""
        if status_code == 401:
            return "OAuth 凭证已过期或无效，需要重新认证"
        elif status_code == 403:
            return "权限不足，无法刷新 Token"
        elif status_code == 429:
            return "请求过于频繁，已被限流"
        elif 500 <= status_code < 600:
            return "服务器错误，Anthropic OAuth 服务暂时不可用"
        return f"Token 刷新失败: {error_msg}"
    
    async def refresh_token_with_retry(self, refresh_token: str) -> ClaudeTokenInfo:
        """
        带重试的 Token 刷新（指数退避：1s, 2s, 4s）
        """
        last_error = None
        
        for attempt, delay in enumerate(self.RETRY_DELAYS):
            try:
                if attempt > 0:
                    logger.info(f"[ClaudeOAuth] 重试刷新 Token，尝试 {attempt + 1}/{len(self.RETRY_DELAYS)}，延迟 {delay}s")
                    await asyncio.sleep(delay)
                
                return await self.refresh_token(refresh_token)
                
            except ClaudeOAuthException as e:
                logger.warning(f"[ClaudeOAuth] Token 刷新尝试 {attempt + 1} 失败: {e.message}")
                last_error = e
                
                # 如果是永久性错误，不再重试
                if e.details.get("is_permanent"):
                    raise
        
        raise last_error
    
    def get_pending_state_count(self) -> int:
        """获取待处理的 state 数量"""
        return len(self._pending_states)
    
    def clear_pending_states(self) -> None:
        """清除所有待处理的 state"""
        self._pending_states.clear()
