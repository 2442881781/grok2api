from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse

from app.api.admin.manage import verify_admin_session
from app.core.logger import logger
from app.models.apikey_models import ApiKey, CreateApiKeyRequest, UpdateApiKeyRequest
from app.services.apikey.service import api_key_service

router = APIRouter(prefix="/apikeys", tags=["API Keys Management"])

@router.get("/", response_model=List[ApiKey])
async def list_apikeys(
    _: bool = Depends(verify_admin_session)
):
    """获取所有 API Keys"""
    try:
        return await api_key_service.get_all_keys()
    except Exception as e:
        logger.error(f"[ApiKeys] Failed to list keys: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/", response_model=ApiKey)
async def create_apikey(
    req: CreateApiKeyRequest,
    _: bool = Depends(verify_admin_session)
):
    """创建新的 API Key"""
    try:
        return await api_key_service.create_key(
            name=req.name,
            allowed_providers=req.allowed_providers or [],
            allowed_credentials=req.allowed_credentials or [],
            cache_enabled=req.cache_enabled,
            cache_ttl_seconds=req.cache_ttl_seconds
        )
    except Exception as e:
        logger.error(f"[ApiKeys] Failed to create key: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.put("/{key}", response_model=ApiKey)
async def update_apikey(
    key: str,
    req: UpdateApiKeyRequest,
    _: bool = Depends(verify_admin_session)
):
    """更新 API Key"""
    try:
        updated = await api_key_service.update_key(key, req.dict(exclude_unset=True))
        if not updated:
            raise HTTPException(status_code=404, detail="API Key not found")
        return updated
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[ApiKeys] Failed to update key: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/{key}")
async def delete_apikey(
    key: str,
    _: bool = Depends(verify_admin_session)
):
    """删除 API Key"""
    try:
        success = await api_key_service.delete_key(key)
        if not success:
            raise HTTPException(status_code=404, detail="API Key not found")
        return {"success": True}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[ApiKeys] Failed to delete key: {e}")
        raise HTTPException(status_code=500, detail=str(e))
