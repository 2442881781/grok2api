"""用量统计存储层 - 支持文件存储

提供用量记录的持久化存储能力，支持 JSON 文件存储模式。
"""

import asyncio
import os
from abc import ABC, abstractmethod
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import aiofiles
import orjson

from app.core.logger import logger
from app.models.usage_models import UsageRecord


class UsageStorage(ABC):
    """用量存储基类
    
    定义用量数据存储的抽象接口，支持记录的增删查操作。
    """

    @abstractmethod
    async def init(self) -> None:
        """初始化存储"""
        pass

    @abstractmethod
    async def save_record(self, record: UsageRecord) -> None:
        """保存单条用量记录
        
        Args:
            record: 用量记录对象
        """
        pass

    @abstractmethod
    async def get_records(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        model: Optional[str] = None,
        provider: Optional[str] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> Tuple[List[UsageRecord], int]:
        """获取用量记录列表
        
        Args:
            start_date: 开始日期（包含）
            end_date: 结束日期（包含）
            model: 模型名称筛选
            provider: 供应商名称筛选
            page: 页码（从1开始）
            page_size: 每页记录数
            
        Returns:
            (记录列表, 总记录数)
        """
        pass

    @abstractmethod
    async def get_all_records(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        model: Optional[str] = None,
        provider: Optional[str] = None,
    ) -> List[UsageRecord]:
        """获取所有符合条件的用量记录（用于汇总计算）
        
        Args:
            start_date: 开始日期（包含）
            end_date: 结束日期（包含）
            model: 模型名称筛选
            provider: 供应商名称筛选
            
        Returns:
            记录列表
        """
        pass

    @abstractmethod
    async def clear_records(
        self,
        before_date: Optional[datetime] = None,
    ) -> int:
        """清除用量记录
        
        Args:
            before_date: 清除此日期之前的记录，None 表示清除所有
            
        Returns:
            删除的记录数量
        """
        pass

    @abstractmethod
    async def close(self) -> None:
        """关闭存储连接"""
        pass


class FileUsageStorage(UsageStorage):
    """文件存储实现
    
    使用 JSON 文件存储用量记录，适用于单机部署场景。
    """

    def __init__(self, data_dir: Optional[Path] = None):
        """初始化文件存储
        
        Args:
            data_dir: 数据目录路径，默认为项目根目录下的 data 文件夹
        """
        if data_dir is None:
            data_dir = Path(__file__).parents[3] / "data"
        self.data_dir = data_dir
        self.usage_file = data_dir / "usage.json"
        self._lock = asyncio.Lock()
        self._cache: Optional[Dict[str, Any]] = None

    async def init(self) -> None:
        """初始化文件存储"""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        
        if not self.usage_file.exists():
            await self._write_data({"records": [], "updated_at": datetime.now().isoformat()})
            logger.info("[UsageStorage] 创建用量数据文件")
        else:
            # 加载到缓存
            await self._load_data()
            logger.info("[UsageStorage] 加载用量数据文件")

    async def _read_file(self) -> str:
        """读取文件内容"""
        async with aiofiles.open(self.usage_file, "r", encoding="utf-8") as f:
            return await f.read()

    async def _write_file(self, content: str) -> None:
        """写入文件内容"""
        async with aiofiles.open(self.usage_file, "w", encoding="utf-8") as f:
            await f.write(content)

    async def _load_data(self) -> Dict[str, Any]:
        """加载数据到缓存"""
        async with self._lock:
            if self._cache is not None:
                return self._cache
            
            try:
                if not self.usage_file.exists():
                    self._cache = {"records": [], "updated_at": datetime.now().isoformat()}
                    return self._cache
                
                content = await self._read_file()
                self._cache = orjson.loads(content)
                return self._cache
            except Exception as e:
                logger.error(f"[UsageStorage] 加载用量数据失败: {e}")
                self._cache = {"records": [], "updated_at": datetime.now().isoformat()}
                return self._cache

    async def _write_data(self, data: Dict[str, Any]) -> None:
        """写入数据并更新缓存"""
        async with self._lock:
            try:
                data["updated_at"] = datetime.now().isoformat()
                content = orjson.dumps(data, option=orjson.OPT_INDENT_2).decode()
                await self._write_file(content)
                self._cache = data
            except Exception as e:
                logger.error(f"[UsageStorage] 保存用量数据失败: {e}")
                raise

    def _record_to_dict(self, record: UsageRecord) -> Dict[str, Any]:
        """将 UsageRecord 转换为字典"""
        return {
            "id": record.id,
            "timestamp": record.timestamp.isoformat(),
            "model": record.model,
            "prompt_tokens": record.prompt_tokens,
            "completion_tokens": record.completion_tokens,
            "total_tokens": record.total_tokens,
            "request_id": record.request_id,
            "api_key_name": record.api_key_name,
        }

    def _dict_to_record(self, data: Dict[str, Any]) -> UsageRecord:
        """将字典转换为 UsageRecord"""
        return UsageRecord(
            id=data["id"],
            timestamp=datetime.fromisoformat(data["timestamp"]),
            model=data["model"],
            prompt_tokens=data["prompt_tokens"],
            completion_tokens=data["completion_tokens"],
            total_tokens=data["total_tokens"],
            request_id=data.get("request_id"),
            api_key_name=data.get("api_key_name"),
        )

    def _filter_records(
        self,
        records: List[Dict[str, Any]],
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        model: Optional[str] = None,
        provider: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """筛选记录"""
        filtered = records
        
        if start_date is not None:
            filtered = [
                r for r in filtered
                if datetime.fromisoformat(r["timestamp"]) >= start_date
            ]
        
        if end_date is not None:
            filtered = [
                r for r in filtered
                if datetime.fromisoformat(r["timestamp"]) <= end_date
            ]
        
        if model is not None:
            filtered = [r for r in filtered if r["model"] == model]
        
        if provider is not None:
            # 模型格式为 provider/model，提取 provider 部分进行匹配
            filtered = [
                r for r in filtered
                if r["model"].split("/")[0] == provider
            ]
        
        return filtered

    async def save_record(self, record: UsageRecord) -> None:
        """保存单条用量记录"""
        data = await self._load_data()
        records = data.get("records", [])
        records.append(self._record_to_dict(record))
        data["records"] = records
        await self._write_data(data)
        logger.debug(f"[UsageStorage] 保存用量记录: {record.id}")

    async def get_records(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        model: Optional[str] = None,
        provider: Optional[str] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> Tuple[List[UsageRecord], int]:
        """获取用量记录列表"""
        data = await self._load_data()
        records = data.get("records", [])
        
        # 筛选
        filtered = self._filter_records(records, start_date, end_date, model, provider)
        
        # 按时间倒序排列
        filtered.sort(key=lambda r: r["timestamp"], reverse=True)
        
        total = len(filtered)
        
        # 分页
        start_idx = (page - 1) * page_size
        end_idx = start_idx + page_size
        page_records = filtered[start_idx:end_idx]
        
        return [self._dict_to_record(r) for r in page_records], total

    async def get_all_records(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        model: Optional[str] = None,
        provider: Optional[str] = None,
    ) -> List[UsageRecord]:
        """获取所有符合条件的用量记录"""
        data = await self._load_data()
        records = data.get("records", [])
        
        # 筛选
        filtered = self._filter_records(records, start_date, end_date, model, provider)
        
        # 按时间倒序排列
        filtered.sort(key=lambda r: r["timestamp"], reverse=True)
        
        return [self._dict_to_record(r) for r in filtered]

    async def clear_records(
        self,
        before_date: Optional[datetime] = None,
    ) -> int:
        """清除用量记录"""
        data = await self._load_data()
        records = data.get("records", [])
        original_count = len(records)
        
        if before_date is None:
            # 清除所有记录
            data["records"] = []
            deleted_count = original_count
        else:
            # 只保留 before_date 之后的记录
            data["records"] = [
                r for r in records
                if datetime.fromisoformat(r["timestamp"]) >= before_date
            ]
            deleted_count = original_count - len(data["records"])
        
        await self._write_data(data)
        logger.info(f"[UsageStorage] 清除 {deleted_count} 条用量记录")
        return deleted_count

    async def close(self) -> None:
        """关闭存储连接"""
        self._cache = None
        logger.info("[UsageStorage] 文件存储已关闭")


# 全局存储实例
_usage_storage: Optional[UsageStorage] = None


async def get_usage_storage() -> UsageStorage:
    """获取用量存储实例（单例）
    
    根据环境变量 STORAGE_MODE 选择存储模式，支持 file 和 mysql。
    
    Returns:
        UsageStorage 实例
    """
    global _usage_storage
    
    if _usage_storage is None:
        import os
        import toml
        from pathlib import Path
        
        # 优先从环境变量获取
        mode = os.getenv("STORAGE_MODE", "").lower()
        database_url = os.getenv("DATABASE_URL", "")
        
        # 尝试从 config.toml 获取
        if not mode or (mode == "mysql" and not database_url):
            config_file = Path(__file__).parents[3] / "config.toml"
            if config_file.exists():
                try:
                    config = toml.load(config_file)
                    storage_config = config.get("storage", {})
                    if not mode:
                        mode = storage_config.get("mode", "file").lower()
                    if not database_url:
                        database_url = storage_config.get("database_url", "")
                except Exception as e:
                    logger.warning(f"[UsageStorage] 读取配置文件失败: {e}")

        # 默认回退
        if not mode:
            mode = "file"
            
        data_dir = Path(__file__).parents[3] / "data"
        
        if mode == "mysql":
            if not database_url:
                logger.warning("[UsageStorage] MySQL 模式配置不完整(缺 DATABASE_URL)，回退到文件存储")
                _usage_storage = FileUsageStorage(data_dir)
            else:
                try:
                    from app.services.usage.storage_mysql import MySQLUsageStorage
                    _usage_storage = MySQLUsageStorage(database_url)
                    logger.info("[UsageStorage] 使用 MySQL 存储")
                except ImportError:
                    logger.warning("[UsageStorage] MySQL 依赖未安装，回退到文件存储")
                    _usage_storage = FileUsageStorage(data_dir)
                except Exception as e:
                    logger.error(f"[UsageStorage] MySQL 初始化失败: {e}，回退到文件存储")
                    _usage_storage = FileUsageStorage(data_dir)
        else:
            if mode != "file":
                logger.warning(f"[UsageStorage] {mode} 模式暂未实现，使用文件存储")
            _usage_storage = FileUsageStorage(data_dir)
            logger.info("[UsageStorage] 使用文件存储")
        
        await _usage_storage.init()
    
    return _usage_storage
