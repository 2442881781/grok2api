"""
模型存储服务 - 从 MySQL 或文件读取模型配置
"""

import json
import time
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field
from abc import ABC, abstractmethod

from app.core.logger import logger


@dataclass
class ModelRecord:
    """模型记录"""
    id: str                          # provider/model-name
    provider: str
    name: str
    display_name: str
    capabilities: List[str]
    max_tokens: int = 8192
    context_window: int = 131072
    is_default: bool = False
    is_enabled: bool = True
    config: Dict[str, Any] = field(default_factory=dict)
    created_at: Optional[int] = None
    updated_at: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "provider": self.provider,
            "name": self.name,
            "display_name": self.display_name,
            "capabilities": self.capabilities,
            "max_tokens": self.max_tokens,
            "context_window": self.context_window,
            "is_default": self.is_default,
            "is_enabled": self.is_enabled,
            "config": self.config,
            "created_at": self.created_at,
            "updated_at": self.updated_at
        }


class BaseModelStorage(ABC):
    """模型存储抽象基类"""

    @abstractmethod
    async def get_all(self, provider: Optional[str] = None, enabled_only: bool = True) -> List[ModelRecord]:
        """获取所有模型"""
        pass

    @abstractmethod
    async def get_by_id(self, model_id: str) -> Optional[ModelRecord]:
        """根据ID获取模型"""
        pass

    @abstractmethod
    async def add(self, record: ModelRecord) -> bool:
        """添加模型"""
        pass

    @abstractmethod
    async def update(self, model_id: str, updates: Dict[str, Any]) -> bool:
        """更新模型"""
        pass

    @abstractmethod
    async def delete(self, model_id: str) -> bool:
        """删除模型"""
        pass

    @abstractmethod
    async def set_enabled(self, model_id: str, enabled: bool) -> bool:
        """设置模型启用状态"""
        pass


class MySQLModelStorage(BaseModelStorage):
    """MySQL 模型存储实现"""

    def __init__(self, pool):
        self._pool = pool

    async def get_all(self, provider: Optional[str] = None, enabled_only: bool = True) -> List[ModelRecord]:
        """获取所有模型"""
        try:
            sql = "SELECT * FROM models WHERE 1=1"
            params = []
            
            if provider:
                sql += " AND provider = %s"
                params.append(provider)
            
            if enabled_only:
                sql += " AND is_enabled = TRUE"
            
            sql += " ORDER BY provider, id"
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, params)
                    rows = await cursor.fetchall()
                    
                    records = []
                    for row in rows:
                        records.append(self._row_to_record(row))
                    return records
        except Exception as e:
            logger.error(f"[ModelStorage] 获取模型列表失败: {e}")
            return []

    async def get_by_id(self, model_id: str) -> Optional[ModelRecord]:
        """根据ID获取模型"""
        try:
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute("SELECT * FROM models WHERE id = %s", (model_id,))
                    row = await cursor.fetchone()
                    return self._row_to_record(row) if row else None
        except Exception as e:
            logger.error(f"[ModelStorage] 获取模型失败: {e}")
            return None

    async def add(self, record: ModelRecord) -> bool:
        """添加模型"""
        try:
            now = int(time.time() * 1000)
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute("""
                        INSERT INTO models (id, provider, name, display_name, capabilities, 
                            max_tokens, context_window, is_default, is_enabled, config, created_at, updated_at)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON DUPLICATE KEY UPDATE
                            display_name = VALUES(display_name),
                            capabilities = VALUES(capabilities),
                            max_tokens = VALUES(max_tokens),
                            context_window = VALUES(context_window),
                            is_default = VALUES(is_default),
                            config = VALUES(config),
                            updated_at = VALUES(updated_at)
                    """, (
                        record.id, record.provider, record.name, record.display_name,
                        json.dumps(record.capabilities), record.max_tokens, record.context_window,
                        record.is_default, record.is_enabled, json.dumps(record.config),
                        record.created_at or now, now
                    ))
                    await conn.commit()
                    return True
        except Exception as e:
            logger.error(f"[ModelStorage] 添加模型失败: {e}")
            return False

    async def update(self, model_id: str, updates: Dict[str, Any]) -> bool:
        """更新模型"""
        try:
            if not updates:
                return True
            
            # 构建更新语句
            set_parts = []
            params = []
            
            for key, value in updates.items():
                if key in ('capabilities', 'config'):
                    value = json.dumps(value)
                set_parts.append(f"{key} = %s")
                params.append(value)
            
            set_parts.append("updated_at = %s")
            params.append(int(time.time() * 1000))
            params.append(model_id)
            
            sql = f"UPDATE models SET {', '.join(set_parts)} WHERE id = %s"
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, params)
                    await conn.commit()
                    return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"[ModelStorage] 更新模型失败: {e}")
            return False

    async def delete(self, model_id: str) -> bool:
        """删除模型"""
        try:
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute("DELETE FROM models WHERE id = %s", (model_id,))
                    await conn.commit()
                    return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"[ModelStorage] 删除模型失败: {e}")
            return False

    async def set_enabled(self, model_id: str, enabled: bool) -> bool:
        """设置模型启用状态"""
        return await self.update(model_id, {"is_enabled": enabled})

    def _row_to_record(self, row: tuple) -> ModelRecord:
        """将数据库行转换为 ModelRecord"""
        # 假设列顺序: id, provider, name, display_name, capabilities, max_tokens, 
        #            context_window, is_default, is_enabled, config, created_at, updated_at
        capabilities = row[4]
        if isinstance(capabilities, str):
            capabilities = json.loads(capabilities)
        
        config = row[9]
        if isinstance(config, str):
            config = json.loads(config) if config else {}
        
        return ModelRecord(
            id=row[0],
            provider=row[1],
            name=row[2],
            display_name=row[3],
            capabilities=capabilities or [],
            max_tokens=row[5] or 8192,
            context_window=row[6] or 131072,
            is_default=bool(row[7]),
            is_enabled=bool(row[8]),
            config=config or {},
            created_at=row[10],
            updated_at=row[11]
        )


class ModelStorageManager:
    """模型存储管理器（单例）"""
    
    _instance: Optional['ModelStorageManager'] = None
    
    def __new__(cls) -> 'ModelStorageManager':
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._storage = None
            cls._instance._cache = {}
            cls._instance._cache_time = 0
            cls._instance._cache_ttl = 60  # 缓存60秒
        return cls._instance
    
    def set_storage(self, storage: BaseModelStorage) -> None:
        """设置存储实例"""
        self._storage = storage
        self._cache = {}
        self._cache_time = 0
        logger.info("[ModelStorageManager] 存储已设置")
    
    def _ensure_storage(self) -> BaseModelStorage:
        if not self._storage:
            raise RuntimeError("ModelStorageManager 存储未初始化")
        return self._storage
    
    async def get_all_models(self, provider: Optional[str] = None, enabled_only: bool = True) -> List[ModelRecord]:
        """获取所有模型（带缓存）"""
        cache_key = f"{provider}:{enabled_only}"
        now = time.time()
        
        if cache_key in self._cache and (now - self._cache_time) < self._cache_ttl:
            return self._cache[cache_key]
        
        storage = self._ensure_storage()
        records = await storage.get_all(provider, enabled_only)
        
        self._cache[cache_key] = records
        self._cache_time = now
        
        return records
    
    async def get_model(self, model_id: str) -> Optional[ModelRecord]:
        """获取单个模型"""
        storage = self._ensure_storage()
        return await storage.get_by_id(model_id)
    
    async def add_model(self, record: ModelRecord) -> bool:
        """添加模型"""
        storage = self._ensure_storage()
        result = await storage.add(record)
        if result:
            self._cache = {}  # 清除缓存
        return result
    
    async def update_model(self, model_id: str, updates: Dict[str, Any]) -> bool:
        """更新模型"""
        storage = self._ensure_storage()
        result = await storage.update(model_id, updates)
        if result:
            self._cache = {}
        return result
    
    async def delete_model(self, model_id: str) -> bool:
        """删除模型"""
        storage = self._ensure_storage()
        result = await storage.delete(model_id)
        if result:
            self._cache = {}
        return result
    
    async def set_model_enabled(self, model_id: str, enabled: bool) -> bool:
        """设置模型启用状态"""
        storage = self._ensure_storage()
        result = await storage.set_enabled(model_id, enabled)
        if result:
            self._cache = {}
        return result
    
    def clear_cache(self) -> None:
        """清除缓存"""
        self._cache = {}
        self._cache_time = 0


# 全局实例
model_storage_manager = ModelStorageManager()
