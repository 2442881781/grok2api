"""文件存储实现 - 兼容旧格式，内存中使用结构化数据"""

import time
import asyncio
import orjson
import aiofiles
import portalocker
from pathlib import Path
from typing import Dict, Any, Optional, List

from app.core.logger import logger
from app.core.credential_storage import BaseCredentialStorage, CredentialRecord


class FileCredentialStorage(BaseCredentialStorage):
    """
    文件存储实现
    
    内部使用结构化的 CredentialRecord，但文件格式保持兼容旧格式。
    这样可以在不改变文件格式的情况下，享受结构化数据的好处。
    """

    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.token_file = data_dir / "token.json"
        self._lock = asyncio.Lock()
        self._records: Dict[str, CredentialRecord] = {}  # key: provider:type:credential_key
        self._dirty = False

    def _make_key(self, provider: str, credential_type: str, credential_key: str) -> str:
        """生成内部索引 key"""
        return f"{provider}:{credential_type}:{credential_key}"

    async def init_db(self) -> None:
        """初始化文件存储"""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        
        if self.token_file.exists():
            await self._load_from_file()
        else:
            # 创建空文件
            await self._save_to_file()
        
        logger.info(f"[CredentialStorage] 文件存储初始化完成: {self.token_file}")

    async def _load_from_file(self) -> None:
        """从文件加载数据"""
        try:
            async with self._lock:
                with open(self.token_file, "r", encoding="utf-8") as f:
                    portalocker.lock(f, portalocker.LOCK_SH)
                    try:
                        content = f.read()
                        data = orjson.loads(content) if content else {}
                    finally:
                        portalocker.unlock(f)
                
                # 迁移旧格式
                data = self._migrate_data(data)
                
                # 转换为结构化记录
                self._records.clear()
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
                                cache_enabled=token_data.get("cache_enabled", False),
                                cache_ttl_seconds=token_data.get("cache_ttl_seconds"),
                                created_at=token_data.get("createdTime"),
                            )
                            key = self._make_key(provider, credential_type, credential_key)
                            self._records[key] = record
                
                logger.info(f"[CredentialStorage] 加载了 {len(self._records)} 个凭证")
        except Exception as e:
            logger.error(f"[CredentialStorage] 加载文件失败: {e}")
            self._records = {}

    def _migrate_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """迁移旧格式数据"""
        # 检查是否是旧格式（顶层有 ssoNormal 或 ssoSuper）
        if "ssoNormal" in data or "ssoSuper" in data:
            logger.info("[CredentialStorage] 检测到旧格式数据，正在迁移...")
            return {
                "grok": {
                    "ssoNormal": data.get("ssoNormal", {}),
                    "ssoSuper": data.get("ssoSuper", {}),
                },
                "openai": {"keys": {}},
                "claude": {"keys": {}},
                "gemini": {"keys": {}},
            }
        return data

    async def _save_to_file(self) -> None:
        """保存数据到文件（旧格式）"""
        try:
            # 转换为旧格式
            data: Dict[str, Dict[str, Dict[str, Any]]] = {}
            for record in self._records.values():
                if record.provider not in data:
                    data[record.provider] = {}
                if record.credential_type not in data[record.provider]:
                    data[record.provider][record.credential_type] = {}
                
                data[record.provider][record.credential_type][record.credential_key] = record.to_legacy_dict()
            
            async with self._lock:
                with open(self.token_file, "w", encoding="utf-8") as f:
                    portalocker.lock(f, portalocker.LOCK_EX)
                    try:
                        content = orjson.dumps(data, option=orjson.OPT_INDENT_2).decode()
                        f.write(content)
                        f.flush()
                    finally:
                        portalocker.unlock(f)
            
            self._dirty = False
        except Exception as e:
            logger.error(f"[CredentialStorage] 保存文件失败: {e}")
            raise

    async def save_if_dirty(self) -> None:
        """如果有修改则保存"""
        if self._dirty:
            await self._save_to_file()

    async def get_all(
        self, 
        provider: Optional[str] = None,
        credential_type: Optional[str] = None,
        status: Optional[str] = None
    ) -> List[CredentialRecord]:
        """获取凭证列表"""
        result = []
        for record in self._records.values():
            if provider and record.provider != provider:
                continue
            if credential_type and record.credential_type != credential_type:
                continue
            if status and record.status != status:
                continue
            result.append(record)
        
        # 按创建时间倒序
        result.sort(key=lambda r: r.created_at or 0, reverse=True)
        return result

    async def get_by_key(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str
    ) -> Optional[CredentialRecord]:
        """根据 key 获取单个凭证"""
        key = self._make_key(provider, credential_type, credential_key)
        return self._records.get(key)

    async def add(self, record: CredentialRecord) -> int:
        """添加凭证，返回 ID（文件存储返回 0）"""
        key = self._make_key(record.provider, record.credential_type, record.credential_key)
        
        if key in self._records:
            # 已存在，更新时间
            self._records[key].updated_at = int(time.time() * 1000)
        else:
            self._records[key] = record
        
        self._dirty = True
        await self._save_to_file()
        return 0

    async def add_batch(self, records: List[CredentialRecord]) -> int:
        """批量添加凭证，返回成功数量"""
        count = 0
        now = int(time.time() * 1000)
        
        for record in records:
            key = self._make_key(record.provider, record.credential_type, record.credential_key)
            
            if key not in self._records:
                self._records[key] = record
                count += 1
            else:
                self._records[key].updated_at = now
        
        if count > 0:
            self._dirty = True
            await self._save_to_file()
        
        return count

    async def update(self, record: CredentialRecord) -> bool:
        """更新凭证"""
        key = self._make_key(record.provider, record.credential_type, record.credential_key)
        
        if key not in self._records:
            return False
        
        record.updated_at = int(time.time() * 1000)
        self._records[key] = record
        self._dirty = True
        await self._save_to_file()
        return True

    async def delete(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str
    ) -> bool:
        """删除凭证"""
        key = self._make_key(provider, credential_type, credential_key)
        
        if key not in self._records:
            return False
        
        del self._records[key]
        self._dirty = True
        await self._save_to_file()
        return True

    async def delete_batch(
        self, 
        provider: str, 
        credential_type: str, 
        credential_keys: List[str]
    ) -> int:
        """批量删除凭证，返回删除数量"""
        count = 0
        
        for credential_key in credential_keys:
            key = self._make_key(provider, credential_type, credential_key)
            if key in self._records:
                del self._records[key]
                count += 1
        
        if count > 0:
            self._dirty = True
            await self._save_to_file()
        
        return count

    async def update_status(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str,
        status: str
    ) -> bool:
        """更新凭证状态"""
        key = self._make_key(provider, credential_type, credential_key)
        
        if key not in self._records:
            return False
        
        self._records[key].status = status
        self._records[key].updated_at = int(time.time() * 1000)
        self._dirty = True
        await self._save_to_file()
        return True

    async def update_tags(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str,
        tags: List[str]
    ) -> bool:
        """更新凭证标签"""
        key = self._make_key(provider, credential_type, credential_key)
        
        if key not in self._records:
            return False
        
        self._records[key].tags = tags
        self._records[key].updated_at = int(time.time() * 1000)
        self._dirty = True
        await self._save_to_file()
        return True

    async def update_note(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str,
        note: str
    ) -> bool:
        """更新凭证备注"""
        key = self._make_key(provider, credential_type, credential_key)
        
        if key not in self._records:
            return False
        
        self._records[key].note = note
        self._records[key].updated_at = int(time.time() * 1000)
        self._dirty = True
        await self._save_to_file()
        return True

    async def update_account(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str,
        account: str
    ) -> bool:
        """更新凭证账号"""
        key = self._make_key(provider, credential_type, credential_key)
        
        if key not in self._records:
            return False
        
        self._records[key].account = account
        self._records[key].updated_at = int(time.time() * 1000)
        self._dirty = True
        await self._save_to_file()
        return True

    async def update_cache_enabled(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str,
        cache_enabled: bool,
        cache_ttl_seconds: Optional[int] = None
    ) -> bool:
        """更新凭证缓存启用状态"""
        key = self._make_key(provider, credential_type, credential_key)
        
        if key not in self._records:
            return False
        
        self._records[key].cache_enabled = cache_enabled
        if cache_ttl_seconds is not None:
            self._records[key].cache_ttl_seconds = cache_ttl_seconds
            
        self._records[key].updated_at = int(time.time() * 1000)
        self._dirty = True
        await self._save_to_file()
        return True

    async def update_key(
        self, 
        provider: str, 
        credential_type: str, 
        old_key: str,
        new_key: str
    ) -> bool:
        """更新凭证 key"""
        old_internal_key = self._make_key(provider, credential_type, old_key)
        new_internal_key = self._make_key(provider, credential_type, new_key)
        
        if old_internal_key not in self._records:
            return False
        
        if new_internal_key in self._records:
            return False  # 新 key 已存在
        
        record = self._records[old_internal_key]
        record.credential_key = new_key
        record.updated_at = int(time.time() * 1000)
        
        del self._records[old_internal_key]
        self._records[new_internal_key] = record
        
        self._dirty = True
        await self._save_to_file()
        return True

    async def record_failure(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str,
        reason: str
    ) -> bool:
        """记录失败"""
        key = self._make_key(provider, credential_type, credential_key)
        
        if key not in self._records:
            return False
        
        now = int(time.time() * 1000)
        self._records[key].failed_count += 1
        self._records[key].last_failure_time = now
        self._records[key].last_failure_reason = reason
        self._records[key].updated_at = now
        self._dirty = True
        # 不立即保存，等待批量保存
        return True

    async def reset_failure(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str
    ) -> bool:
        """重置失败计数"""
        key = self._make_key(provider, credential_type, credential_key)
        
        if key not in self._records:
            return False
        
        self._records[key].failed_count = 0
        self._records[key].last_failure_time = None
        self._records[key].last_failure_reason = None
        self._records[key].updated_at = int(time.time() * 1000)
        self._dirty = True
        # 不立即保存，等待批量保存
        return True

    async def update_queries(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str,
        remaining: int,
        heavy_remaining: int
    ) -> bool:
        """更新查询次数"""
        key = self._make_key(provider, credential_type, credential_key)
        
        if key not in self._records:
            return False
        
        self._records[key].remaining_queries = remaining
        self._records[key].heavy_remaining_queries = heavy_remaining
        self._records[key].updated_at = int(time.time() * 1000)
        self._dirty = True
        # 不立即保存，等待批量保存
        return True

    async def get_stats(
        self, 
        provider: Optional[str] = None
    ) -> Dict[str, Any]:
        """获取统计信息"""
        stats: Dict[str, Any] = {}
        
        for record in self._records.values():
            if provider and record.provider != provider:
                continue
            
            p = record.provider
            if p not in stats:
                stats[p] = {"total": 0, "by_type": {}, "by_status": {}}
            
            stats[p]["total"] += 1
            
            ct = record.credential_type
            if ct not in stats[p]["by_type"]:
                stats[p]["by_type"][ct] = 0
            stats[p]["by_type"][ct] += 1
            
            st = record.status
            if st not in stats[p]["by_status"]:
                stats[p]["by_status"][st] = 0
            stats[p]["by_status"][st] += 1
        
        return stats

    # ==================== 兼容旧 TokenManager 的方法 ====================

    def get_tokens(self) -> Dict[str, Any]:
        """获取所有 token（旧格式，兼容 GrokTokenManager）"""
        data: Dict[str, Dict[str, Dict[str, Any]]] = {}
        
        for record in self._records.values():
            if record.provider not in data:
                data[record.provider] = {}
            if record.credential_type not in data[record.provider]:
                data[record.provider][record.credential_type] = {}
            
            data[record.provider][record.credential_type][record.credential_key] = record.to_legacy_dict()
        
        return data

    def get_tokens_by_provider(self, provider: str) -> Dict[str, Dict[str, Any]]:
        """获取指定 provider 的 token（旧格式）"""
        data: Dict[str, Dict[str, Any]] = {}
        
        for record in self._records.values():
            if record.provider != provider:
                continue
            
            if record.credential_type not in data:
                data[record.credential_type] = {}
            
            data[record.credential_type][record.credential_key] = record.to_legacy_dict()
        
        return data

    def find_token(self, provider: str, token: str) -> tuple:
        """查找 token（兼容旧接口）"""
        for record in self._records.values():
            if record.provider == provider and record.credential_key == token:
                return record.credential_type, record.to_legacy_dict()
        return None, None
