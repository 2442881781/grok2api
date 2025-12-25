"""
Multi-Provider Token Manager - 支持多 Provider 的 Token 管理器

Requirements:
- 12.1: Token 管理页面支持按 Provider 过滤 Token
- 12.2: 添加 Token 时用户选择 Token 所属的 Provider
- 12.4: Token 表格显示 Provider 列
- 12.5: 测试 Token 时使用对应 Provider 的验证方法
- 12.6: Token 池支持 Provider 特定的 Token 格式和验证规则
"""

import orjson
import time
import asyncio
import portalocker
from pathlib import Path
from typing import Dict, Any, Optional, List, Tuple
from enum import Enum

from app.core.exception import ProviderException, ProviderErrorCode
from app.core.logger import logger


class TokenType(str, Enum):
    """Token 类型枚举"""
    # Grok specific types
    SSO_NORMAL = "ssoNormal"
    SSO_SUPER = "ssoSuper"
    # Generic API key type for other providers
    KEYS = "keys"


class TokenStatus(str, Enum):
    """Token 状态枚举"""
    ACTIVE = "active"
    EXPIRED = "expired"
    RATE_LIMITED = "rate_limited"


# Provider 支持的 Token 类型映射
PROVIDER_TOKEN_TYPES: Dict[str, List[TokenType]] = {
    "grok": [TokenType.SSO_NORMAL, TokenType.SSO_SUPER],
    "openai": [TokenType.KEYS],
    "claude": [TokenType.KEYS],
    "gemini": [TokenType.KEYS],
}

# 默认 Token 数据结构
DEFAULT_TOKEN_DATA = {
    "grok": {
        TokenType.SSO_NORMAL.value: {},
        TokenType.SSO_SUPER.value: {},
    },
    "openai": {
        TokenType.KEYS.value: {},
    },
    "claude": {
        TokenType.KEYS.value: {},
    },
    "gemini": {
        TokenType.KEYS.value: {},
    },
}

MAX_FAILURES = 3


class TokenManager:
    """
    Multi-Provider Token Manager (单例模式)
    
    支持多个 AI Provider 的 Token 池管理，每个 Provider 的 Token 相互隔离。
    """
    
    _instance: Optional['TokenManager'] = None
    _lock = asyncio.Lock()

    def __new__(cls) -> 'TokenManager':
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if hasattr(self, '_initialized'):
            return

        self.token_file = Path(__file__).parents[3] / "data" / "token.json"
        self._file_lock = asyncio.Lock()
        self.token_file.parent.mkdir(parents=True, exist_ok=True)
        self._storage = None
        self.token_data: Optional[Dict[str, Any]] = None
        
        # 批量保存队列
        self._save_pending = False
        self._save_task = None
        self._shutdown = False
        
        self._initialized = True
        logger.debug(f"[TokenManager] 初始化完成: {self.token_file}")

    def set_storage(self, storage) -> None:
        """设置存储实例"""
        self._storage = storage

    async def _load_data(self) -> None:
        """异步加载 Token 数据（支持多进程）"""
        try:
            if self.token_file.exists():
                async with self._file_lock:
                    with open(self.token_file, "r", encoding="utf-8") as f:
                        portalocker.lock(f, portalocker.LOCK_SH)
                        try:
                            content = f.read()
                            loaded_data = orjson.loads(content)
                            # 迁移旧格式数据
                            self.token_data = self._migrate_data(loaded_data)
                        finally:
                            portalocker.unlock(f)
            else:
                self.token_data = self._get_default_data()
                logger.debug("[TokenManager] 创建新数据文件")
        except Exception as e:
            logger.error(f"[TokenManager] 加载失败: {e}")
            self.token_data = self._get_default_data()

    def _get_default_data(self) -> Dict[str, Any]:
        """获取默认数据结构"""
        return {
            provider: {t.value: {} for t in types}
            for provider, types in PROVIDER_TOKEN_TYPES.items()
        }

    def _migrate_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        迁移旧格式数据到新格式
        
        旧格式: {"ssoNormal": {...}, "ssoSuper": {...}}
        新格式: {"grok": {"ssoNormal": {...}, "ssoSuper": {...}}, "openai": {...}, ...}
        """
        # 检查是否是旧格式（顶层有 ssoNormal 或 ssoSuper）
        if "ssoNormal" in data or "ssoSuper" in data:
            logger.info("[TokenManager] 检测到旧格式数据，正在迁移...")
            new_data = self._get_default_data()
            new_data["grok"][TokenType.SSO_NORMAL.value] = data.get("ssoNormal", {})
            new_data["grok"][TokenType.SSO_SUPER.value] = data.get("ssoSuper", {})
            return new_data
        
        # 确保所有 Provider 都存在
        result = self._get_default_data()
        for provider in result:
            if provider in data:
                for token_type in result[provider]:
                    if token_type in data[provider]:
                        result[provider][token_type] = data[provider][token_type]
        
        return result

    async def _save_data(self) -> None:
        """保存 Token 数据（支持多进程）"""
        try:
            if not self._storage:
                async with self._file_lock:
                    with open(self.token_file, "w", encoding="utf-8") as f:
                        portalocker.lock(f, portalocker.LOCK_EX)
                        try:
                            content = orjson.dumps(
                                self.token_data, 
                                option=orjson.OPT_INDENT_2
                            ).decode()
                            f.write(content)
                            f.flush()
                        finally:
                            portalocker.unlock(f)
            else:
                await self._storage.save_tokens(self.token_data)
        except IOError as e:
            logger.error(f"[TokenManager] 保存失败: {e}")
            raise ProviderException(
                message=f"保存失败: {e}",
                error_code=ProviderErrorCode.PROVIDER_ERROR,
                details={"file": str(self.token_file)}
            )

    def _mark_dirty(self) -> None:
        """标记有待保存的数据"""
        self._save_pending = True

    async def _batch_save_worker(self) -> None:
        """批量保存后台任务"""
        from app.core.config import setting
        
        interval = setting.global_config.get("batch_save_interval", 1.0)
        logger.info(f"[TokenManager] 存储任务已启动，间隔: {interval}s")
        
        while not self._shutdown:
            await asyncio.sleep(interval)
            
            if self._save_pending and not self._shutdown:
                try:
                    await self._save_data()
                    self._save_pending = False
                    logger.debug("[TokenManager] 存储完成")
                except Exception as e:
                    logger.error(f"[TokenManager] 存储失败: {e}")

    async def start_batch_save(self) -> None:
        """启动批量保存任务"""
        if self._save_task is None:
            self._save_task = asyncio.create_task(self._batch_save_worker())
            logger.info("[TokenManager] 存储任务已创建")

    async def shutdown(self) -> None:
        """关闭并刷新所有待保存数据"""
        self._shutdown = True
        
        if self._save_task:
            self._save_task.cancel()
            try:
                await self._save_task
            except asyncio.CancelledError:
                pass
        
        if self._save_pending:
            await self._save_data()
            logger.info("[TokenManager] 关闭时刷新完成")

    def _reload_if_needed(self) -> None:
        """在多进程模式下重新加载数据"""
        if self._storage:
            return
        
        try:
            if self.token_file.exists():
                with open(self.token_file, "r", encoding="utf-8") as f:
                    portalocker.lock(f, portalocker.LOCK_SH)
                    try:
                        content = f.read()
                        loaded_data = orjson.loads(content)
                        self.token_data = self._migrate_data(loaded_data)
                    finally:
                        portalocker.unlock(f)
        except Exception as e:
            logger.warning(f"[TokenManager] 重新加载失败: {e}")

    # ==================== Provider-Specific Methods ====================

    def get_supported_providers(self) -> List[str]:
        """获取支持的 Provider 列表"""
        return list(PROVIDER_TOKEN_TYPES.keys())

    def get_token_types_for_provider(self, provider: str) -> List[TokenType]:
        """获取指定 Provider 支持的 Token 类型"""
        return PROVIDER_TOKEN_TYPES.get(provider, [])

    def get_tokens_by_provider(self, provider: str) -> Dict[str, Dict[str, Any]]:
        """
        获取指定 Provider 的所有 Token
        
        Args:
            provider: Provider 名称
            
        Returns:
            该 Provider 的所有 Token 数据
        """
        if self.token_data is None:
            return {}
        
        if provider not in self.token_data:
            return {}
        
        return self.token_data[provider].copy()

    def get_all_tokens(self) -> Dict[str, Any]:
        """获取所有 Token 数据"""
        if self.token_data is None:
            return {}
        return self.token_data.copy()

    def get_tokens_flat(self, provider: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        获取扁平化的 Token 列表（用于前端显示）
        
        Args:
            provider: 可选的 Provider 过滤器
            
        Returns:
            Token 列表，每个 Token 包含 provider 和 token_type 字段
        """
        if self.token_data is None:
            return []
        
        result = []
        providers = [provider] if provider else self.token_data.keys()
        
        for p in providers:
            if p not in self.token_data:
                continue
            
            for token_type, tokens in self.token_data[p].items():
                for token_key, token_info in tokens.items():
                    result.append({
                        "provider": p,
                        "token_type": token_type,
                        "token": token_key,
                        **token_info
                    })
        
        return result

    async def add_token(
        self, 
        provider: str, 
        token_type: TokenType, 
        tokens: List[str]
    ) -> int:
        """
        添加 Token 到指定 Provider
        
        Args:
            provider: Provider 名称
            token_type: Token 类型
            tokens: Token 列表
            
        Returns:
            成功添加的 Token 数量
        """
        if not tokens:
            return 0
        
        if provider not in self.token_data:
            raise ProviderException(
                message=f"Unknown provider: {provider}",
                error_code=ProviderErrorCode.PROVIDER_NOT_FOUND,
                provider=provider
            )
        
        if token_type.value not in self.token_data[provider]:
            raise ProviderException(
                message=f"Invalid token type {token_type} for provider {provider}",
                error_code=ProviderErrorCode.INVALID_CONFIG,
                provider=provider,
                details={"token_type": token_type.value}
            )
        
        count = 0
        for token in tokens:
            if not token or not token.strip():
                continue
            
            token = token.strip()
            self.token_data[provider][token_type.value][token] = {
                "createdTime": int(time.time() * 1000),
                "status": TokenStatus.ACTIVE.value,
                "failedCount": 0,
                "lastFailureTime": None,
                "lastFailureReason": None,
                "tags": [],
                "note": "",
                # Grok-specific fields
                **({"remainingQueries": -1, "heavyremainingQueries": -1} 
                   if provider == "grok" else {})
            }
            count += 1
        
        self._mark_dirty()
        logger.info(f"[TokenManager] 添加 {count} 个 {provider}/{token_type.value} Token")
        return count

    async def delete_token(
        self, 
        provider: str, 
        token_type: TokenType, 
        tokens: List[str]
    ) -> int:
        """
        删除指定 Provider 的 Token
        
        Args:
            provider: Provider 名称
            token_type: Token 类型
            tokens: 要删除的 Token 列表
            
        Returns:
            成功删除的 Token 数量
        """
        if not tokens:
            return 0
        
        if provider not in self.token_data:
            return 0
        
        if token_type.value not in self.token_data[provider]:
            return 0
        
        count = 0
        for token in tokens:
            if token in self.token_data[provider][token_type.value]:
                del self.token_data[provider][token_type.value][token]
                count += 1
        
        self._mark_dirty()
        logger.info(f"[TokenManager] 删除 {count} 个 {provider}/{token_type.value} Token")
        return count

    async def update_token_tags(
        self, 
        provider: str, 
        token_type: TokenType, 
        token: str, 
        tags: List[str]
    ) -> None:
        """更新 Token 标签"""
        if provider not in self.token_data:
            raise ProviderException(
                message=f"Unknown provider: {provider}",
                error_code=ProviderErrorCode.PROVIDER_NOT_FOUND,
                provider=provider
            )
        
        if token_type.value not in self.token_data[provider]:
            raise ProviderException(
                message=f"Invalid token type for provider",
                error_code=ProviderErrorCode.INVALID_CONFIG,
                provider=provider
            )
        
        if token not in self.token_data[provider][token_type.value]:
            raise ProviderException(
                message="Token not found",
                error_code=ProviderErrorCode.AUTH_FAILED,
                provider=provider
            )
        
        cleaned = [t.strip() for t in tags if t and t.strip()]
        self.token_data[provider][token_type.value][token]["tags"] = cleaned
        self._mark_dirty()
        logger.info(f"[TokenManager] 更新标签: {provider}/{token[:10]}... -> {cleaned}")

    async def update_token_note(
        self, 
        provider: str, 
        token_type: TokenType, 
        token: str, 
        note: str
    ) -> None:
        """更新 Token 备注"""
        if provider not in self.token_data:
            raise ProviderException(
                message=f"Unknown provider: {provider}",
                error_code=ProviderErrorCode.PROVIDER_NOT_FOUND,
                provider=provider
            )
        
        if token_type.value not in self.token_data[provider]:
            raise ProviderException(
                message=f"Invalid token type for provider",
                error_code=ProviderErrorCode.INVALID_CONFIG,
                provider=provider
            )
        
        if token not in self.token_data[provider][token_type.value]:
            raise ProviderException(
                message="Token not found",
                error_code=ProviderErrorCode.AUTH_FAILED,
                provider=provider
            )
        
        self.token_data[provider][token_type.value][token]["note"] = note.strip()
        self._mark_dirty()
        logger.info(f"[TokenManager] 更新备注: {provider}/{token[:10]}...")

    async def update_token_value(
        self, 
        provider: str, 
        token_type: TokenType, 
        old_token: str, 
        new_token: str
    ) -> None:
        """
        更新 Token 值（替换旧 token 为新 token，保留元数据）
        
        Args:
            provider: Provider 名称
            token_type: Token 类型
            old_token: 旧 Token 值
            new_token: 新 Token 值
        """
        if provider not in self.token_data:
            raise ProviderException(
                message=f"Unknown provider: {provider}",
                error_code=ProviderErrorCode.PROVIDER_NOT_FOUND,
                provider=provider
            )
        
        if token_type.value not in self.token_data[provider]:
            raise ProviderException(
                message=f"Invalid token type for provider",
                error_code=ProviderErrorCode.INVALID_CONFIG,
                provider=provider
            )
        
        if old_token not in self.token_data[provider][token_type.value]:
            raise ProviderException(
                message="Token not found",
                error_code=ProviderErrorCode.AUTH_FAILED,
                provider=provider
            )
        
        new_token = new_token.strip()
        if not new_token:
            raise ProviderException(
                message="New token cannot be empty",
                error_code=ProviderErrorCode.INVALID_REQUEST,
                provider=provider
            )
        
        # 如果新旧 token 相同，不做任何操作
        if old_token == new_token:
            return
        
        # 检查新 token 是否已存在
        if new_token in self.token_data[provider][token_type.value]:
            raise ProviderException(
                message="New token already exists",
                error_code=ProviderErrorCode.INVALID_REQUEST,
                provider=provider
            )
        
        # 获取旧 token 的元数据
        old_data = self.token_data[provider][token_type.value][old_token].copy()
        
        # 删除旧 token
        del self.token_data[provider][token_type.value][old_token]
        
        # 添加新 token，保留元数据
        self.token_data[provider][token_type.value][new_token] = old_data
        
        self._mark_dirty()
        logger.info(f"[TokenManager] 更新 Token: {provider}/{old_token[:10]}... -> {new_token[:10]}...")

    def get_token_count(self, provider: Optional[str] = None) -> Dict[str, int]:
        """
        获取 Token 统计
        
        Args:
            provider: 可选的 Provider 过滤器
            
        Returns:
            按 Provider 分组的 Token 数量
        """
        if self.token_data is None:
            return {}
        
        result = {}
        providers = [provider] if provider else self.token_data.keys()
        
        for p in providers:
            if p not in self.token_data:
                continue
            
            count = sum(
                len(tokens) 
                for tokens in self.token_data[p].values()
            )
            result[p] = count
        
        return result

    def find_token(
        self, 
        provider: str, 
        token: str
    ) -> Tuple[Optional[str], Optional[Dict[str, Any]]]:
        """
        在指定 Provider 中查找 Token
        
        Args:
            provider: Provider 名称
            token: Token 值
            
        Returns:
            (token_type, token_data) 或 (None, None)
        """
        if provider not in self.token_data:
            return None, None
        
        for token_type, tokens in self.token_data[provider].items():
            if token in tokens:
                return token_type, tokens[token]
        
        return None, None

    async def record_failure(
        self, 
        provider: str, 
        token: str, 
        status: int, 
        message: str
    ) -> None:
        """记录 Token 失败"""
        token_type, data = self.find_token(provider, token)
        if not data:
            logger.warning(f"[TokenManager] 未找到 Token: {provider}/{token[:10]}...")
            return
        
        data["failedCount"] = data.get("failedCount", 0) + 1
        data["lastFailureTime"] = int(time.time() * 1000)
        data["lastFailureReason"] = f"{status}: {message}"
        
        logger.warning(
            f"[TokenManager] 失败: {provider}/{token[:10]}... (状态:{status}), "
            f"次数: {data['failedCount']}/{MAX_FAILURES}, 原因: {message}"
        )
        
        if 400 <= status < 500 and data["failedCount"] >= MAX_FAILURES:
            data["status"] = TokenStatus.EXPIRED.value
            logger.error(
                f"[TokenManager] 标记失效: {provider}/{token[:10]}... "
                f"(连续{status}错误{data['failedCount']}次)"
            )
        
        self._mark_dirty()

    async def reset_failure(self, provider: str, token: str) -> None:
        """重置 Token 失败计数"""
        token_type, data = self.find_token(provider, token)
        if not data:
            return
        
        if data.get("failedCount", 0) > 0:
            data["failedCount"] = 0
            data["lastFailureTime"] = None
            data["lastFailureReason"] = None
            self._mark_dirty()
            logger.info(f"[TokenManager] 重置失败计数: {provider}/{token[:10]}...")


# 全局实例
token_manager = TokenManager()
