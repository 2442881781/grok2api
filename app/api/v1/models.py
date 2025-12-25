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
from app.services.providers.registry import provider_registry


router = APIRouter(tags=["模型"])


@router.get("/models")
async def list_models(request: Request, _: Optional[str] = Depends(auth_manager.verify)) -> Dict[str, Any]:
    """
    获取可用模型列表
    
    返回所有启用 Provider 的模型，使用 provider/model 格式。
    每个模型包含 provider、capabilities 和 max_tokens 字段。
    
    Requirements: 3.6, 3.7
    """
    try:
        logger.debug("[Models] 请求模型列表")

        timestamp = int(time.time())
        model_data: List[Dict[str, Any]] = []
        
        # 获取所有启用 Provider 的模型
        enabled_providers = provider_registry.list_enabled_providers()
        
        if enabled_providers:
            # 使用新的多 Provider 架构
            for provider in enabled_providers:
                for model in provider.supported_models:
                    model_info = {
                        "id": provider.get_full_model_id(model.id),  # provider/model 格式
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
                    model_data.append(model_info)
            
            logger.debug(f"[Models] 返回 {len(model_data)} 个模型 (来自 {len(enabled_providers)} 个 Provider)")
        else:
            # 回退到旧的 Grok 模型列表（向后兼容）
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
                    "capabilities": ["chat", "streaming"],  # 默认能力
                    "max_tokens": config.get("default_max_output_tokens", 8192),
                    "context_window": config.get("supported_max_output_tokens", 131072),
                    "is_default": False,
                    # 保留旧字段以兼容
                    "display_name": config.get("display_name", model_id),
                    "description": config.get("description", ""),
                    "raw_model_path": config.get("raw_model_path", f"xai/{model_id}"),
                    "default_temperature": config.get("default_temperature", 1.0),
                    "default_max_output_tokens": config.get("default_max_output_tokens", 8192),
                    "supported_max_output_tokens": config.get("supported_max_output_tokens", 131072),
                    "default_top_p": config.get("default_top_p", 0.95)
                }
                
                model_data.append(model_info)
            
            logger.debug(f"[Models] 返回 {len(model_data)} 个模型 (旧版 Grok 模式)")
        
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
        
        # 尝试从 Provider Registry 获取模型
        enabled_providers = provider_registry.list_enabled_providers()
        
        if enabled_providers:
            # 解析 provider/model 格式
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
                # 无前缀，在所有启用的 Provider 中查找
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
        
        # 回退到旧的 Grok 模型验证（向后兼容）
        # 去掉可能的 provider 前缀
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
                # 保留旧字段以兼容
                "display_name": config.get("display_name", pure_model_id),
                "description": config.get("description", ""),
                "raw_model_path": config.get("raw_model_path", f"xai/{pure_model_id}"),
                "default_temperature": config.get("default_temperature", 1.0),
                "default_max_output_tokens": config.get("default_max_output_tokens", 8192),
                "supported_max_output_tokens": config.get("supported_max_output_tokens", 131072),
                "default_top_p": config.get("default_top_p", 0.95)
            }
        
        # 模型不存在
        logger.warning(f"[Models] 模型不存在: {model_id}")
        
        # 获取可用模型列表
        available_models = []
        for provider in enabled_providers:
            for model in provider.supported_models:
                available_models.append(provider.get_full_model_id(model.id))
        
        raise HTTPException(
            status_code=404,
            detail={
                "error": {
                    "message": f"Model '{model_id}' not found",
                    "type": "invalid_request_error", 
                    "code": "model_not_found",
                    "available_models": available_models[:20] if available_models else None  # 限制数量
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
