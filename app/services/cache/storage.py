"""Gemini Context Cache 存储层

存储缓存元数据，用于管理和使用缓存。

表结构:
CREATE TABLE gemini_caches (
    id INT AUTO_INCREMENT PRIMARY KEY,
    cache_name VARCHAR(255) NOT NULL UNIQUE,  -- Gemini 返回的缓存名称
    display_name VARCHAR(255) NOT NULL,        -- 用户友好的显示名称
    model VARCHAR(100) NOT NULL,               -- 关联的模型
    provider VARCHAR(50) NOT NULL DEFAULT 'vertex-gemini',
    credential_key VARCHAR(500) NOT NULL,      -- 关联的凭证
    content_summary TEXT,                      -- 缓存内容摘要
    token_count INT DEFAULT 0,                 -- 缓存的 token 数量
    ttl_seconds INT DEFAULT 3600,              -- TTL（秒）
    expires_at BIGINT NOT NULL,                -- 过期时间戳（毫秒）
    enabled BOOLEAN DEFAULT TRUE,              -- 是否启用
    usage_count INT DEFAULT 0,                 -- 使用次数
    last_used_at BIGINT NULL,                  -- 最后使用时间
    created_at BIGINT NOT NULL,
    updated_at BIGINT NOT NULL,
    INDEX idx_provider_credential (provider, credential_key(255)),
    INDEX idx_model (model),
    INDEX idx_enabled (enabled),
    INDEX idx_expires (expires_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
"""

import time
import orjson
from pathlib import Path
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field, asdict

from app.core.logger import logger


@dataclass
class CacheRecord:
    """缓存记录数据类"""

    id: Optional[int] = None
    cache_name: str = ""                    # Gemini 返回的缓存名称 (cachedContents/xxx)
    display_name: str = ""                  # 用户友好的显示名称
    model: str = ""                         # 关联的模型
    provider: str = "vertex-gemini"         # Provider 名称
    credential_key: str = ""                # 关联的凭证 key
    content_summary: str = ""               # 缓存内容摘要
    token_count: int = 0                    # 缓存的 token 数量
    ttl_seconds: int = 3600                 # TTL（秒）
    expires_at: int = 0                     # 过期时间戳（毫秒）
    enabled: bool = True                    # 是否启用
    usage_count: int = 0                    # 使用次数
    last_used_at: Optional[int] = None      # 最后使用时间
    created_at: Optional[int] = None
    updated_at: Optional[int] = None

    def __post_init__(self):
        now = int(time.time() * 1000)
        if self.created_at is None:
            self.created_at = now
        if self.updated_at is None:
            self.updated_at = now
        if self.expires_at == 0:
            self.expires_at = now + (self.ttl_seconds * 1000)

    def is_expired(self) -> bool:
        """检查缓存是否已过期"""
        return int(time.time() * 1000) > self.expires_at

    def is_usable(self) -> bool:
        """检查缓存是否可用（启用且未过期）"""
        return self.enabled and not self.is_expired()

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "id": self.id,
            "cache_name": self.cache_name,
            "display_name": self.display_name,
            "model": self.model,
            "provider": self.provider,
            "credential_key": self.credential_key,
            "credential_key_masked": self._mask_credential(),
            "content_summary": self.content_summary,
            "token_count": self.token_count,
            "ttl_seconds": self.ttl_seconds,
            "expires_at": self.expires_at,
            "enabled": self.enabled,
            "usage_count": self.usage_count,
            "last_used_at": self.last_used_at,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "is_expired": self.is_expired(),
            "is_usable": self.is_usable(),
        }

    def _mask_credential(self) -> str:
        """脱敏凭证"""
        if len(self.credential_key) <= 20:
            return "*" * len(self.credential_key)
        return f"{self.credential_key[:10]}...{self.credential_key[-5:]}"

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'CacheRecord':
        """从字典创建"""
        return cls(
            id=data.get("id"),
            cache_name=data.get("cache_name", ""),
            display_name=data.get("display_name", ""),
            model=data.get("model", ""),
            provider=data.get("provider", "vertex-gemini"),
            credential_key=data.get("credential_key", ""),
            content_summary=data.get("content_summary", ""),
            token_count=data.get("token_count", 0),
            ttl_seconds=data.get("ttl_seconds", 3600),
            expires_at=data.get("expires_at", 0),
            enabled=data.get("enabled", True),
            usage_count=data.get("usage_count", 0),
            last_used_at=data.get("last_used_at"),
            created_at=data.get("created_at"),
            updated_at=data.get("updated_at"),
        )


class CacheStorage:
    """缓存存储类 - JSON 文件存储"""

    def __init__(self, file_path: str = "data/gemini_caches.json"):
        self.file_path = Path(file_path)
        self._caches: Dict[str, CacheRecord] = {}
        self._next_id = 1
        self._load()

    def _load(self):
        """加载缓存数据"""
        if self.file_path.exists():
            try:
                with open(self.file_path, "rb") as f:
                    data = orjson.loads(f.read())
                    self._next_id = data.get("next_id", 1)
                    for cache_data in data.get("caches", []):
                        record = CacheRecord.from_dict(cache_data)
                        self._caches[record.cache_name] = record
                logger.info(f"[CacheStorage] Loaded {len(self._caches)} caches")
            except Exception as e:
                logger.error(f"[CacheStorage] Load failed: {e}")
                self._caches = {}
                self._next_id = 1
        else:
            self.file_path.parent.mkdir(parents=True, exist_ok=True)

    def _save(self):
        """保存缓存数据"""
        try:
            data = {
                "next_id": self._next_id,
                "caches": [c.to_dict() for c in self._caches.values()]
            }
            with open(self.file_path, "wb") as f:
                f.write(orjson.dumps(data, option=orjson.OPT_INDENT_2))
        except Exception as e:
            logger.error(f"[CacheStorage] Save failed: {e}")

    async def add(self, record: CacheRecord) -> CacheRecord:
        """添加缓存记录"""
        record.id = self._next_id
        self._next_id += 1
        self._caches[record.cache_name] = record
        self._save()
        logger.info(f"[CacheStorage] Added cache: {record.cache_name}")
        return record

    async def get(self, cache_name: str) -> Optional[CacheRecord]:
        """获取缓存记录"""
        return self._caches.get(cache_name)

    async def get_by_id(self, cache_id: int) -> Optional[CacheRecord]:
        """按 ID 获取缓存记录"""
        for record in self._caches.values():
            if record.id == cache_id:
                return record
        return None

    async def list_all(self) -> List[CacheRecord]:
        """获取所有缓存"""
        return list(self._caches.values())

    async def list_by_credential(self, credential_key: str) -> List[CacheRecord]:
        """获取指定凭证的缓存列表"""
        return [c for c in self._caches.values() if c.credential_key == credential_key]

    async def list_by_model(self, model: str) -> List[CacheRecord]:
        """获取指定模型的缓存列表"""
        return [c for c in self._caches.values() if c.model == model]

    async def list_usable(self, model: str = None, credential_key: str = None) -> List[CacheRecord]:
        """获取可用的缓存列表（启用且未过期）"""
        result = []
        for c in self._caches.values():
            if not c.is_usable():
                continue
            if model and c.model != model:
                continue
            if credential_key and c.credential_key != credential_key:
                continue
            result.append(c)
        return result

    async def update(self, cache_name: str, **kwargs) -> Optional[CacheRecord]:
        """更新缓存记录"""
        record = self._caches.get(cache_name)
        if not record:
            return None

        for key, value in kwargs.items():
            if hasattr(record, key):
                setattr(record, key, value)

        record.updated_at = int(time.time() * 1000)
        self._save()
        logger.info(f"[CacheStorage] Updated cache: {cache_name}")
        return record

    async def set_enabled(self, cache_name: str, enabled: bool) -> Optional[CacheRecord]:
        """设置缓存启用状态"""
        return await self.update(cache_name, enabled=enabled)

    async def record_usage(self, cache_name: str) -> Optional[CacheRecord]:
        """记录缓存使用"""
        record = self._caches.get(cache_name)
        if record:
            record.usage_count += 1
            record.last_used_at = int(time.time() * 1000)
            record.updated_at = record.last_used_at
            self._save()
        return record

    async def delete(self, cache_name: str) -> bool:
        """删除缓存记录"""
        if cache_name in self._caches:
            del self._caches[cache_name]
            self._save()
            logger.info(f"[CacheStorage] Deleted cache: {cache_name}")
            return True
        return False

    async def delete_expired(self) -> int:
        """删除所有过期的缓存"""
        expired = [name for name, c in self._caches.items() if c.is_expired()]
        for name in expired:
            del self._caches[name]
        if expired:
            self._save()
            logger.info(f"[CacheStorage] Deleted {len(expired)} expired caches")
        return len(expired)

    async def get_stats(self) -> Dict[str, Any]:
        """获取缓存统计信息"""
        total = len(self._caches)
        enabled = sum(1 for c in self._caches.values() if c.enabled)
        expired = sum(1 for c in self._caches.values() if c.is_expired())
        usable = sum(1 for c in self._caches.values() if c.is_usable())
        total_tokens = sum(c.token_count for c in self._caches.values())
        total_usage = sum(c.usage_count for c in self._caches.values())

        return {
            "total": total,
            "enabled": enabled,
            "expired": expired,
            "usable": usable,
            "total_tokens": total_tokens,
            "total_usage": total_usage,
        }


# 全局存储实例
_cache_storage: Optional[CacheStorage] = None


def get_cache_storage() -> CacheStorage:
    """获取缓存存储实例"""
    global _cache_storage
    if _cache_storage is None:
        _cache_storage = CacheStorage()
    return _cache_storage
