"""
凭证存储管理器 - 统一管理不同存储后端

支持:
- file: 文件存储（兼容旧格式）
- mysql: MySQL 结构化存储
"""

import os
import asyncio
import toml
from pathlib import Path
from typing import Optional, Literal

from app.core.logger import logger
from app.core.credential_storage import BaseCredentialStorage


StorageMode = Literal["file", "mysql"]


class CredentialStorageManager:
    """凭证存储管理器（单例）"""

    _instance: Optional['CredentialStorageManager'] = None
    _storage: Optional[BaseCredentialStorage] = None
    _initialized: bool = False
    _save_task: Optional[asyncio.Task] = None
    _shutdown: bool = False

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def _load_storage_config(self) -> tuple[str, str]:
        """从配置文件加载存储配置，环境变量优先"""
        mode = os.getenv("STORAGE_MODE", "").lower()
        url = os.getenv("DATABASE_URL", "")
        
        if not mode:
            config_file = Path(__file__).parents[2] / "config.toml"
            if config_file.exists():
                try:
                    config = toml.load(config_file)
                    storage_config = config.get("storage", {})
                    mode = storage_config.get("mode", "file").lower()
                    if not url:
                        url = storage_config.get("database_url", "")
                except Exception as e:
                    logger.warning(f"[CredentialManager] 读取配置文件失败: {e}")
                    mode = "file"
        
        return mode or "file", url

    async def init(self) -> None:
        """初始化存储"""
        if self._initialized:
            return

        data_dir = Path(__file__).parents[2] / "data"
        mode, url = self._load_storage_config()

        if mode == "mysql":
            if not url:
                raise ValueError("MySQL 模式需要配置 database_url")
            
            from app.core.credential_mysql import MysqlCredentialStorage
            self._storage = MysqlCredentialStorage(url)
            logger.info("[CredentialManager] 使用 MySQL 结构化存储")
        else:
            from app.core.credential_file import FileCredentialStorage
            self._storage = FileCredentialStorage(data_dir)
            logger.info("[CredentialManager] 使用文件存储")

        await self._storage.init_db()
        self._initialized = True

        # 启动批量保存任务（仅文件存储需要）
        if mode == "file":
            await self._start_batch_save()

    async def _start_batch_save(self) -> None:
        """启动批量保存任务"""
        if self._save_task is None:
            self._save_task = asyncio.create_task(self._batch_save_worker())
            logger.info("[CredentialManager] 批量保存任务已启动")

    async def _batch_save_worker(self) -> None:
        """批量保存后台任务"""
        from app.core.credential_file import FileCredentialStorage
        
        interval = 1.0  # 默认 1 秒
        
        while not self._shutdown:
            await asyncio.sleep(interval)
            
            if self._storage and isinstance(self._storage, FileCredentialStorage):
                try:
                    await self._storage.save_if_dirty()
                except Exception as e:
                    logger.error(f"[CredentialManager] 批量保存失败: {e}")

    def get_storage(self) -> BaseCredentialStorage:
        """获取存储实例"""
        if not self._initialized or not self._storage:
            raise RuntimeError("CredentialStorageManager 未初始化")
        return self._storage

    async def close(self) -> None:
        """关闭存储"""
        self._shutdown = True
        
        if self._save_task:
            self._save_task.cancel()
            try:
                await self._save_task
            except asyncio.CancelledError:
                pass
        
        # 最后保存一次
        if self._storage:
            from app.core.credential_file import FileCredentialStorage
            if isinstance(self._storage, FileCredentialStorage):
                await self._storage.save_if_dirty()
            
            if hasattr(self._storage, 'close'):
                await self._storage.close()
        
        logger.info("[CredentialManager] 已关闭")


# 全局实例
credential_manager = CredentialStorageManager()
