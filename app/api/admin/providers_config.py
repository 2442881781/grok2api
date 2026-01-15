"""供应商管理 API"""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.admin.manage import verify_admin_session
from app.core.logger import logger
from app.services.provider.storage_mysql import get_provider_storage, Provider

router = APIRouter(prefix="/providers-config", tags=["Providers Configuration"])


class ProviderResponse(BaseModel):
    """供应商响应"""
    provider_key: str
    display_name: str
    description: str = ""
    icon: str = ""
    status: str = "active"
    sort_order: int = 0


class CreateProviderRequest(BaseModel):
    """创建供应商请求"""
    provider_key: str
    display_name: str
    description: str = ""
    icon: str = ""
    sort_order: int = 0


class UpdateProviderRequest(BaseModel):
    """更新供应商请求"""
    display_name: Optional[str] = None
    description: Optional[str] = None
    icon: Optional[str] = None
    status: Optional[str] = None
    sort_order: Optional[int] = None


@router.get("/", response_model=List[ProviderResponse])
async def list_providers(
    status: Optional[str] = None,
    _: bool = Depends(verify_admin_session)
):
    """获取所有供应商"""
    try:
        storage = await get_provider_storage()
        if not storage:
            # 返回默认的硬编码列表作为降级方案
            return [
                {"provider_key": "grok", "display_name": "xAI (Grok)", "status": "active", "sort_order": 1},
                {"provider_key": "openai", "display_name": "OpenAI", "status": "active", "sort_order": 2},
                {"provider_key": "claude", "display_name": "Anthropic", "status": "active", "sort_order": 3},
                {"provider_key": "gemini", "display_name": "Google AI", "status": "active", "sort_order": 4},
                {"provider_key": "kiro", "display_name": "Kiro (AWS)", "status": "active", "sort_order": 5},
                {"provider_key": "vertex-gemini", "display_name": "Vertex AI", "status": "active", "sort_order": 6},
            ]
        
        providers = await storage.get_all(status=status)
        return [ProviderResponse(
            provider_key=p.provider_key,
            display_name=p.display_name,
            description=p.description,
            icon=p.icon,
            status=p.status,
            sort_order=p.sort_order
        ) for p in providers]
    except Exception as e:
        logger.error(f"[Providers] Failed to list: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/", response_model=ProviderResponse)
async def create_provider(
    req: CreateProviderRequest,
    _: bool = Depends(verify_admin_session)
):
    """创建新供应商"""
    try:
        storage = await get_provider_storage()
        if not storage:
            raise HTTPException(status_code=503, detail="Storage not available")
        
        provider = Provider(
            provider_key=req.provider_key,
            display_name=req.display_name,
            description=req.description,
            icon=req.icon,
            sort_order=req.sort_order
        )
        
        await storage.add(provider)
        
        return ProviderResponse(
            provider_key=provider.provider_key,
            display_name=provider.display_name,
            description=provider.description,
            icon=provider.icon,
            status=provider.status,
            sort_order=provider.sort_order
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Providers] Failed to create: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/{provider_key}/status")
async def update_provider_status(
    provider_key: str,
    status: str,
    _: bool = Depends(verify_admin_session)
):
    """更新供应商状态"""
    try:
        storage = await get_provider_storage()
        if not storage:
            raise HTTPException(status_code=503, detail="Storage not available")
        
        success = await storage.update_status(provider_key, status)
        if not success:
            raise HTTPException(status_code=404, detail="Provider not found")
        
        return {"success": True}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Providers] Failed to update status: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/{provider_key}")
async def delete_provider(
    provider_key: str,
    _: bool = Depends(verify_admin_session)
):
    """删除供应商"""
    try:
        storage = await get_provider_storage()
        if not storage:
            raise HTTPException(status_code=503, detail="Storage not available")
        
        success = await storage.delete(provider_key)
        if not success:
            raise HTTPException(status_code=404, detail="Provider not found")
        
        return {"success": True}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Providers] Failed to delete: {e}")
        raise HTTPException(status_code=500, detail=str(e))
