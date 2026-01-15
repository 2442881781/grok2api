"""API Key 存储层"""

import asyncio
import orjson
from typing import Dict, List, Optional
from pathlib import Path
from datetime import datetime

import aiofiles

from app.core.logger import logger
from app.models.apikey_models import ApiKey

class ApiKeyStorage:
    """API Key 文件存储"""
    
    def __init__(self, data_dir: Optional[Path] = None):
        if data_dir is None:
            data_dir = Path(__file__).parents[3] / "data"
        self.data_dir = data_dir
        self.file_path = data_dir / "apikeys.json"
        self._lock = asyncio.Lock()
        self._cache: Optional[Dict[str, ApiKey]] = None

    async def init(self):
        """初始化"""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        if not self.file_path.exists():
            await self._save_to_file({})
        await self._load_cache()

    async def _save_to_file(self, data: Dict[str, dict]):
        async with aiofiles.open(self.file_path, "wb") as f:
            await f.write(orjson.dumps(data, option=orjson.OPT_INDENT_2))

    async def _load_cache(self):
        """加载数据到内存"""
        if not self.file_path.exists():
            self._cache = {}
            return

        try:
            async with aiofiles.open(self.file_path, "rb") as f:
                content = await f.read()
                data = orjson.loads(content)
                self._cache = {
                    k: ApiKey(**v) for k, v in data.items()
                }
        except Exception as e:
            logger.error(f"[ApiKeyStorage] Failed to load keys: {e}")
            self._cache = {}

    async def get_all(self) -> List[ApiKey]:
        """获取所有 Key"""
        if self._cache is None:
            await self._load_cache()
        return list(self._cache.values())

    async def get(self, key: str) -> Optional[ApiKey]:
        """获取单个 Key"""
        if self._cache is None:
            await self._load_cache()
        return self._cache.get(key)

    async def save(self, api_key: ApiKey):
        """保存或更新 Key"""
        async with self._lock:
            if self._cache is None:
                await self._load_cache()
            
            self._cache[api_key.key] = api_key
            
            # Serialize for file
            data_to_save = {
                k: v.dict() for k, v in self._cache.items()
            }
            await self._save_to_file(data_to_save)

    async def delete(self, key: str) -> bool:
        """删除 Key"""
        async with self._lock:
            if self._cache is None:
                await self._load_cache()
            
            if key in self._cache:
                del self._cache[key]
                data_to_save = {
                    k: v.dict() for k, v in self._cache.items()
                }
                await self._save_to_file(data_to_save)
                return True
            return False
