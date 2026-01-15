"""API Key 服务层"""

import os
import secrets
import toml
from pathlib import Path
from typing import List, Optional

from app.core.logger import logger
from app.models.apikey_models import ApiKey
from app.services.apikey.storage import ApiKeyStorage
from app.services.apikey.storage_mysql import MysqlApiKeyStorage

class ApiKeyService:
    def __init__(self):
        self.storage = None

    def _load_storage_config(self) -> tuple[str, str]:
        """从配置文件加载存储配置"""
        mode = os.getenv("STORAGE_MODE", "").lower()
        url = os.getenv("DATABASE_URL", "")
        
        if not mode:
            # Try to load from config.toml
            try:
                config_file = Path(__file__).parents[3] / "config.toml"
                if config_file.exists():
                    config = toml.load(config_file)
                    storage_config = config.get("storage", {})
                    mode = storage_config.get("mode", "file").lower()
                    if not url:
                        url = storage_config.get("database_url", "")
            except Exception as e:
                logger.warning(f"[ApiKeyService] Failed to load config: {e}")
                mode = "file"
        
        return mode or "file", url

    async def init(self):
        mode, url = self._load_storage_config()
        
        if mode == "mysql":
            if not url:
                logger.warning("[ApiKeyService] MySQL mode requires DATABASE_URL, falling back to file")
                self.storage = ApiKeyStorage()
            else:
                self.storage = MysqlApiKeyStorage(url)
                logger.info("[ApiKeyService] Using MySQL storage")
        else:
            self.storage = ApiKeyStorage()
            logger.info("[ApiKeyService] Using File storage")

        if hasattr(self.storage, 'init'):
            await self.storage.init()

    async def close(self):
        """Close storage connection"""
        if self.storage and hasattr(self.storage, 'close'):
            await self.storage.close()

    async def create_key(
        self,
        name: str,
        allowed_providers: List[str] = [],
        allowed_credentials: List[str] = [],
        cache_enabled: bool = False,
        cache_ttl_seconds: Optional[int] = None
    ) -> ApiKey:
        """创建新的 API Key

        Args:
            name: 备注名称
            allowed_providers: 允许的供应商列表（供应商级别绑定）
            allowed_credentials: 允许的凭证列表（凭证级别绑定）
        """
        # 生成 sk- 开头的随机 Key
        key_value = f"sk-{secrets.token_urlsafe(24)}"

        api_key = ApiKey(
            key=key_value,
            name=name,
            allowed_providers=allowed_providers,
            allowed_credentials=allowed_credentials,
            cache_enabled=cache_enabled,
            cache_ttl_seconds=cache_ttl_seconds
        )

        await self.storage.save(api_key)
        logger.info(f"[ApiKeyService] Created new key: {name} ({key_value[:6]}...)")
        return api_key

    async def validate_key(self, key: str) -> Optional[ApiKey]:
        """验证 Key 是否有效且启用"""
        api_key = await self.storage.get(key)
        if api_key and api_key.status == "active":
            return api_key
        return None

    async def get_all_keys(self) -> List[ApiKey]:
        """获取所有 Key"""
        keys = await self.storage.get_all()
        # 按创建时间倒序
        return sorted(keys, key=lambda k: k.created_at, reverse=True)

    async def update_key(self, key: str, updates: dict) -> Optional[ApiKey]:
        """更新 Key 配置"""
        api_key = await self.storage.get(key)
        if not api_key:
            return None

        # Apply updates
        if "name" in updates and updates["name"]:
            api_key.name = updates["name"]
        if "status" in updates and updates["status"]:
            api_key.status = updates["status"]
        if "allowed_providers" in updates:
            api_key.allowed_providers = updates["allowed_providers"] or []
        if "allowed_credentials" in updates:
            api_key.allowed_credentials = updates["allowed_credentials"] or []
        if "cache_enabled" in updates:
            api_key.cache_enabled = updates["cache_enabled"]
        if "cache_ttl_seconds" in updates:
            api_key.cache_ttl_seconds = updates["cache_ttl_seconds"]

        await self.storage.save(api_key)
        return api_key

    async def delete_key(self, key: str) -> bool:
        """删除 Key"""
        return await self.storage.delete(key)

# Global Instance
api_key_service = ApiKeyService()
