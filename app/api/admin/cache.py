"""Gemini Context Cache 管理 API

提供缓存的创建、列表、删除、开关等管理功能。
"""

from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.admin.manage import verify_admin_session
from app.core.logger import logger
from app.services.cache import get_cache_service


router = APIRouter(prefix="/cache", tags=["Cache Management"])


# ============ Request/Response Models ============

class CreateCacheRequest(BaseModel):
    """创建缓存请求"""
    api_key: str = Field(..., description="Vertex AI API Key")
    model: str = Field(..., description="模型名称，如 gemini-2.0-flash-001")
    display_name: str = Field(..., description="显示名称")
    contents: List[Dict[str, Any]] = Field(..., description="要缓存的内容（OpenAI 格式消息列表）")
    system_instruction: Optional[str] = Field(None, description="系统指令")
    ttl_seconds: int = Field(3600, ge=60, le=86400, description="缓存生存时间（秒），60-86400")


class ToggleCacheRequest(BaseModel):
    """开关缓存请求"""
    cache_name: str = Field(..., description="缓存名称")
    enabled: bool = Field(..., description="是否启用")


class DeleteCacheRequest(BaseModel):
    """删除缓存请求"""
    cache_name: str = Field(..., description="缓存名称")
    api_key: Optional[str] = Field(None, description="API Key（用于删除远程缓存）")
    delete_remote: bool = Field(True, description="是否同时删除远程缓存")


class RefreshCacheRequest(BaseModel):
    """刷新缓存 TTL 请求"""
    cache_name: str = Field(..., description="缓存名称")
    api_key: str = Field(..., description="API Key")
    ttl_seconds: int = Field(3600, ge=60, le=86400, description="新的 TTL（秒）")


class SyncCacheRequest(BaseModel):
    """同步缓存请求"""
    api_key: str = Field(..., description="API Key")


class GetCacheContentRequest(BaseModel):
    """获取缓存内容请求"""
    cache_name: str = Field(..., description="缓存名称")
    api_key: str = Field(..., description="Vertex AI API Key")


class CacheResponse(BaseModel):
    """缓存操作响应"""
    success: bool
    message: str
    data: Optional[Dict[str, Any]] = None


# ============ API Endpoints ============

@router.post("/create", response_model=CacheResponse)
async def create_cache(
    request: CreateCacheRequest,
    _: bool = Depends(verify_admin_session)
):
    """
    创建缓存

    使用 Vertex AI Gemini API 创建上下文缓存。
    缓存可用于减少重复大量上下文的 token 消耗和延迟。
    """
    service = get_cache_service()
    result = await service.create_cache(
        api_key=request.api_key,
        model=request.model,
        display_name=request.display_name,
        contents=request.contents,
        system_instruction=request.system_instruction,
        ttl_seconds=request.ttl_seconds,
    )

    return CacheResponse(
        success=result.get("success", False),
        message=result.get("message", ""),
        data=result if result.get("success") else None,
    )


@router.get("/list", response_model=CacheResponse)
async def list_caches(
    credential_key: Optional[str] = None,
    model: Optional[str] = None,
    include_expired: bool = False,
    _: bool = Depends(verify_admin_session)
):
    """
    获取缓存列表

    可按凭证、模型筛选，默认不包含过期缓存。
    """
    service = get_cache_service()
    caches = await service.list_caches(
        credential_key=credential_key,
        model=model,
        include_expired=include_expired,
    )

    return CacheResponse(
        success=True,
        message=f"共 {len(caches)} 个缓存",
        data={"caches": caches},
    )


@router.get("/stats", response_model=CacheResponse)
async def get_cache_stats(_: bool = Depends(verify_admin_session)):
    """获取缓存统计信息"""
    service = get_cache_service()
    stats = await service.get_stats()

    return CacheResponse(
        success=True,
        message="获取成功",
        data=stats,
    )


@router.get("/{cache_name:path}", response_model=CacheResponse)
async def get_cache(
    cache_name: str,
    include_content: bool = False,
    api_key: Optional[str] = None,
    _: bool = Depends(verify_admin_session)
):
    """
    获取缓存详情
    
    参数:
    - cache_name: 缓存名称
    - include_content: 是否包含实际内容（需要从 Gemini API 获取）
    - api_key: API Key（当 include_content=True 时必需）
    """
    service = get_cache_service()
    
    if include_content:
        if not api_key:
            return CacheResponse(
                success=False,
                message="获取缓存内容需要提供 api_key 参数",
            )
        try:
            cache = await service.get_cache_content(cache_name, api_key)
            return CacheResponse(
                success=True,
                message="获取成功",
                data=cache,
            )
        except Exception as e:
            return CacheResponse(
                success=False,
                message=f"获取缓存内容失败: {str(e)}",
            )
    else:
        # 只返回本地元数据
        cache = await service.get_cache(cache_name)
        if cache:
            return CacheResponse(
                success=True,
                message="获取成功",
                data=cache,
            )
        else:
            return CacheResponse(
                success=False,
                message="缓存不存在",
            )


@router.post("/toggle", response_model=CacheResponse)
async def toggle_cache(
    request: ToggleCacheRequest,
    _: bool = Depends(verify_admin_session)
):
    """
    开启/关闭缓存

    控制缓存是否在 chat_completion 中被使用。
    """
    service = get_cache_service()
    result = await service.toggle_cache(
        cache_name=request.cache_name,
        enabled=request.enabled,
    )

    return CacheResponse(
        success=result.get("success", False),
        message=result.get("message", ""),
        data=result if result.get("success") else None,
    )


@router.post("/delete", response_model=CacheResponse)
async def delete_cache(
    request: DeleteCacheRequest,
    _: bool = Depends(verify_admin_session)
):
    """
    删除缓存

    可选择是否同时删除 Gemini 服务端的缓存。
    """
    service = get_cache_service()
    result = await service.delete_cache(
        cache_name=request.cache_name,
        api_key=request.api_key,
        delete_remote=request.delete_remote,
    )

    return CacheResponse(
        success=result.get("success", False),
        message=result.get("message", ""),
    )


@router.post("/refresh", response_model=CacheResponse)
async def refresh_cache(
    request: RefreshCacheRequest,
    _: bool = Depends(verify_admin_session)
):
    """
    刷新缓存 TTL

    延长缓存的过期时间。
    """
    service = get_cache_service()
    result = await service.refresh_cache(
        cache_name=request.cache_name,
        api_key=request.api_key,
        ttl_seconds=request.ttl_seconds,
    )

    return CacheResponse(
        success=result.get("success", False),
        message=result.get("message", ""),
        data=result if result.get("success") else None,
    )


@router.post("/sync", response_model=CacheResponse)
async def sync_caches(
    request: SyncCacheRequest,
    _: bool = Depends(verify_admin_session)
):
    """
    从 Gemini 服务端同步缓存

    获取远程缓存列表并同步到本地。
    """
    service = get_cache_service()
    result = await service.sync_from_remote(api_key=request.api_key)

    return CacheResponse(
        success=result.get("success", False),
        message=result.get("message", ""),
        data=result if result.get("success") else None,
    )


@router.post("/cleanup", response_model=CacheResponse)
async def cleanup_expired_caches(_: bool = Depends(verify_admin_session)):
    """
    清理过期缓存

    删除所有已过期的本地缓存记录。
    """
    service = get_cache_service()
    count = await service.cleanup_expired()

    return CacheResponse(
        success=True,
        message=f"已清理 {count} 个过期缓存",
        data={"deleted_count": count},
    )


@router.post("/content", response_model=CacheResponse)
async def get_cache_content(
    request: GetCacheContentRequest,
    _: bool = Depends(verify_admin_session)
):
    """
    获取缓存的实际内容

    从 Gemini API 获取缓存的完整内容，包括对话历史、系统指令等。
    
    参数（通过请求体传入）:
    - cache_name: 缓存名称
    - api_key: Vertex AI API Key
    """
    service = get_cache_service()
    try:
        cache = await service.get_cache_content(request.cache_name, request.api_key)
        return CacheResponse(
            success=True,
            message="获取成功",
            data=cache,
        )
    except Exception as e:
        return CacheResponse(
            success=False,
            message=f"获取缓存内容失败: {str(e)}",
        )
