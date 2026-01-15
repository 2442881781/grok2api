"""Gemini Context Cache 服务

提供与 Gemini API 交互的缓存管理功能。
"""

import asyncio
import time
from typing import Dict, Any, Optional, List

from app.core.logger import logger
from app.services.cache.storage import CacheStorage, CacheRecord, get_cache_storage


class GeminiCacheService:
    """Gemini 缓存服务"""

    def __init__(self, storage: CacheStorage = None):
        self.storage = storage or get_cache_storage()

    def _get_client(self, api_key: str):
        """获取 Gemini 客户端"""
        from google import genai
        return genai.Client(vertexai=True, api_key=api_key)

    async def create_cache(
        self,
        api_key: str,
        model: str,
        display_name: str,
        contents: List[Dict[str, Any]],
        system_instruction: str = None,
        ttl_seconds: int = 3600,
    ) -> Dict[str, Any]:
        """
        创建缓存

        Args:
            api_key: Vertex AI API Key
            model: 模型名称（如 gemini-2.0-flash-001）
            display_name: 显示名称
            contents: 要缓存的内容（OpenAI 格式的消息列表）
            system_instruction: 系统指令
            ttl_seconds: 缓存生存时间（秒）

        Returns:
            创建结果，包含 cache_name
        """
        from google.genai import types

        try:
            client = self._get_client(api_key)

            # 转换消息格式
            gemini_contents = self._transform_contents(contents)

            # 创建缓存配置
            config = types.CreateCachedContentConfig(
                display_name=display_name,
                contents=gemini_contents,
                ttl=f"{ttl_seconds}s",
            )

            if system_instruction:
                config.system_instruction = system_instruction

            # 在线程池中运行同步调用
            loop = asyncio.get_event_loop()
            cache = await loop.run_in_executor(
                None,
                lambda: client.caches.create(model=model, config=config)
            )

            # 保存到本地存储
            record = CacheRecord(
                cache_name=cache.name,
                display_name=display_name,
                model=model,
                provider="vertex-gemini",
                credential_key=api_key,
                content_summary=self._summarize_contents(contents),
                token_count=getattr(cache, 'usage_metadata', {}).get('total_token_count', 0) if hasattr(cache, 'usage_metadata') else 0,
                ttl_seconds=ttl_seconds,
                expires_at=int(time.time() * 1000) + (ttl_seconds * 1000),
                enabled=True,
            )

            await self.storage.add(record)

            logger.info(f"[GeminiCache] Created cache: {cache.name}")

            return {
                "success": True,
                "cache_name": cache.name,
                "display_name": display_name,
                "model": model,
                "ttl_seconds": ttl_seconds,
                "expires_at": record.expires_at,
                "message": "缓存创建成功",
            }

        except Exception as e:
            logger.error(f"[GeminiCache] Create cache failed: {e}")
            return {
                "success": False,
                "message": f"缓存创建失败: {str(e)}",
            }

    async def list_caches(
        self,
        credential_key: str = None,
        model: str = None,
        include_expired: bool = False,
    ) -> List[Dict[str, Any]]:
        """
        获取缓存列表

        Args:
            credential_key: 按凭证筛选
            model: 按模型筛选
            include_expired: 是否包含过期缓存

        Returns:
            缓存列表
        """
        if include_expired:
            caches = await self.storage.list_all()
        else:
            caches = await self.storage.list_usable(model=model, credential_key=credential_key)

        # 如果需要筛选
        result = []
        for cache in caches:
            if credential_key and cache.credential_key != credential_key:
                continue
            if model and cache.model != model:
                continue
            if not include_expired and cache.is_expired():
                continue
            result.append(cache.to_dict())

        return result

    async def get_cache(self, cache_name: str) -> Optional[Dict[str, Any]]:
        """获取缓存详情"""
        record = await self.storage.get(cache_name)
        return record.to_dict() if record else None

    async def get_cache_content(
        self,
        cache_name: str,
        api_key: str,
    ) -> Dict[str, Any]:
        """
        从 Gemini API 获取缓存的实际内容详情
        
        Args:
            cache_name: 缓存名称
            api_key: Vertex AI API Key
        
        Returns:
            包含缓存详细信息的字典，包括实际内容
        """
        try:
            client = self._get_client(api_key)
            loop = asyncio.get_event_loop()
            
            # 从 Gemini API 获取缓存详情
            cache = await loop.run_in_executor(
                None,
                lambda: client.caches.get(name=cache_name)
            )
            
            # 获取本地记录
            record = await self.storage.get(cache_name)
            
            # 构建详细信息
            result = {
                "cache_name": cache.name,
                "display_name": getattr(cache, 'display_name', record.display_name if record else cache.name),
                "model": getattr(cache, 'model', record.model if record else ''),
                "provider": "vertex-gemini",
                "credential_key": api_key,
            }
            
            # 添加内容信息
            if hasattr(cache, 'contents'):
                contents = []
                for content in cache.contents:
                    content_dict = {}
                    if hasattr(content, 'role'):
                        content_dict['role'] = content.role
                    if hasattr(content, 'parts'):
                        parts = []
                        for part in content.parts:
                            part_dict = {}
                            if hasattr(part, 'text') and part.text:
                                part_dict['text'] = part.text
                            if hasattr(part, 'inline_data') and part.inline_data:
                                part_dict['inline_data'] = {
                                    'mime_type': getattr(part.inline_data, 'mime_type', ''),
                                    'data': getattr(part.inline_data, 'data', '')[:100] + '...' if len(getattr(part.inline_data, 'data', '')) > 100 else getattr(part.inline_data, 'data', '')
                                }
                            if part_dict:
                                parts.append(part_dict)
                        content_dict['parts'] = parts
                    if content_dict:
                        contents.append(content_dict)
                result['contents'] = contents
            
            # 添加系统指令
            if hasattr(cache, 'system_instruction') and cache.system_instruction:
                if hasattr(cache.system_instruction, 'parts'):
                    sys_parts = []
                    for part in cache.system_instruction.parts:
                        if hasattr(part, 'text'):
                            sys_parts.append({'text': part.text})
                    if sys_parts:
                        result['system_instruction'] = {'parts': sys_parts}
            
            # 添加元数据
            if hasattr(cache, 'ttl'):
                result['ttl'] = str(cache.ttl)
            
            if hasattr(cache, 'create_time'):
                result['create_time'] = cache.create_time.isoformat() if hasattr(cache.create_time, 'isoformat') else str(cache.create_time)
            
            if hasattr(cache, 'update_time'):
                result['update_time'] = cache.update_time.isoformat() if hasattr(cache.update_time, 'isoformat') else str(cache.update_time)
            
            if hasattr(cache, 'expire_time'):
                result['expire_time'] = cache.expire_time.isoformat() if hasattr(cache.expire_time, 'isoformat') else str(cache.expire_time)
            
            if hasattr(cache, 'usage_metadata'):
                usage_meta = cache.usage_metadata
                result['usage_metadata'] = {
                    'total_token_count': getattr(usage_meta, 'total_token_count', 0) if usage_meta else 0,
                }
            
            # 合并本地记录的信息
            if record:
                result.update({
                    'content_summary': record.content_summary,
                    'token_count': result.get('usage_metadata', {}).get('total_token_count', record.token_count),
                    'ttl_seconds': record.ttl_seconds,
                    'expires_at': record.expires_at,
                    'enabled': record.enabled,
                    'usage_count': record.usage_count,
                    'last_used_at': record.last_used_at,
                    'created_at': record.created_at,
                    'updated_at': record.updated_at,
                })
            
            logger.info(f"[GeminiCache] Retrieved cache content: {cache_name}")
            return result
            
        except Exception as e:
            logger.error(f"[GeminiCache] Get cache content failed: {e}")
            raise Exception(f"获取缓存内容失败: {str(e)}")

    async def toggle_cache(self, cache_name: str, enabled: bool) -> Dict[str, Any]:
        """
        开启/关闭缓存

        Args:
            cache_name: 缓存名称
            enabled: 是否启用

        Returns:
            操作结果
        """
        record = await self.storage.set_enabled(cache_name, enabled)
        if record:
            return {
                "success": True,
                "cache_name": cache_name,
                "enabled": enabled,
                "message": f"缓存已{'启用' if enabled else '禁用'}",
            }
        return {
            "success": False,
            "message": "缓存不存在",
        }

    async def delete_cache(
        self,
        cache_name: str,
        api_key: str = None,
        delete_remote: bool = True,
    ) -> Dict[str, Any]:
        """
        删除缓存

        Args:
            cache_name: 缓存名称
            api_key: API Key（用于删除远程缓存）
            delete_remote: 是否同时删除 Gemini 服务端的缓存

        Returns:
            操作结果
        """
        try:
            # 获取缓存记录
            record = await self.storage.get(cache_name)
            if not record:
                return {
                    "success": False,
                    "message": "缓存不存在",
                }

            # 删除远程缓存
            if delete_remote and api_key:
                try:
                    client = self._get_client(api_key)
                    loop = asyncio.get_event_loop()
                    await loop.run_in_executor(
                        None,
                        lambda: client.caches.delete(name=cache_name)
                    )
                    logger.info(f"[GeminiCache] Deleted remote cache: {cache_name}")
                except Exception as e:
                    logger.warning(f"[GeminiCache] Failed to delete remote cache: {e}")
                    # 继续删除本地记录

            # 删除本地记录
            await self.storage.delete(cache_name)

            return {
                "success": True,
                "cache_name": cache_name,
                "message": "缓存已删除",
            }

        except Exception as e:
            logger.error(f"[GeminiCache] Delete cache failed: {e}")
            return {
                "success": False,
                "message": f"删除缓存失败: {str(e)}",
            }

    async def refresh_cache(
        self,
        cache_name: str,
        api_key: str,
        ttl_seconds: int = 3600,
    ) -> Dict[str, Any]:
        """
        刷新缓存 TTL

        Args:
            cache_name: 缓存名称
            api_key: API Key
            ttl_seconds: 新的 TTL（秒）

        Returns:
            操作结果
        """
        from google.genai import types

        try:
            record = await self.storage.get(cache_name)
            if not record:
                return {
                    "success": False,
                    "message": "缓存不存在",
                }

            client = self._get_client(api_key)
            loop = asyncio.get_event_loop()

            # 更新远程缓存 TTL
            config = types.UpdateCachedContentConfig(ttl=f"{ttl_seconds}s")
            await loop.run_in_executor(
                None,
                lambda: client.caches.update(name=cache_name, config=config)
            )

            # 更新本地记录
            new_expires_at = int(time.time() * 1000) + (ttl_seconds * 1000)
            await self.storage.update(
                cache_name,
                ttl_seconds=ttl_seconds,
                expires_at=new_expires_at,
            )

            logger.info(f"[GeminiCache] Refreshed cache TTL: {cache_name}")

            return {
                "success": True,
                "cache_name": cache_name,
                "ttl_seconds": ttl_seconds,
                "expires_at": new_expires_at,
                "message": "缓存 TTL 已刷新",
            }

        except Exception as e:
            logger.error(f"[GeminiCache] Refresh cache failed: {e}")
            return {
                "success": False,
                "message": f"刷新缓存失败: {str(e)}",
            }

    async def sync_from_remote(self, api_key: str) -> Dict[str, Any]:
        """
        从 Gemini 服务端同步缓存列表

        Args:
            api_key: API Key

        Returns:
            同步结果
        """
        try:
            client = self._get_client(api_key)
            loop = asyncio.get_event_loop()

            # 获取远程缓存列表
            remote_caches = await loop.run_in_executor(
                None,
                lambda: list(client.caches.list())
            )

            synced = 0
            for cache in remote_caches:
                # 检查是否已存在
                existing = await self.storage.get(cache.name)
                if not existing:
                    # 添加到本地存储
                    expire_time = getattr(cache, 'expire_time', None)
                    if expire_time:
                        expires_at = int(expire_time.timestamp() * 1000)
                    else:
                        expires_at = int(time.time() * 1000) + 3600000  # 默认 1 小时

                    record = CacheRecord(
                        cache_name=cache.name,
                        display_name=getattr(cache, 'display_name', cache.name),
                        model=getattr(cache, 'model', ''),
                        provider="vertex-gemini",
                        credential_key=api_key,
                        content_summary="从远程同步",
                        expires_at=expires_at,
                        enabled=True,
                    )
                    await self.storage.add(record)
                    synced += 1

            logger.info(f"[GeminiCache] Synced {synced} caches from remote")

            return {
                "success": True,
                "synced": synced,
                "total_remote": len(remote_caches),
                "message": f"同步完成，新增 {synced} 个缓存",
            }

        except Exception as e:
            logger.error(f"[GeminiCache] Sync from remote failed: {e}")
            return {
                "success": False,
                "message": f"同步失败: {str(e)}",
            }

    async def get_usable_cache(
        self,
        model: str,
        credential_key: str = None,
    ) -> Optional[CacheRecord]:
        """
        获取可用的缓存（用于 chat_completion）

        Args:
            model: 模型名称
            credential_key: 凭证 key

        Returns:
            可用的缓存记录，如果没有则返回 None
        """
        caches = await self.storage.list_usable(model=model, credential_key=credential_key)
        if caches:
            # 返回最近使用的缓存
            caches.sort(key=lambda c: c.last_used_at or 0, reverse=True)
            return caches[0]
        return None

    async def record_cache_usage(self, cache_name: str):
        """记录缓存使用"""
        await self.storage.record_usage(cache_name)

    async def cleanup_expired(self) -> int:
        """清理过期缓存"""
        return await self.storage.delete_expired()

    async def get_stats(self) -> Dict[str, Any]:
        """获取缓存统计信息"""
        return await self.storage.get_stats()

    def _transform_contents(self, contents: List[Dict[str, Any]]) -> List:
        """将 OpenAI 格式消息转换为 Gemini 格式"""
        from google.genai import types

        result = []
        for msg in contents:
            role = msg.get("role", "user")
            content = msg.get("content", "")

            # Gemini 只支持 user 和 model 角色
            gemini_role = "user" if role in ["user", "system"] else "model"

            if isinstance(content, str):
                parts = [types.Part.from_text(text=content)]
            elif isinstance(content, list):
                parts = []
                for part in content:
                    if part.get("type") == "text":
                        parts.append(types.Part.from_text(text=part.get("text", "")))
            else:
                parts = [types.Part.from_text(text=str(content))]

            result.append(types.Content(role=gemini_role, parts=parts))

        return result

    def _summarize_contents(self, contents: List[Dict[str, Any]]) -> str:
        """生成内容摘要"""
        total_chars = 0
        for msg in contents:
            content = msg.get("content", "")
            if isinstance(content, str):
                total_chars += len(content)
            elif isinstance(content, list):
                for part in content:
                    if part.get("type") == "text":
                        total_chars += len(part.get("text", ""))

        return f"{len(contents)} 条消息，约 {total_chars} 字符"


# 全局服务实例
_cache_service: Optional[GeminiCacheService] = None


def get_cache_service() -> GeminiCacheService:
    """获取缓存服务实例"""
    global _cache_service
    if _cache_service is None:
        _cache_service = GeminiCacheService()
    return _cache_service
