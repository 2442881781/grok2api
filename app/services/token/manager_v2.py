"""
统一凭证管理器 - 支持多 Provider 的凭证管理

基于 CredentialStorage 接口，支持:
- MySQL 结构化存储
- 文件存储

这是唯一的凭证管理器，所有 Provider 都使用此管理器。
"""

import time
import asyncio
from typing import Dict, Any, Optional, List, Tuple
from enum import Enum

from app.core.exception import ProviderException, ProviderErrorCode
from app.core.logger import logger
from app.core.credential_storage import BaseCredentialStorage, CredentialRecord


class TokenType(str, Enum):
    """Token 类型枚举"""
    SSO_NORMAL = "ssoNormal"
    SSO_SUPER = "ssoSuper"
    KEYS = "keys"
    OAUTH = "oauth"  # 通用 OAuth 凭证类型
    OAUTH_CLI = "oauth-cli"  # Gemini CLI OAuth 凭证类型
    OAUTH_WEB = "oauth-web"  # Claude Web OAuth 凭证类型
    OAUTH_WEB_B = "oauth-web-b"  # Gemini Web OAuth 商业版
    OAUTH_WEB_C = "oauth-web-c"  # Gemini Web OAuth 消费者版
    KIRO = "kiro"  # Kiro (AWS CodeWhisperer)


class TokenStatus(str, Enum):
    """Token 状态枚举"""
    ACTIVE = "active"
    EXPIRED = "expired"
    RATE_LIMITED = "rate_limited"
    DISABLED = "disabled"


# Provider 支持的 Token 类型映射
# Requirements: 3.1 - Gemini 支持 keys 和 oauth-cli 两种凭证类型
PROVIDER_TOKEN_TYPES: Dict[str, List[TokenType]] = {
    "grok": [TokenType.SSO_NORMAL, TokenType.SSO_SUPER],
    "openai": [TokenType.KEYS],
    "claude": [TokenType.KEYS, TokenType.OAUTH, TokenType.OAUTH_WEB],
    "gemini": [TokenType.KEYS, TokenType.OAUTH, TokenType.OAUTH_CLI, TokenType.OAUTH_WEB, TokenType.OAUTH_WEB_B, TokenType.OAUTH_WEB_C],
    "kiro": [TokenType.KIRO],
    "vertex-gemini": [TokenType.KEYS],  # Vertex AI Gemini 使用 API Key
}

MAX_FAILURES = 3


class CredentialManager:
    """
    统一凭证管理器 (单例模式)
    
    使用 CredentialStorage 接口，支持 MySQL 和文件存储。
    所有 Provider 的凭证都通过此管理器管理。
    """
    
    _instance: Optional['CredentialManager'] = None

    def __new__(cls) -> 'CredentialManager':
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if hasattr(self, '_initialized'):
            return

        self._storage: Optional[BaseCredentialStorage] = None
        self._initialized = True
        # Round Robin 索引，按 provider 分别维护
        self._round_robin_index: Dict[str, int] = {}
        logger.debug("[CredentialManager] 初始化完成")

    def set_storage(self, storage: BaseCredentialStorage) -> None:
        """设置存储实例"""
        self._storage = storage
        logger.info("[CredentialManager] 存储已设置")

    def _ensure_storage(self) -> BaseCredentialStorage:
        """确保存储已初始化"""
        if not self._storage:
            raise RuntimeError("CredentialManager 存储未初始化")
        return self._storage

    # ==================== Provider 相关方法 ====================

    def get_supported_providers(self) -> List[str]:
        """获取支持的 Provider 列表"""
        return list(PROVIDER_TOKEN_TYPES.keys())

    def get_token_types_for_provider(self, provider: str) -> List[TokenType]:
        """获取指定 Provider 支持的 Token 类型"""
        return PROVIDER_TOKEN_TYPES.get(provider, [])

    def _validate_provider_type(self, provider: str, token_type: TokenType) -> None:
        """验证 provider 和 token_type 的有效性"""
        if provider not in PROVIDER_TOKEN_TYPES:
            raise ProviderException(
                message=f"Unknown provider: {provider}",
                error_code=ProviderErrorCode.PROVIDER_NOT_FOUND,
                provider=provider
            )
        
        valid_types = [t.value for t in PROVIDER_TOKEN_TYPES[provider]]
        if token_type.value not in valid_types:
            raise ProviderException(
                message=f"Invalid token type {token_type} for provider {provider}",
                error_code=ProviderErrorCode.INVALID_CONFIG,
                provider=provider,
                details={"token_type": token_type.value, "valid_types": valid_types}
            )

    # ==================== 查询方法 ====================

    async def get_tokens_by_provider(self, provider: str) -> Dict[str, Dict[str, Any]]:
        """
        获取指定 Provider 的所有 Token（旧格式，兼容现有代码）
        
        Returns:
            {token_type: {token_key: token_data}}
        """
        storage = self._ensure_storage()
        records = await storage.get_all(provider=provider)
        
        result: Dict[str, Dict[str, Any]] = {}
        for record in records:
            if record.credential_type not in result:
                result[record.credential_type] = {}
            result[record.credential_type][record.credential_key] = record.to_legacy_dict()
        
        return result

    def get_tokens_by_provider_sync(self, provider: str) -> Dict[str, Dict[str, Any]]:
        """
        同步获取指定 Provider 的所有 Token（用于 select_token 等同步方法）
        """
        storage = self._ensure_storage()
        
        # 使用 FileCredentialStorage 的同步方法
        from app.core.credential_file import FileCredentialStorage
        if isinstance(storage, FileCredentialStorage):
            return storage.get_tokens_by_provider(provider)
        
        # MySQL 存储需要异步，这里尝试在事件循环中运行
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # 如果已经在事件循环中，返回空（不应该发生）
                logger.warning("[CredentialManager] 在事件循环中调用同步方法")
                return {}
            return loop.run_until_complete(self.get_tokens_by_provider(provider))
        except RuntimeError:
            return asyncio.run(self.get_tokens_by_provider(provider))

    async def get_all_tokens(self) -> Dict[str, Any]:
        """获取所有 Token 数据（旧格式）"""
        storage = self._ensure_storage()
        records = await storage.get_all()
        
        result: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for record in records:
            if record.provider not in result:
                result[record.provider] = {}
            if record.credential_type not in result[record.provider]:
                result[record.provider][record.credential_type] = {}
            result[record.provider][record.credential_type][record.credential_key] = record.to_legacy_dict()
        
        return result

    async def get_tokens_flat(self, provider: Optional[str] = None) -> List[Dict[str, Any]]:
        """获取扁平化的 Token 列表（用于前端显示）"""
        storage = self._ensure_storage()
        records = await storage.get_all(provider=provider)
        
        return [
            {
                "provider": r.provider,
                "token_type": r.credential_type,
                "token": r.credential_key,
                **r.to_legacy_dict()
            }
            for r in records
        ]

    async def find_token(
        self, 
        provider: str, 
        token: str
    ) -> Tuple[Optional[str], Optional[Dict[str, Any]]]:
        """
        在指定 Provider 中查找 Token
        
        Returns:
            (token_type, token_data) 或 (None, None)
        """
        storage = self._ensure_storage()
        
        # 遍历该 provider 支持的所有类型
        for token_type in PROVIDER_TOKEN_TYPES.get(provider, []):
            record = await storage.get_by_key(provider, token_type.value, token)
            if record:
                return record.credential_type, record.to_legacy_dict()
        
        return None, None

    async def get_token_count(self, provider: Optional[str] = None) -> Dict[str, int]:
        """获取 Token 统计"""
        storage = self._ensure_storage()
        stats = await storage.get_stats(provider)
        
        return {p: s["total"] for p, s in stats.items()}

    # ==================== 增删改方法 ====================

    async def add_token(
        self, 
        provider: str, 
        token_type: TokenType, 
        tokens: List[str],
        cache_enabled: bool = False,
        cache_ttl_seconds: Optional[int] = None
    ) -> int:
        """添加 Token"""
        if not tokens:
            return 0
        
        self._validate_provider_type(provider, token_type)
        storage = self._ensure_storage()
        
        records = []
        now = int(time.time() * 1000)
        
        for token in tokens:
            if not token or not token.strip():
                continue
            
            token = token.strip()
            record = CredentialRecord(
                provider=provider,
                credential_type=token_type.value,
                credential_key=token,
                status=TokenStatus.ACTIVE.value,
                failed_count=0,
                remaining_queries=-1,
                heavy_remaining_queries=-1,
                tags=[],
                note="",
                cache_enabled=cache_enabled,
                cache_ttl_seconds=cache_ttl_seconds,
                created_at=now,
            )
            records.append(record)
        
        count = await storage.add_batch(records)
        logger.info(f"[CredentialManager] 添加 {count} 个 {provider}/{token_type.value} Token")
        return count

    async def delete_token(
        self, 
        provider: str, 
        token_type: TokenType, 
        tokens: List[str]
    ) -> int:
        """
        删除 Token
        
        Requirements: 4.4 - 删除 OAuth 凭证时同步清理 TokenCache
        """
        if not tokens:
            return 0
        
        storage = self._ensure_storage()
        count = await storage.delete_batch(provider, token_type.value, tokens)
        
        # Requirements: 4.4 - 如果是 OAuth CLI 凭证，同步清理 TokenCache
        if token_type == TokenType.OAUTH_CLI:
            try:
                from app.services.oauth.token_cache import TokenCacheService
                token_cache = TokenCacheService.get_instance()
                for token in tokens:
                    await token_cache.remove_token(token)
                logger.debug(f"[CredentialManager] 清理 {len(tokens)} 个 OAuth CLI Token 缓存")
            except Exception as e:
                # 缓存清理失败不影响删除操作
                logger.warning(f"[CredentialManager] 清理 OAuth CLI Token 缓存失败: {e}")
        
        logger.info(f"[CredentialManager] 删除 {count} 个 {provider}/{token_type.value} Token")
        return count

    async def update_token_tags(
        self, 
        provider: str, 
        token_type: TokenType, 
        token: str, 
        tags: List[str]
    ) -> None:
        """更新 Token 标签"""
        self._validate_provider_type(provider, token_type)
        storage = self._ensure_storage()
        
        cleaned = [t.strip() for t in tags if t and t.strip()]
        success = await storage.update_tags(provider, token_type.value, token, cleaned)
        
        if not success:
            raise ProviderException(
                message="Token not found",
                error_code=ProviderErrorCode.AUTH_FAILED,
                provider=provider
            )
        
        logger.info(f"[CredentialManager] 更新标签: {provider}/{token[:10]}... -> {cleaned}")

    async def update_token_note(
        self, 
        provider: str, 
        token_type: TokenType, 
        token: str, 
        note: str
    ) -> None:
        """更新 Token 备注"""
        self._validate_provider_type(provider, token_type)
        storage = self._ensure_storage()
        
        success = await storage.update_note(provider, token_type.value, token, note.strip())
        
        if not success:
            raise ProviderException(
                message="Token not found",
                error_code=ProviderErrorCode.AUTH_FAILED,
                provider=provider
            )
        
        logger.info(f"[CredentialManager] 更新备注: {provider}/{token[:10]}...")

    async def update_token_account(
        self, 
        provider: str, 
        token_type: TokenType, 
        token: str, 
        account: str
    ) -> None:
        """更新 Token 账号"""
        self._validate_provider_type(provider, token_type)
        storage = self._ensure_storage()
        
        success = await storage.update_account(provider, token_type.value, token, account.strip())
        
        if not success:
            raise ProviderException(
                message="Token not found",
                error_code=ProviderErrorCode.AUTH_FAILED,
                provider=provider
            )
        
        logger.info(f"[CredentialManager] 更新账号: {provider}/{token[:10]}...")

    async def update_token_value(
        self, 
        provider: str, 
        token_type: TokenType, 
        old_token: str, 
        new_token: str
    ) -> None:
        """更新 Token 值"""
        self._validate_provider_type(provider, token_type)
        storage = self._ensure_storage()
        
        new_token = new_token.strip()
        if not new_token:
            raise ProviderException(
                message="New token cannot be empty",
                error_code=ProviderErrorCode.INVALID_REQUEST,
                provider=provider
            )
        
        if old_token == new_token:
            return
        
        # 检查新 token 是否已存在
        existing = await storage.get_by_key(provider, token_type.value, new_token)
        if existing:
            raise ProviderException(
                message="New token already exists",
                error_code=ProviderErrorCode.INVALID_REQUEST,
                provider=provider
            )
        
        success = await storage.update_key(provider, token_type.value, old_token, new_token)
        
        if not success:
            raise ProviderException(
                message="Token not found",
                error_code=ProviderErrorCode.AUTH_FAILED,
                provider=provider
            )
        
        logger.info(f"[CredentialManager] 更新 Token: {provider}/{old_token[:10]}... -> {new_token[:10]}...")

    # ==================== 状态管理方法 ====================

    async def record_failure(
        self, 
        provider: str, 
        token: str, 
        status: int, 
        message: str
    ) -> None:
        """记录 Token 失败"""
        storage = self._ensure_storage()
        
        # 先查找 token
        token_type, data = await self.find_token(provider, token)
        if not data:
            logger.warning(f"[CredentialManager] 未找到 Token: {provider}/{token[:10]}...")
            return
        
        reason = f"{status}: {message}"
        await storage.record_failure(provider, token_type, token, reason)
        
        # 标记失效的逻辑：
        # 1. 明确的授权错误 (401, 403, 407)
        # 2. 连续失败达到上限 (MAX_FAILURES)
        should_expire = False
        
        # 即使记录失败了，也要确保获取到了最新的记录
        record = await storage.get_by_key(provider, token_type, token)
        if record:
            logger.warning(
                f"[CredentialManager] 失败: {provider}/{token[:10]}... (状态:{status}), "
                f"次数: {record.failed_count}/{MAX_FAILURES}, 原因: {message}"
            )
            
            if status in (401, 403, 407):
                should_expire = True
                logger.info(f"[CredentialManager] 触发立即失效: {provider}/{token[:10]}... (状态:{status})")
            elif record.failed_count >= MAX_FAILURES:
                should_expire = True
                logger.info(f"[CredentialManager] 触发连续失败失效: {provider}/{token[:10]}... (达到{MAX_FAILURES}次)")
            
            if should_expire:
                await storage.update_status(provider, token_type, token, TokenStatus.EXPIRED.value)
                logger.error(
                    f"[CredentialManager] 标记失效完成: {provider}/{token[:10]}... "
                    f"(状态:{status}, 连续失败:{record.failed_count})"
                )

    async def reset_failure(self, provider: str, token: str) -> None:
        """重置 Token 失败计数"""
        storage = self._ensure_storage()
        
        token_type, data = await self.find_token(provider, token)
        if not data:
            return
        
        if data.get("failedCount", 0) > 0:
            await storage.reset_failure(provider, token_type, token)
            logger.info(f"[CredentialManager] 重置失败计数: {provider}/{token[:10]}...")

    async def update_queries(
        self, 
        provider: str, 
        token: str, 
        remaining: int, 
        heavy_remaining: int
    ) -> None:
        """更新查询次数"""
        storage = self._ensure_storage()
        
        token_type, _ = await self.find_token(provider, token)
        if token_type:
            await storage.update_queries(provider, token_type, token, remaining, heavy_remaining)

    # ==================== 负载均衡方法 ====================

    async def get_active_credentials(
        self, 
        provider: str,
        allowed_list: Optional[List[str]] = None
    ) -> List[CredentialRecord]:
        """
        获取指定 Provider 的所有活跃凭证
        
        Args:
            provider: Provider 名称
            allowed_list: 可选的允许凭证列表 (凭证 key)
            
        Returns:
            活跃凭证列表
        """
        storage = self._ensure_storage()
        records = await storage.get_all(provider=provider, status=TokenStatus.ACTIVE.value)
        
        # Filter by allowed_list if provided
        if allowed_list is not None and len(allowed_list) > 0:
            allowed_set = set(allowed_list)
            records = [r for r in records if r.credential_key in allowed_set]
            
        return records

    async def select_credential_round_robin(
        self, 
        provider: str,
        allowed_list: Optional[List[str]] = None
    ) -> Optional[CredentialRecord]:
        """
        使用 Round Robin 算法选择下一个可用凭证
        
        均匀分配请求到不同凭证，避免某个凭证压力过大。
        
        Args:
            provider: Provider 名称
            allowed_list: 可选的允许凭证列表
            
        Returns:
            选中的凭证记录，或 None 如果没有可用凭证
        """
        credentials = await self.get_active_credentials(provider, allowed_list)
        
        if not credentials:
            logger.warning(f"[CredentialManager] {provider} 没有可用凭证 (filtered={allowed_list is not None})")
            return None
        
        # 获取当前 provider 的索引
        if provider not in self._round_robin_index:
            self._round_robin_index[provider] = 0
        
        # Round Robin 选择
        index = self._round_robin_index[provider] % len(credentials)
        self._round_robin_index[provider] = (index + 1) % len(credentials)
        
        selected = credentials[index]
        logger.info(
            f"[CredentialManager] Round Robin 选择 {provider} 凭证 "
            f"[{index + 1}/{len(credentials)}]: {selected.credential_type}/{selected.credential_key[:10]}..."
        )
        
        return selected

    async def select_credential_with_callback(
        self, 
        provider: str,
        validator: Optional[callable] = None,
        allowed_list: Optional[List[str]] = None
    ) -> Optional[CredentialRecord]:
        """
        使用 Round Robin 选择凭证，支持自定义验证回调
        
        如果选中的凭证验证失败，会尝试下一个，直到找到可用的或遍历完所有凭证。
        
        Args:
            provider: Provider 名称
            validator: 可选的异步验证函数，接收 CredentialRecord，返回 bool
            allowed_list: 可选的允许凭证列表
            
        Returns:
            选中的凭证记录，或 None 如果没有可用凭证
        """
        credentials = await self.get_active_credentials(provider, allowed_list)
        
        if not credentials:
            logger.warning(f"[CredentialManager] {provider} 没有可用凭证 (filtered={allowed_list is not None})")
            return None
        
        # 获取当前 provider 的索引
        if provider not in self._round_robin_index:
            self._round_robin_index[provider] = 0
        
        start_index = self._round_robin_index[provider] % len(credentials)
        
        # 尝试所有凭证
        for i in range(len(credentials)):
            index = (start_index + i) % len(credentials)
            credential = credentials[index]
            
            # 如果有验证器，执行验证
            if validator:
                try:
                    if asyncio.iscoroutinefunction(validator):
                        is_valid = await validator(credential)
                    else:
                        is_valid = validator(credential)
                    
                    if not is_valid:
                        logger.debug(f"[CredentialManager] 凭证验证失败，跳过: {credential.credential_key[:10]}...")
                        continue
                except Exception as e:
                    logger.warning(f"[CredentialManager] 凭证验证异常: {e}")
                    continue
            
            # 更新索引到下一个
            self._round_robin_index[provider] = (index + 1) % len(credentials)
            
            logger.info(
                f"[CredentialManager] Round Robin 选择 {provider} 凭证 "
                f"[{index + 1}/{len(credentials)}]: {credential.credential_type}/{credential.credential_key[:10]}..."
            )
            return credential
        
        logger.warning(f"[CredentialManager] {provider} 所有凭证都不可用")
        return None


# 全局实例 - 统一的凭证管理器
credential_manager = CredentialManager()

# 兼容旧代码的别名
token_manager_v2 = credential_manager
