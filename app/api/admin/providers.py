"""Provider 管理接口"""

from typing import Dict, Any, List
from fastapi import APIRouter, HTTPException, Depends

from app.core.logger import logger
from app.api.admin.manage import verify_admin_session
from app.services.providers.registry import provider_registry
from app.services.token.manager_v2 import credential_manager


router = APIRouter(tags=["Provider 管理"])


@router.get("/api/providers")
async def list_providers(_: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """获取所有 Provider 列表"""
    try:
        logger.debug("[Providers] 获取 Provider 列表")
        
        providers = provider_registry.list_providers()
        all_tokens = await credential_manager.get_all_tokens()
        
        data = []
        for provider in providers:
            # 统计该 Provider 的凭证数量
            provider_tokens = all_tokens.get(provider.name, {})
            credential_count = sum(len(creds) for creds in provider_tokens.values())
            
            data.append({
                "name": provider.name,
                "display_name": provider.display_name,
                "enabled": provider.is_enabled(),
                "model_count": len(provider.supported_models),
                "credential_count": credential_count
            })
        
        logger.debug(f"[Providers] 返回 {len(data)} 个 Provider")
        return {"success": True, "data": data}
        
    except Exception as e:
        logger.error(f"[Providers] 获取列表失败: {e}")
        raise HTTPException(status_code=500, detail={"error": f"获取失败: {e}", "code": "PROVIDERS_LIST_ERROR"})


@router.post("/api/providers/{name}/enable")
async def enable_provider(name: str, _: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """启用 Provider"""
    try:
        logger.debug(f"[Providers] 启用 Provider: {name}")
        
        success = provider_registry.enable(name)
        if not success:
            raise HTTPException(status_code=404, detail={"error": f"Provider 不存在: {name}", "code": "PROVIDER_NOT_FOUND"})
        
        logger.info(f"[Providers] Provider 已启用: {name}")
        return {"success": True, "message": f"Provider {name} 已启用"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Providers] 启用失败: {e}")
        raise HTTPException(status_code=500, detail={"error": f"启用失败: {e}", "code": "PROVIDER_ENABLE_ERROR"})


@router.post("/api/providers/{name}/disable")
async def disable_provider(name: str, _: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """禁用 Provider"""
    try:
        logger.debug(f"[Providers] 禁用 Provider: {name}")
        
        success = provider_registry.disable(name)
        if not success:
            raise HTTPException(status_code=404, detail={"error": f"Provider 不存在: {name}", "code": "PROVIDER_NOT_FOUND"})
        
        logger.info(f"[Providers] Provider 已禁用: {name}")
        return {"success": True, "message": f"Provider {name} 已禁用"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Providers] 禁用失败: {e}")
        raise HTTPException(status_code=500, detail={"error": f"禁用失败: {e}", "code": "PROVIDER_DISABLE_ERROR"})


@router.get("/api/providers/{name}")
async def get_provider(name: str, _: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """获取单个 Provider 详情"""
    try:
        logger.debug(f"[Providers] 获取 Provider 详情: {name}")
        
        provider = provider_registry.get_provider(name)
        if not provider:
            raise HTTPException(status_code=404, detail={"error": f"Provider 不存在: {name}", "code": "PROVIDER_NOT_FOUND"})
        
        all_tokens = await credential_manager.get_all_tokens()
        provider_tokens = all_tokens.get(name, {})
        credential_count = sum(len(creds) for creds in provider_tokens.values())
        
        models = []
        for model in provider.supported_models:
            models.append({
                "id": provider.get_full_model_id(model.id),
                "name": model.name,
                "capabilities": [c.value for c in model.capabilities],
                "max_tokens": model.max_tokens,
                "context_window": model.context_window,
                "is_default": model.is_default
            })
        
        data = {
            "name": provider.name,
            "display_name": provider.display_name,
            "enabled": provider.is_enabled(),
            "model_count": len(provider.supported_models),
            "credential_count": credential_count,
            "models": models,
            "config_schema": provider.config_schema
        }
        
        return {"success": True, "data": data}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Providers] 获取详情失败: {e}")
        raise HTTPException(status_code=500, detail={"error": f"获取失败: {e}", "code": "PROVIDER_GET_ERROR"})
