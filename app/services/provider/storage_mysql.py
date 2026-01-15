"""供应商 MySQL 存储实现"""

import time
import warnings
import orjson
from typing import List, Optional, Dict, Any
from urllib.parse import urlparse, unquote
from dataclasses import dataclass

from app.core.logger import logger


@dataclass
class Provider:
    """供应商数据模型"""
    id: int = 0
    provider_key: str = ""
    display_name: str = ""
    description: str = ""
    icon: str = ""
    status: str = "active"
    sort_order: int = 0
    created_at: int = 0
    updated_at: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "provider_key": self.provider_key,
            "display_name": self.display_name,
            "description": self.description,
            "icon": self.icon,
            "status": self.status,
            "sort_order": self.sort_order,
            "created_at": self.created_at,
            "updated_at": self.updated_at
        }


class MysqlProviderStorage:
    """供应商 MySQL 存储"""

    CREATE_TABLE_SQL = """
        CREATE TABLE IF NOT EXISTS providers (
            id INT AUTO_INCREMENT PRIMARY KEY,
            provider_key VARCHAR(50) NOT NULL COMMENT '供应商标识',
            display_name VARCHAR(100) NOT NULL COMMENT '显示名称',
            description VARCHAR(500) COMMENT '描述',
            icon VARCHAR(200) COMMENT '图标',
            status VARCHAR(20) DEFAULT 'active' COMMENT '状态',
            sort_order INT DEFAULT 0 COMMENT '排序',
            created_at BIGINT NOT NULL,
            updated_at BIGINT NOT NULL,
            UNIQUE KEY uk_provider_key (provider_key),
            INDEX idx_status (status),
            INDEX idx_sort (sort_order)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """

    def __init__(self, pool=None):
        self._pool = pool

    async def init(self, pool=None) -> None:
        """初始化，可复用已有连接池"""
        if pool:
            self._pool = pool
        await self._create_table()

    async def _create_table(self) -> None:
        """创建表"""
        if not self._pool:
            return
        async with self._pool.acquire() as conn:
            async with conn.cursor() as cursor:
                with warnings.catch_warnings():
                    warnings.filterwarnings('ignore', message='.*already exists')
                    await cursor.execute(self.CREATE_TABLE_SQL)

    def _row_to_model(self, row: tuple) -> Provider:
        """转换行数据为模型"""
        return Provider(
            id=row[0],
            provider_key=row[1],
            display_name=row[2],
            description=row[3] or "",
            icon=row[4] or "",
            status=row[5] or "active",
            sort_order=row[6] or 0,
            created_at=row[7] or 0,
            updated_at=row[8] or 0
        )

    async def get_all(self, status: Optional[str] = None) -> List[Provider]:
        """获取所有供应商"""
        try:
            sql = """
                SELECT id, provider_key, display_name, description, icon, 
                       status, sort_order, created_at, updated_at
                FROM providers
            """
            params = []
            
            if status:
                sql += " WHERE status = %s"
                params.append(status)
            
            sql += " ORDER BY sort_order ASC, id ASC"
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, params)
                    rows = await cursor.fetchall()
                    return [self._row_to_model(row) for row in rows]
        except Exception as e:
            logger.error(f"[ProviderStorage] Failed to get providers: {e}")
            return []

    async def get_by_key(self, provider_key: str) -> Optional[Provider]:
        """根据 key 获取供应商"""
        try:
            sql = """
                SELECT id, provider_key, display_name, description, icon, 
                       status, sort_order, created_at, updated_at
                FROM providers WHERE provider_key = %s
            """
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, (provider_key,))
                    row = await cursor.fetchone()
                    return self._row_to_model(row) if row else None
        except Exception as e:
            logger.error(f"[ProviderStorage] Failed to get provider: {e}")
            return None

    async def add(self, provider: Provider) -> int:
        """添加供应商"""
        try:
            now = int(time.time() * 1000)
            sql = """
                INSERT INTO providers 
                (provider_key, display_name, description, icon, status, sort_order, created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE 
                    display_name = VALUES(display_name),
                    description = VALUES(description),
                    icon = VALUES(icon),
                    updated_at = VALUES(updated_at)
            """
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, (
                        provider.provider_key,
                        provider.display_name,
                        provider.description,
                        provider.icon,
                        provider.status,
                        provider.sort_order,
                        provider.created_at or now,
                        now
                    ))
                    return cursor.lastrowid
        except Exception as e:
            logger.error(f"[ProviderStorage] Failed to add provider: {e}")
            return 0

    async def update_status(self, provider_key: str, status: str) -> bool:
        """更新状态"""
        try:
            now = int(time.time() * 1000)
            sql = "UPDATE providers SET status = %s, updated_at = %s WHERE provider_key = %s"
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, (status, now, provider_key))
                    return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"[ProviderStorage] Failed to update status: {e}")
            return False

    async def delete(self, provider_key: str) -> bool:
        """删除供应商"""
        try:
            sql = "DELETE FROM providers WHERE provider_key = %s"
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, (provider_key,))
                    return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"[ProviderStorage] Failed to delete provider: {e}")
            return False


# 全局实例（需要在应用启动时初始化）
provider_storage: Optional[MysqlProviderStorage] = None


async def get_provider_storage() -> Optional[MysqlProviderStorage]:
    """获取供应商存储实例"""
    return provider_storage


async def init_provider_storage(pool) -> MysqlProviderStorage:
    """初始化供应商存储"""
    global provider_storage
    provider_storage = MysqlProviderStorage(pool)
    await provider_storage.init()
    logger.info("[ProviderStorage] Initialized")
    return provider_storage
