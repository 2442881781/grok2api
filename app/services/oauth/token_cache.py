# app/services/oauth/token_cache.py
"""
Token 缓存服务

实现 OAuth Token 的内存缓存和自动刷新功能。

Requirements:
- 2.1: 每 60 秒检查 Token 过期状态
- 2.2: 5 分钟内过期时自动刷新
- 2.3: 刷新成功后更新缓存
- 2.4: 刷新失败时指数退避重试
- 2.5: 连续失败后标记凭证失效
- 3.4: API 调用使用缓存的 Token
- 3.5: 缓存未命中时触发刷新
"""

import asyncio
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, Optional, Awaitable

from app.core.logger import logger
from app.services.oauth.gemini import TokenInfo, mask_token


@dataclass
class CachedToken:
    """
    缓存的 Token 信息
    
    Requirements: 3.4, 5.1
    """
    credential_key: str       # 关联的凭证 key (refresh_token)
    access_token: str
    expires_at: float         # Unix timestamp
    last_refresh_attempt: Optional[float] = None
    refresh_failure_count: int = 0
    last_successful_call: Optional[float] = None
    api_call_failure_count: int = 0  # API 调用连续失败次数
    last_error_message: Optional[str] = None  # 最后一次错误信息
    
    def is_expired(self) -> bool:
        """检查 Token 是否已过期"""
        return time.time() >= self.expires_at
    
    def is_expiring_soon(self, threshold_seconds: int = 300) -> bool:
        """检查 Token 是否即将过期（默认 5 分钟内）"""
        return time.time() >= self.expires_at - threshold_seconds
    
    def needs_refresh(self, threshold_seconds: int = 300) -> bool:
        """
        检查是否需要刷新
        
        Requirements: 2.2
        """
        return self.is_expired() or self.is_expiring_soon(threshold_seconds)
    
    def get_status(self) -> str:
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


# 重试延迟配置（秒）- 指数退避
RETRY_DELAYS = [1, 2, 4]
MAX_RETRIES = 3
# 刷新阈值（秒）- 5 分钟
REFRESH_THRESHOLD = 300
# 检查间隔（秒）- 60 秒
CHECK_INTERVAL = 60
# 连续失败阈值
CONSECUTIVE_FAILURE_THRESHOLD = 3


class TokenCacheService:
    """
    Token 缓存服务（单例）
    
    实现 OAuth Token 的内存缓存和后台自动刷新。
    
    Requirements:
    - 2.1: 定期检查 Token 过期
    - 2.2: 自动刷新即将过期的 Token
    - 2.3: 更新缓存
    - 2.4: 指数退避重试
    - 2.5: 失败后标记凭证失效
    - 3.4: 提供缓存的 Token
    - 3.5: 缓存未命中时刷新
    """
    
    _instance: Optional['TokenCacheService'] = None
    
    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        # 避免重复初始化
        if hasattr(self, '_initialized') and self._initialized:
            return
        
        self._cache: Dict[str, CachedToken] = {}  # credential_key -> CachedToken
        self._refresh_task: Optional[asyncio.Task] = None
        self._running = False
        
        # 回调函数（由外部设置）
        self._refresh_callback: Optional[Callable[[str], Awaitable[Optional[TokenInfo]]]] = None
        self._mark_invalid_callback: Optional[Callable[[str], Awaitable[None]]] = None
        
        self._initialized = True
        
        logger.info("[TokenCache] 初始化 Token 缓存服务")
    
    @classmethod
    def get_instance(cls) -> 'TokenCacheService':
        """获取单例实例"""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance
    
    @classmethod
    def reset_instance(cls) -> None:
        """重置单例实例（用于测试）"""
        if cls._instance is not None:
            cls._instance._cache.clear()
            cls._instance._running = False
            cls._instance._refresh_task = None
        cls._instance = None
    
    def set_refresh_callback(
        self, 
        callback: Callable[[str], Awaitable[Optional[TokenInfo]]]
    ) -> None:
        """
        设置 Token 刷新回调
        
        Args:
            callback: 接收 refresh_token，返回新的 TokenInfo 或 None
        """
        self._refresh_callback = callback
    
    def set_mark_invalid_callback(
        self, 
        callback: Callable[[str], Awaitable[None]]
    ) -> None:
        """
        设置标记凭证失效的回调
        
        Args:
            callback: 接收 credential_key，标记凭证为失效
        """
        self._mark_invalid_callback = callback
    
    async def start(self) -> None:
        """
        启动后台刷新任务
        
        Requirements: 2.1
        """
        if self._running:
            logger.warning("[TokenCache] 后台任务已在运行")
            return
        
        self._running = True
        self._refresh_task = asyncio.create_task(self._refresh_loop())
        logger.info("[TokenCache] 启动后台刷新任务")
    
    async def stop(self) -> None:
        """停止后台刷新任务"""
        self._running = False
        if self._refresh_task:
            self._refresh_task.cancel()
            try:
                await self._refresh_task
            except asyncio.CancelledError:
                pass
            self._refresh_task = None
        logger.info("[TokenCache] 停止后台刷新任务")
    
    async def get_token(self, credential_key: str) -> Optional[str]:
        """
        获取有效的 access_token
        
        如果 Token 不在缓存中或已过期，自动刷新。
        
        Requirements: 3.4, 3.5
        
        Args:
            credential_key: 凭证 key (refresh_token)
            
        Returns:
            有效的 access_token，或 None 如果刷新失败
        """
        cached = self._cache.get(credential_key)
        
        # 缓存命中且未过期
        if cached and not cached.is_expired():
            logger.debug(f"[TokenCache] 缓存命中: {mask_token(credential_key)}")
            return cached.access_token
        
        # 缓存未命中或已过期，触发刷新
        logger.debug(f"[TokenCache] 缓存未命中或已过期，触发刷新: {mask_token(credential_key)}")
        
        token_info = await self._do_refresh(credential_key)
        if token_info:
            return token_info.access_token
        
        return None
    
    def get_cached_token(self, credential_key: str) -> Optional[CachedToken]:
        """
        获取缓存的 Token（不触发刷新）
        
        Args:
            credential_key: 凭证 key
            
        Returns:
            CachedToken 或 None
        """
        return self._cache.get(credential_key)
    
    async def set_token(self, credential_key: str, token_info: TokenInfo) -> None:
        """
        设置 Token 缓存
        
        Requirements: 2.3
        
        Args:
            credential_key: 凭证 key
            token_info: Token 信息
        """
        self._cache[credential_key] = CachedToken(
            credential_key=credential_key,
            access_token=token_info.access_token,
            expires_at=token_info.expires_at,
            refresh_failure_count=0,
            last_successful_call=time.time(),
            api_call_failure_count=0,
            last_error_message=None,
        )
        logger.debug(f"[TokenCache] 设置缓存: {mask_token(credential_key)}, 过期时间: {token_info.expires_at}")
    
    async def remove_token(self, credential_key: str) -> None:
        """
        移除 Token 缓存
        
        Requirements: 4.4
        
        Args:
            credential_key: 凭证 key
        """
        if credential_key in self._cache:
            del self._cache[credential_key]
            logger.debug(f"[TokenCache] 移除缓存: {mask_token(credential_key)}")
    
    def record_successful_call(self, credential_key: str) -> None:
        """
        记录成功的 API 调用
        
        Requirements: 5.1
        
        Args:
            credential_key: 凭证 key
        """
        cached = self._cache.get(credential_key)
        if cached:
            cached.last_successful_call = time.time()
            cached.refresh_failure_count = 0  # 重置刷新失败计数
            cached.api_call_failure_count = 0  # 重置 API 调用失败计数
            cached.last_error_message = None  # 清除错误信息
            logger.debug(f"[TokenCache] 记录成功调用，重置失败计数: {mask_token(credential_key)}")
    
    def record_failed_call(self, credential_key: str, error_message: Optional[str] = None) -> int:
        """
        记录失败的 API 调用
        
        Requirements: 5.1, 5.2
        
        Args:
            credential_key: 凭证 key
            error_message: 可选的错误信息
            
        Returns:
            当前连续失败次数
        """
        cached = self._cache.get(credential_key)
        if cached:
            cached.api_call_failure_count += 1
            if error_message:
                cached.last_error_message = error_message
            logger.debug(f"[TokenCache] 记录失败调用，当前失败次数: {cached.api_call_failure_count}, key: {mask_token(credential_key)}")
            return cached.api_call_failure_count
        return 0
    
    def get_failure_count(self, credential_key: str) -> int:
        """
        获取 API 调用连续失败次数
        
        Requirements: 5.1
        
        Args:
            credential_key: 凭证 key
            
        Returns:
            连续失败次数
        """
        cached = self._cache.get(credential_key)
        if cached:
            return cached.api_call_failure_count
        return 0
    
    def get_last_error(self, credential_key: str) -> Optional[str]:
        """
        获取最后一次错误信息
        
        Requirements: 5.5
        
        Args:
            credential_key: 凭证 key
            
        Returns:
            错误信息或 None
        """
        cached = self._cache.get(credential_key)
        if cached:
            return cached.last_error_message
        return None
    
    def get_cache_size(self) -> int:
        """获取缓存大小"""
        return len(self._cache)
    
    def get_all_cached_keys(self) -> list:
        """获取所有缓存的 credential_key"""
        return list(self._cache.keys())
    
    async def _refresh_loop(self) -> None:
        """
        后台刷新循环
        
        Requirements: 2.1, 2.2
        """
        logger.info("[TokenCache] 开始后台刷新循环")
        
        while self._running:
            try:
                await self._check_and_refresh_all()
                await asyncio.sleep(CHECK_INTERVAL)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"[TokenCache] 刷新循环异常: {e}")
                await asyncio.sleep(CHECK_INTERVAL)
        
        logger.info("[TokenCache] 后台刷新循环结束")
    
    async def _check_and_refresh_all(self) -> None:
        """
        检查并刷新所有即将过期的 Token
        
        Requirements: 2.1, 2.2
        """
        now = time.time()
        tokens_to_refresh = []
        
        for credential_key, cached in self._cache.items():
            if cached.needs_refresh(REFRESH_THRESHOLD):
                tokens_to_refresh.append(credential_key)
        
        if tokens_to_refresh:
            logger.info(f"[TokenCache] 发现 {len(tokens_to_refresh)} 个 Token 需要刷新")
        
        for credential_key in tokens_to_refresh:
            await self._do_refresh(credential_key)
    
    async def _do_refresh(self, credential_key: str) -> Optional[TokenInfo]:
        """
        执行 Token 刷新（带重试）
        
        Requirements: 2.2, 2.3, 2.4, 2.5
        
        Args:
            credential_key: 凭证 key (refresh_token)
            
        Returns:
            新的 TokenInfo 或 None
        """
        if not self._refresh_callback:
            logger.warning("[TokenCache] 未设置刷新回调")
            return None
        
        cached = self._cache.get(credential_key)
        if cached:
            cached.last_refresh_attempt = time.time()
        
        # 指数退避重试
        for attempt, delay in enumerate(RETRY_DELAYS):
            try:
                logger.debug(f"[TokenCache] 刷新尝试 {attempt + 1}/{MAX_RETRIES}: {mask_token(credential_key)}")
                
                token_info = await self._refresh_callback(credential_key)
                
                if token_info:
                    # 刷新成功，更新缓存
                    await self.set_token(credential_key, token_info)
                    logger.info(f"[TokenCache] Token 刷新成功: {mask_token(credential_key)}")
                    return token_info
                else:
                    # 回调返回 None，可能是永久性错误
                    logger.warning(f"[TokenCache] 刷新回调返回 None: {mask_token(credential_key)}")
                    break
                    
            except Exception as e:
                logger.warning(f"[TokenCache] 刷新失败 (尝试 {attempt + 1}): {e}")
                
                # 检查是否是永久性错误
                if hasattr(e, 'details') and e.details.get('is_permanent'):
                    logger.error(f"[TokenCache] 永久性错误，停止重试: {mask_token(credential_key)}")
                    break
                
                if attempt < MAX_RETRIES - 1:
                    await asyncio.sleep(delay)
        
        # 所有重试失败
        if cached:
            cached.refresh_failure_count += 1
            
            if cached.refresh_failure_count >= CONSECUTIVE_FAILURE_THRESHOLD:
                logger.error(f"[TokenCache] 连续 {cached.refresh_failure_count} 次刷新失败，标记凭证失效: {mask_token(credential_key)}")
                
                if self._mark_invalid_callback:
                    try:
                        await self._mark_invalid_callback(credential_key)
                    except Exception as e:
                        logger.error(f"[TokenCache] 标记凭证失效失败: {e}")
        
        return None
    
    def clear(self) -> None:
        """清除所有缓存（用于测试）"""
        self._cache.clear()
        logger.debug("[TokenCache] 清除所有缓存")
