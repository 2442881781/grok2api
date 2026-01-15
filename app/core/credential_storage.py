"""
结构化凭证存储层 - 每个凭证一行，支持索引查询和单独更新

表结构:
CREATE TABLE credentials (
    id INT AUTO_INCREMENT PRIMARY KEY,
    provider VARCHAR(50) NOT NULL,
    credential_type VARCHAR(50) NOT NULL,
    credential_key VARCHAR(500) NOT NULL,
    status VARCHAR(20) DEFAULT 'active',
    failed_count INT DEFAULT 0,
    last_failure_time BIGINT NULL,
    last_failure_reason VARCHAR(500) NULL,
    remaining_queries INT DEFAULT -1,
    heavy_remaining_queries INT DEFAULT -1,
    tags JSON,
    note TEXT,
    created_at BIGINT NOT NULL,
    updated_at BIGINT NOT NULL,
    UNIQUE KEY uk_credential (provider, credential_type, credential_key(255)),
    INDEX idx_provider_status (provider, status),
    INDEX idx_provider_type (provider, credential_type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

凭证类型说明:
- sso / ssoSuper: Grok SSO 凭证
- keys: API Key 凭证 (OpenAI, Claude, Gemini)
- oauth: OAuth 凭证 (Gemini OAuth)
  - credential_key: refresh_token
  - account: Google 邮箱
  - 需要配合 TokenCacheService 使用，获取 access_token

Requirements: 3.1 - 支持 credential_type 值为 "keys" 和 "oauth"
"""

import time
import asyncio
import orjson
from typing import Dict, Any, Optional, List, Literal
from abc import ABC, abstractmethod

from app.core.logger import logger


# 凭证类型常量
# Requirements: 3.1 - 支持 credential_type 值为 "keys" 和 "oauth-cli" for provider="gemini"
CREDENTIAL_TYPE_SSO = "sso"
CREDENTIAL_TYPE_SSO_SUPER = "ssoSuper"
CREDENTIAL_TYPE_KEYS = "keys"
CREDENTIAL_TYPE_OAUTH = "oauth"
CREDENTIAL_TYPE_OAUTH_CLI = "oauth-cli"  # Gemini CLI OAuth
CREDENTIAL_TYPE_OAUTH_WEB = "oauth-web"  # 旧版 Gemini Web OAuth（向后兼容）
CREDENTIAL_TYPE_OAUTH_WEB_B = "oauth-web-b"  # Gemini Web OAuth 商业版 (business.gemini.google)
CREDENTIAL_TYPE_OAUTH_WEB_C = "oauth-web-c"  # Gemini Web OAuth 消费者版 (gemini.google.com)
CREDENTIAL_TYPE_KIRO = "kiro"  # Kiro (AWS CodeWhisperer)
CREDENTIAL_TYPE_CLAUDE_WEB = "claude-web"  # Claude Web (Session Key)

# 有效的凭证类型列表
VALID_CREDENTIAL_TYPES = [
    CREDENTIAL_TYPE_SSO,
    CREDENTIAL_TYPE_SSO_SUPER,
    CREDENTIAL_TYPE_KEYS,
    CREDENTIAL_TYPE_OAUTH,
    CREDENTIAL_TYPE_OAUTH_CLI,
    CREDENTIAL_TYPE_OAUTH_WEB,
    CREDENTIAL_TYPE_OAUTH_WEB_B,
    CREDENTIAL_TYPE_OAUTH_WEB_C,
    CREDENTIAL_TYPE_KIRO,
    CREDENTIAL_TYPE_CLAUDE_WEB,
]

# Provider 常量
PROVIDER_GROK = "grok"
PROVIDER_OPENAI = "openai"
PROVIDER_CLAUDE = "claude"
PROVIDER_GEMINI = "gemini"
PROVIDER_KIRO = "kiro"

# 凭证状态常量
CREDENTIAL_STATUS_ACTIVE = "active"
CREDENTIAL_STATUS_LIMITED = "限流中"
CREDENTIAL_STATUS_INVALID = "失效"
CREDENTIAL_STATUS_DISABLED = "disabled"


class CredentialRecord:
    """凭证记录数据类"""
    
    def __init__(
        self,
        id: Optional[int] = None,
        provider: str = "",
        credential_type: str = "",
        credential_key: str = "",
        account: str = "",
        status: str = "active",
        failed_count: int = 0,
        last_failure_time: Optional[int] = None,
        last_failure_reason: Optional[str] = None,
        remaining_queries: int = -1,
        heavy_remaining_queries: int = -1,
        tags: Optional[List[str]] = None,
        note: str = "",
        cache_enabled: bool = False,
        cache_ttl_seconds: Optional[int] = None,
        created_at: Optional[int] = None,
        updated_at: Optional[int] = None,
    ):
        self.id = id
        self.provider = provider
        self.credential_type = credential_type
        self.credential_key = credential_key
        self.account = account
        self.status = status
        self.failed_count = failed_count
        self.last_failure_time = last_failure_time
        self.last_failure_reason = last_failure_reason
        self.remaining_queries = remaining_queries
        self.heavy_remaining_queries = heavy_remaining_queries
        self.tags = tags or []
        self.note = note
        self.cache_enabled = cache_enabled
        self.cache_ttl_seconds = cache_ttl_seconds
        now = int(time.time() * 1000)
        self.created_at = created_at or now
        self.updated_at = updated_at or now

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典（兼容旧格式）"""
        return {
            "id": self.id,
            "provider": self.provider,
            "credential_type": self.credential_type,
            "credential_key": self.credential_key,
            "account": self.account,
            "status": self.status,
            "failedCount": self.failed_count,
            "lastFailureTime": self.last_failure_time,
            "lastFailureReason": self.last_failure_reason,
            "remainingQueries": self.remaining_queries,
            "heavyremainingQueries": self.heavy_remaining_queries,
            "tags": self.tags,
            "note": self.note,
            "cache_enabled": self.cache_enabled,
            "cache_ttl_seconds": self.cache_ttl_seconds,
            "createdTime": self.created_at,
            "updatedTime": self.updated_at,
        }

    def to_legacy_dict(self) -> Dict[str, Any]:
        """转换为旧格式字典（用于兼容现有代码）"""
        return {
            "createdTime": self.created_at,
            "status": self.status,
            "failedCount": self.failed_count,
            "lastFailureTime": self.last_failure_time,
            "lastFailureReason": self.last_failure_reason,
            "remainingQueries": self.remaining_queries,
            "heavyremainingQueries": self.heavy_remaining_queries,
            "tags": self.tags,
            "note": self.note,
            "cache_enabled": self.cache_enabled,
            "cache_ttl_seconds": self.cache_ttl_seconds,
            "provider": self.provider,
            "account": self.account,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'CredentialRecord':
        """从字典创建"""
        return cls(
            id=data.get("id"),
            provider=data.get("provider", ""),
            credential_type=data.get("credential_type", data.get("credentialType", "")),
            credential_key=data.get("credential_key", data.get("credentialKey", "")),
            account=data.get("account", ""),
            status=data.get("status", "active"),
            failed_count=data.get("failed_count", data.get("failedCount", 0)),
            last_failure_time=data.get("last_failure_time", data.get("lastFailureTime")),
            last_failure_reason=data.get("last_failure_reason", data.get("lastFailureReason")),
            remaining_queries=data.get("remaining_queries", data.get("remainingQueries", -1)),
            heavy_remaining_queries=data.get("heavy_remaining_queries", data.get("heavyremainingQueries", -1)),
            tags=data.get("tags", []),
            note=data.get("note", ""),
            cache_enabled=data.get("cache_enabled", False),
            cache_ttl_seconds=data.get("cache_ttl_seconds"),
            created_at=data.get("created_at", data.get("createdTime")),
            updated_at=data.get("updated_at", data.get("updatedTime")),
        )

    @classmethod
    def create_oauth_credential(
        cls,
        provider: str,
        refresh_token: str,
        email: Optional[str] = None,
        note: str = "",
        tags: Optional[List[str]] = None,
    ) -> 'CredentialRecord':
        """
        创建 OAuth 凭证记录
        
        Args:
            provider: Provider 名称
            refresh_token: OAuth refresh_token，作为 credential_key 存储
            email: 邮箱，作为 account 存储
            note: 备注
            tags: 标签列表
            
        Returns:
            CredentialRecord 实例
        """
        return cls(
            provider=provider,
            credential_type=CREDENTIAL_TYPE_OAUTH,
            credential_key=refresh_token,
            account=email or "",
            status=CREDENTIAL_STATUS_ACTIVE,
            note=note,
            tags=tags or [],
        )

    @classmethod
    def create_oauth_cli_credential(
        cls,
        provider: str,
        refresh_token: str,
        email: Optional[str] = None,
        note: str = "",
        tags: Optional[List[str]] = None,
    ) -> 'CredentialRecord':
        """
        创建 OAuth CLI 凭证记录（Gemini CLI 专用）
        
        Requirements: 1.4, 1.6, 3.1
        
        Args:
            provider: Provider 名称 (如 "gemini")
            refresh_token: OAuth refresh_token，作为 credential_key 存储
            email: Google 邮箱，作为 account 存储
            note: 备注
            tags: 标签列表
            
        Returns:
            CredentialRecord 实例
        """
        return cls(
            provider=provider,
            credential_type=CREDENTIAL_TYPE_OAUTH_CLI,
            credential_key=refresh_token,
            account=email or "",
            status=CREDENTIAL_STATUS_ACTIVE,
            note=note,
            tags=tags or [],
        )

    @classmethod
    def create_oauth_web_credential(
        cls,
        provider: str,
        refresh_token: str,
        email: Optional[str] = None,
        note: str = "",
        tags: Optional[List[str]] = None,
    ) -> 'CredentialRecord':
        """
        创建 OAuth Web 凭证记录（Claude Web OAuth 专用）
        
        Args:
            provider: Provider 名称 (如 "claude")
            refresh_token: OAuth refresh_token，作为 credential_key 存储
            email: 用户邮箱，作为 account 存储
            note: 备注
            tags: 标签列表
            
        Returns:
            CredentialRecord 实例
        """
        return cls(
            provider=provider,
            credential_type=CREDENTIAL_TYPE_OAUTH_WEB,
            credential_key=refresh_token,
            account=email or "",
            status=CREDENTIAL_STATUS_ACTIVE,
            note=note,
            tags=tags or [],
        )

    @classmethod
    def create_kiro_credential(
        cls,
        credential_json: str,
        account: Optional[str] = None,
        note: str = "",
        tags: Optional[List[str]] = None,
    ) -> 'CredentialRecord':
        """
        创建 Kiro 凭证记录
        
        Args:
            credential_json: JSON 格式的凭证数据，作为 credential_key 存储
            account: 用户邮箱或 profile_arn，作为 account 存储
            note: 备注
            tags: 标签列表
            
        Returns:
            CredentialRecord 实例
        """
        return cls(
            provider=PROVIDER_KIRO,
            credential_type=CREDENTIAL_TYPE_KIRO,
            credential_key=credential_json,
            account=account or "",
            status=CREDENTIAL_STATUS_ACTIVE,
            note=note,
            tags=tags or [],
        )

    @classmethod
    def create_claude_web_credential(
        cls,
        session_key: str,
        account: Optional[str] = None,
        note: str = "",
        tags: Optional[List[str]] = None,
    ) -> 'CredentialRecord':
        """
        Create Claude Web credential record (Session Key)
        
        Args:
            session_key: Although named 'credential_key', it stores the sessionKey cookie.
            account: Optional email/account identifier.
            
        Returns:
            CredentialRecord instance
        """
        return cls(
            provider=PROVIDER_CLAUDE,
            credential_type=CREDENTIAL_TYPE_CLAUDE_WEB,
            credential_key=session_key,
            account=account or "",
            status=CREDENTIAL_STATUS_ACTIVE,
            note=note,
            tags=tags or [],
        )

    def is_oauth(self) -> bool:
        """
        检查是否为 OAuth 凭证
        
        Returns:
            True 如果是 OAuth 凭证
        """
        return self.credential_type == CREDENTIAL_TYPE_OAUTH

    def is_oauth_cli(self) -> bool:
        """
        检查是否为 OAuth CLI 凭证
        
        Requirements: 3.1
        
        Returns:
            True 如果是 OAuth CLI 凭证
        """
        return self.credential_type == CREDENTIAL_TYPE_OAUTH_CLI

    def is_oauth_web(self) -> bool:
        """
        检查是否为 OAuth Web 凭证
        
        Returns:
            True 如果是 OAuth Web 凭证
        """
        return self.credential_type == CREDENTIAL_TYPE_OAUTH_WEB

    def is_kiro(self) -> bool:
        """
        检查是否为 Kiro 凭证
        
        Returns:
            True 如果是 Kiro 凭证
        """
        return self.credential_type == CREDENTIAL_TYPE_KIRO

    def is_claude_web(self) -> bool:
        """Check if it is a Claude Web credential."""
        return self.credential_type == CREDENTIAL_TYPE_CLAUDE_WEB

    def get_refresh_token(self) -> Optional[str]:
        """
        获取 OAuth refresh_token
        
        对于 OAuth 凭证，credential_key 存储的是 refresh_token
        
        Returns:
            refresh_token 或 None（如果不是 OAuth 凭证）
        """
        if self.is_oauth():
            return self.credential_key
        return None

    def get_email(self) -> Optional[str]:
        """
        获取 OAuth 关联的邮箱
        
        对于 OAuth 凭证，account 存储的是 Google 邮箱
        
        Returns:
            邮箱地址或 None
        """
        if self.is_oauth() and self.account:
            return self.account
        return None


class BaseCredentialStorage(ABC):
    """凭证存储基类"""

    @abstractmethod
    async def init_db(self) -> None:
        """初始化数据库"""
        pass

    @abstractmethod
    async def get_all(
        self, 
        provider: Optional[str] = None,
        credential_type: Optional[str] = None,
        status: Optional[str] = None
    ) -> List[CredentialRecord]:
        """获取凭证列表"""
        pass

    @abstractmethod
    async def get_by_key(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str
    ) -> Optional[CredentialRecord]:
        """根据 key 获取单个凭证"""
        pass

    @abstractmethod
    async def add(self, record: CredentialRecord) -> int:
        """添加凭证，返回 ID"""
        pass

    @abstractmethod
    async def add_batch(self, records: List[CredentialRecord]) -> int:
        """批量添加凭证，返回成功数量"""
        pass

    @abstractmethod
    async def update(self, record: CredentialRecord) -> bool:
        """更新凭证"""
        pass

    @abstractmethod
    async def delete(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str
    ) -> bool:
        """删除凭证"""
        pass

    @abstractmethod
    async def delete_batch(
        self, 
        provider: str, 
        credential_type: str, 
        credential_keys: List[str]
    ) -> int:
        """批量删除凭证，返回删除数量"""
        pass

    @abstractmethod
    async def update_status(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str,
        status: str
    ) -> bool:
        """更新凭证状态"""
        pass

    @abstractmethod
    async def update_tags(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str,
        tags: List[str]
    ) -> bool:
        """更新凭证标签"""
        pass

    @abstractmethod
    async def update_note(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str,
        note: str
    ) -> bool:
        """更新凭证备注"""
        pass

    @abstractmethod
    async def update_account(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str,
        account: str
    ) -> bool:
        """更新凭证账号"""
        pass

    @abstractmethod
    async def update_cache_enabled(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str,
        cache_enabled: bool,
        cache_ttl_seconds: Optional[int] = None
    ) -> bool:
        """更新凭证缓存启用状态（仅对 Vertex AI 凭证有效）"""
        pass

    @abstractmethod
    async def update_key(
        self, 
        provider: str, 
        credential_type: str, 
        old_key: str,
        new_key: str
    ) -> bool:
        """更新凭证 key"""
        pass

    @abstractmethod
    async def record_failure(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str,
        reason: str
    ) -> bool:
        """记录失败"""
        pass

    @abstractmethod
    async def reset_failure(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str
    ) -> bool:
        """重置失败计数"""
        pass

    @abstractmethod
    async def update_queries(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str,
        remaining: int,
        heavy_remaining: int
    ) -> bool:
        """更新查询次数"""
        pass

    async def update_remaining_queries(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str,
        remaining_queries: int
    ) -> bool:
        """
        更新剩余查询次数（简化版）
        
        只更新 remaining_queries，不更新 heavy_remaining_queries
        
        Args:
            provider: Provider 名称
            credential_type: 凭证类型
            credential_key: 凭证 key
            remaining_queries: 剩余查询次数
            
        Returns:
            是否更新成功
        """
        # 默认实现：调用 update_queries，heavy_remaining 保持不变
        record = await self.get_by_key(provider, credential_type, credential_key)
        if record:
            heavy_remaining = record.heavy_remaining_queries
            return await self.update_queries(
                provider, credential_type, credential_key, 
                remaining_queries, heavy_remaining
            )
        return False

    @abstractmethod
    async def get_stats(
        self, 
        provider: Optional[str] = None
    ) -> Dict[str, Any]:
        """获取统计信息"""
        pass

    # ==================== 兼容旧格式的方法 ====================

    async def to_legacy_format(self) -> Dict[str, Any]:
        """
        转换为旧格式（兼容现有代码）
        
        旧格式: {
            "grok": {"ssoNormal": {token: data}, "ssoSuper": {token: data}},
            "openai": {"keys": {token: data}},
            ...
        }
        """
        records = await self.get_all()
        result: Dict[str, Dict[str, Dict[str, Any]]] = {}
        
        for record in records:
            if record.provider not in result:
                result[record.provider] = {}
            if record.credential_type not in result[record.provider]:
                result[record.provider][record.credential_type] = {}
            
            result[record.provider][record.credential_type][record.credential_key] = record.to_legacy_dict()
        
        return result

    async def from_legacy_format(self, data: Dict[str, Any]) -> int:
        """
        从旧格式导入数据
        
        Args:
            data: 旧格式数据
            
        Returns:
            导入的凭证数量
        """
        records = []
        
        for provider, types in data.items():
            if not isinstance(types, dict):
                continue
            
            for credential_type, tokens in types.items():
                if not isinstance(tokens, dict):
                    continue
                
                for credential_key, token_data in tokens.items():
                    if not isinstance(token_data, dict):
                        continue
                    
                    record = CredentialRecord(
                        provider=provider,
                        credential_type=credential_type,
                        credential_key=credential_key,
                        status=token_data.get("status", "active"),
                        failed_count=token_data.get("failedCount", 0),
                        last_failure_time=token_data.get("lastFailureTime"),
                        last_failure_reason=token_data.get("lastFailureReason"),
                        remaining_queries=token_data.get("remainingQueries", -1),
                        heavy_remaining_queries=token_data.get("heavyremainingQueries", -1),
                        tags=token_data.get("tags", []),
                        note=token_data.get("note", ""),
                        created_at=token_data.get("createdTime"),
                    )
                    records.append(record)
        
        if records:
            return await self.add_batch(records)
        return 0
