"""模型接口 - OpenAI兼容的模型列表端点

Requirements:
- 3.6: /v1/models 端点返回所有启用 Provider 的模型，使用 provider/model 格式
- 3.7: 同一模型在多个 Provider 可用时分别列出
"""

import time
from typing import Dict, Any, List, Optional
from fastapi import APIRouter, HTTPException, Depends, Request

from app.models.grok_models import Models
from app.core.auth import auth_manager
from app.core.logger import logger
from app.core.model_storage import model_storage_manager
from app.services.providers.registry import provider_registry


router = APIRouter(tags=["模型"])


@router.get("/models")
async def list_models(request: Request, _: Optional[str] = Depends(auth_manager.verify)) -> Dict[str, Any]:
    """
    获取可用模型列表
    
    优先从数据库读取，如果数据库为空则回退到 Provider Registry。
    
    Requirements: 3.6, 3.7
    """
    try:
        logger.debug("[Models] 请求模型列表")

        timestamp = int(time.time())
        # 1. 尝试从数据库读取所有启用的模型
        db_models_map: Dict[str, Dict[str, Any]] = {}
        try:
            db_models = await model_storage_manager.get_all_models(enabled_only=True)
            for model in db_models:
                db_models_map[model.id] = {
                    "id": model.id,
                    "object": "model",
                    "created": timestamp,
                    "owned_by": model.provider,
                    "provider": model.provider,
                    "provider_display": model.display_name.split()[0] if model.display_name else model.provider,
                    "name": model.display_name or model.name,
                    "capabilities": model.capabilities,
                    "max_tokens": model.max_tokens,
                    "context_window": model.context_window,
                    "is_default": model.is_default,
                }
            logger.debug(f"[Models] 从数据库读取到 {len(db_models_map)} 个模型")
        except Exception as e:
            logger.warning(f"[Models] 从数据库读取失败: {e}")

        # 2. 从 Provider Registry 获取所有启用的 Provider 的模型
        registry_models_map: Dict[str, Dict[str, Any]] = {}
        enabled_providers = provider_registry.list_enabled_providers()
        
        for provider in enabled_providers:
            for model in provider.supported_models:
                model_id = provider.get_full_model_id(model.id)
                registry_models_map[model_id] = {
                    "id": model_id,
                    "object": "model",
                    "created": timestamp,
                    "owned_by": provider.name,
                    "provider": provider.name,
                    "provider_display": provider.display_name,
                    "name": model.name,
                    "capabilities": [c.value for c in model.capabilities],
                    "max_tokens": model.max_tokens,
                    "context_window": model.context_window,
                    "is_default": model.is_default,
                }
        logger.debug(f"[Models] 从 Provider Registry 读取到 {len(registry_models_map)} 个模型")

        # 3. 合并模型列表
        # 规则：如果 DB 中有，以 DB 为准（可能已被用户手动禁用或修改）；如果 DB 中没有，使用 Registry 中的
        
        # 首先添加所有来自 Registry 的模型
        final_models = registry_models_map.copy()
        
        # 然后使用 DB 模型覆盖或补充
        # 注意：如果 DB 模型已禁用，它不会在 get_all_models(enabled_only=True) 中出现
        # 所以最终合并结果将只包含数据库中启用的模型 + 注册表中不在 DB 中的所有模型
        for mid, mdata in db_models_map.items():
            final_models[mid] = mdata

        model_data = list(final_models.values())
        
        if not model_data:
            # 最终回退：旧的 Grok 模型列表
            for model in Models:
                model_id = model.value
                config = Models.get_model_info(model_id)
                
                model_info = {
                    "id": model_id,
                    "object": "model", 
                    "created": timestamp,
                    "owned_by": "x-ai",
                    "provider": "grok",
                    "provider_display": "Grok (xAI)",
                    "name": config.get("display_name", model_id),
                    "capabilities": ["chat", "streaming"],
                    "max_tokens": config.get("default_max_output_tokens", 8192),
                    "context_window": config.get("supported_max_output_tokens", 131072),
                    "is_default": False,
                }
                model_data.append(model_info)
            
            logger.debug(f"[Models] 从硬编码返回 {len(model_data)} 个模型")
        
        return {"object": "list", "data": model_data}
        
    except Exception as e:
        logger.error(f"[Models] 获取列表失败: {e}")
        raise HTTPException(
            status_code=500,
            detail={
                "error": {
                    "message": f"Failed to retrieve models: {e}",
                    "type": "internal_error",
                    "code": "model_list_error"
                }
            }
        )


@router.get("/models/{model_id}")
async def get_model(model_id: str, request: Request, _: Optional[str] = Depends(auth_manager.verify)) -> Dict[str, Any]:
    """
    获取特定模型信息
    
    支持两种格式:
    - provider/model 格式 (如 "grok/grok-3")
    - 纯模型名格式 (如 "grok-3")
    
    Requirements: 3.6, 3.7
    """
    try:
        logger.debug(f"[Models] 请求模型: {model_id}")
        
        timestamp = int(time.time())
        
        # 优先从数据库查找
        try:
            # 尝试直接查找
            db_model = await model_storage_manager.get_model(model_id)
            
            # 如果没找到且没有 provider 前缀，尝试添加 grok/ 前缀
            if not db_model and "/" not in model_id:
                db_model = await model_storage_manager.get_model(f"grok/{model_id}")
            
            if db_model and db_model.is_enabled:
                return {
                    "id": db_model.id,
                    "object": "model",
                    "created": timestamp,
                    "owned_by": db_model.provider,
                    "provider": db_model.provider,
                    "provider_display": db_model.display_name.split()[0] if db_model.display_name else db_model.provider,
                    "name": db_model.display_name or db_model.name,
                    "capabilities": db_model.capabilities,
                    "max_tokens": db_model.max_tokens,
                    "context_window": db_model.context_window,
                    "is_default": db_model.is_default,
                }
        except Exception as e:
            logger.warning(f"[Models] 从数据库查找失败: {e}")
        
        # 回退：从 Provider Registry 获取
        enabled_providers = provider_registry.list_enabled_providers()
        
        if enabled_providers:
            if "/" in model_id:
                provider_name, model_name = model_id.split("/", 1)
                provider = provider_registry.get_provider(provider_name)
                
                if provider and provider.is_enabled():
                    model_info_obj = provider.get_model_info(model_name)
                    if model_info_obj:
                        return {
                            "id": provider.get_full_model_id(model_info_obj.id),
                            "object": "model",
                            "created": timestamp,
                            "owned_by": provider.name,
                            "provider": provider.name,
                            "provider_display": provider.display_name,
                            "name": model_info_obj.name,
                            "capabilities": [c.value for c in model_info_obj.capabilities],
                            "max_tokens": model_info_obj.max_tokens,
                            "context_window": model_info_obj.context_window,
                            "is_default": model_info_obj.is_default,
                        }
            else:
                for provider in enabled_providers:
                    model_info_obj = provider.get_model_info(model_id)
                    if model_info_obj:
                        return {
                            "id": provider.get_full_model_id(model_info_obj.id),
                            "object": "model",
                            "created": timestamp,
                            "owned_by": provider.name,
                            "provider": provider.name,
                            "provider_display": provider.display_name,
                            "name": model_info_obj.name,
                            "capabilities": [c.value for c in model_info_obj.capabilities],
                            "max_tokens": model_info_obj.max_tokens,
                            "context_window": model_info_obj.context_window,
                            "is_default": model_info_obj.is_default,
                        }
        
        # 最终回退：旧的 Grok 模型验证
        pure_model_id = model_id.split("/")[-1] if "/" in model_id else model_id
        
        if Models.is_valid_model(pure_model_id):
            config = Models.get_model_info(pure_model_id)
            
            return {
                "id": pure_model_id,
                "object": "model",
                "created": timestamp,
                "owned_by": "x-ai",
                "provider": "grok",
                "provider_display": "Grok (xAI)",
                "name": config.get("display_name", pure_model_id),
                "capabilities": ["chat", "streaming"],
                "max_tokens": config.get("default_max_output_tokens", 8192),
                "context_window": config.get("supported_max_output_tokens", 131072),
                "is_default": False,
            }
        
        # 模型不存在
        logger.warning(f"[Models] 模型不存在: {model_id}")
        
        raise HTTPException(
            status_code=404,
            detail={
                "error": {
                    "message": f"Model '{model_id}' not found",
                    "type": "invalid_request_error", 
                    "code": "model_not_found",
                }
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Models] 获取模型失败: {e}")
        raise HTTPException(
            status_code=500,
            detail={
                "error": {
                    "message": f"Failed to retrieve model: {e}",
                    "type": "internal_error",
                    "code": "model_retrieve_error"
                }
            }
        )
