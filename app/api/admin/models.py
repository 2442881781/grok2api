"""模型管理接口 - CRUD 操作"""

import time
from typing import Dict, Any, List, Optional
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel

from app.core.logger import logger
from app.api.admin.manage import verify_admin_session
from app.core.model_storage import model_storage_manager, ModelRecord
from app.services.model_features import feature_registry, ModelFeatureConfig


router = APIRouter(tags=["模型管理"])


class AddModelRequest(BaseModel):
    """添加模型请求"""
    id: str                          # provider/model-name
    provider: str
    name: str
    display_name: Optional[str] = None
    capabilities: List[str] = ["chat", "streaming"]
    max_tokens: int = 8192
    context_window: int = 131072
    is_default: bool = False
    is_enabled: bool = True
    config: Dict[str, Any] = {}


class UpdateModelRequest(BaseModel):
    """更新模型请求"""
    display_name: Optional[str] = None
    capabilities: Optional[List[str]] = None
    max_tokens: Optional[int] = None
    context_window: Optional[int] = None
    is_default: Optional[bool] = None
    is_enabled: Optional[bool] = None
    config: Optional[Dict[str, Any]] = None


@router.get("/api/models")
async def list_models(
    provider: Optional[str] = None,
    enabled_only: bool = False,
    _: bool = Depends(verify_admin_session)
) -> Dict[str, Any]:
    """获取模型列表（管理接口）- 合并数据库和 Provider Registry 的模型"""
    try:
        logger.debug(f"[Models Admin] 获取模型列表 provider={provider} enabled_only={enabled_only}")
        
        # 1. 从数据库获取模型
        db_models = await model_storage_manager.get_all_models(provider, enabled_only=False)
        db_models_map = {m.id: m.to_dict() for m in db_models}
        
        # 2. 从 Provider Registry 获取模型
        from app.services.providers import provider_registry
        registry_models = []
        
        for prov in provider_registry.list_providers():
            if prov.is_enabled():
                # 如果指定了 provider 过滤，只获取该 provider 的模型
                if provider and provider != 'all' and prov.name != provider:
                    continue
                registry_models.extend(prov.list_models())
        
        # 3. 合并：数据库优先，Registry 补充
        merged = {}
        
        # 先添加 Registry 模型
        for m in registry_models:
            model_id = m.get('id', '')
            merged[model_id] = {
                'id': model_id,
                'provider': m.get('provider', ''),
                'name': m.get('name', model_id),
                'display_name': m.get('name', model_id),
                'capabilities': m.get('capabilities', ['chat', 'streaming']),
                'max_tokens': m.get('max_tokens', 8192),
                'context_window': m.get('context_window', 131072),
                'is_default': m.get('is_default', False),
                'is_enabled': True,
                'config': {},
            }
        
        # 再用数据库模型覆盖（数据库配置优先）
        for model_id, m in db_models_map.items():
            merged[model_id] = m
        
        # 4. 过滤
        result = list(merged.values())
        
        if enabled_only:
            result = [m for m in result if m.get('is_enabled', True)]
        
        if provider and provider != 'all':
            result = [m for m in result if m.get('provider') == provider]
        
        logger.debug(f"[Models Admin] 返回 {len(result)} 个模型 (DB: {len(db_models_map)}, Registry: {len(registry_models)})")
        return {"success": True, "data": result, "total": len(result)}
        
    except Exception as e:
        logger.error(f"[Models Admin] 获取列表失败: {e}")
        raise HTTPException(status_code=500, detail={"error": f"获取失败: {e}", "code": "MODELS_LIST_ERROR"})


@router.get("/api/models/{model_id:path}")
async def get_model(model_id: str, _: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """获取单个模型详情"""
    try:
        logger.debug(f"[Models Admin] 获取模型: {model_id}")
        
        model = await model_storage_manager.get_model(model_id)
        if not model:
            raise HTTPException(status_code=404, detail={"error": f"模型不存在: {model_id}", "code": "MODEL_NOT_FOUND"})
        
        return {"success": True, "data": model.to_dict()}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Models Admin] 获取模型失败: {e}")
        raise HTTPException(status_code=500, detail={"error": f"获取失败: {e}", "code": "MODEL_GET_ERROR"})


@router.post("/api/models")
async def add_model(request: AddModelRequest, _: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """添加模型"""
    try:
        logger.debug(f"[Models Admin] 添加模型: {request.id}")
        
        now = int(time.time() * 1000)
        record = ModelRecord(
            id=request.id,
            provider=request.provider,
            name=request.name,
            display_name=request.display_name or request.name,
            capabilities=request.capabilities,
            max_tokens=request.max_tokens,
            context_window=request.context_window,
            is_default=request.is_default,
            is_enabled=request.is_enabled,
            config=request.config,
            created_at=now,
            updated_at=now
        )
        
        success = await model_storage_manager.add_model(record)
        if not success:
            raise HTTPException(status_code=500, detail={"error": "添加失败", "code": "MODEL_ADD_ERROR"})
        
        logger.info(f"[Models Admin] 模型已添加: {request.id}")
        return {"success": True, "message": f"模型 {request.id} 已添加"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Models Admin] 添加模型失败: {e}")
        raise HTTPException(status_code=500, detail={"error": f"添加失败: {e}", "code": "MODEL_ADD_ERROR"})


@router.put("/api/models/{model_id:path}")
async def update_model(model_id: str, request: UpdateModelRequest, _: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """更新模型"""
    try:
        logger.debug(f"[Models Admin] 更新模型: {model_id}")
        
        # 构建更新字典
        updates = {}
        if request.display_name is not None:
            updates["display_name"] = request.display_name
        if request.capabilities is not None:
            updates["capabilities"] = request.capabilities
        if request.max_tokens is not None:
            updates["max_tokens"] = request.max_tokens
        if request.context_window is not None:
            updates["context_window"] = request.context_window
        if request.is_default is not None:
            updates["is_default"] = request.is_default
        if request.is_enabled is not None:
            updates["is_enabled"] = request.is_enabled
        if request.config is not None:
            updates["config"] = request.config
        
        if not updates:
            return {"success": True, "message": "无需更新"}
        
        success = await model_storage_manager.update_model(model_id, updates)
        if not success:
            raise HTTPException(status_code=404, detail={"error": f"模型不存在: {model_id}", "code": "MODEL_NOT_FOUND"})
        
        logger.info(f"[Models Admin] 模型已更新: {model_id}")
        return {"success": True, "message": f"模型 {model_id} 已更新"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Models Admin] 更新模型失败: {e}")
        raise HTTPException(status_code=500, detail={"error": f"更新失败: {e}", "code": "MODEL_UPDATE_ERROR"})


@router.delete("/api/models/{model_id:path}")
async def delete_model(model_id: str, _: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """删除模型"""
    try:
        logger.debug(f"[Models Admin] 删除模型: {model_id}")
        
        success = await model_storage_manager.delete_model(model_id)
        if not success:
            raise HTTPException(status_code=404, detail={"error": f"模型不存在: {model_id}", "code": "MODEL_NOT_FOUND"})
        
        logger.info(f"[Models Admin] 模型已删除: {model_id}")
        return {"success": True, "message": f"模型 {model_id} 已删除"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Models Admin] 删除模型失败: {e}")
        raise HTTPException(status_code=500, detail={"error": f"删除失败: {e}", "code": "MODEL_DELETE_ERROR"})


@router.post("/api/models/{model_id:path}/enable")
async def enable_model(model_id: str, _: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """启用模型"""
    try:
        logger.debug(f"[Models Admin] 启用模型: {model_id}")
        
        success = await model_storage_manager.set_model_enabled(model_id, True)
        if not success:
            raise HTTPException(status_code=404, detail={"error": f"模型不存在: {model_id}", "code": "MODEL_NOT_FOUND"})
        
        logger.info(f"[Models Admin] 模型已启用: {model_id}")
        return {"success": True, "message": f"模型 {model_id} 已启用"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Models Admin] 启用模型失败: {e}")
        raise HTTPException(status_code=500, detail={"error": f"启用失败: {e}", "code": "MODEL_ENABLE_ERROR"})


@router.post("/api/models/{model_id:path}/disable")
async def disable_model(model_id: str, _: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """禁用模型"""
    try:
        logger.debug(f"[Models Admin] 禁用模型: {model_id}")
        
        success = await model_storage_manager.set_model_enabled(model_id, False)
        if not success:
            raise HTTPException(status_code=404, detail={"error": f"模型不存在: {model_id}", "code": "MODEL_NOT_FOUND"})
        
        logger.info(f"[Models Admin] 模型已禁用: {model_id}")
        return {"success": True, "message": f"模型 {model_id} 已禁用"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Models Admin] 禁用模型失败: {e}")
        raise HTTPException(status_code=500, detail={"error": f"禁用失败: {e}", "code": "MODEL_DISABLE_ERROR"})


class UpdateModelFeaturesRequest(BaseModel):
    """更新模型功能配置请求"""
    tool_mode: Optional[str] = None  # none, google_search, code_execution
    thinking_level: Optional[str] = None
    media_resolution: Optional[str] = None
    # 分类别安全设置
    safety_hate_speech: Optional[str] = None
    safety_dangerous_content: Optional[str] = None
    safety_harassment: Optional[str] = None
    safety_sexually_explicit: Optional[str] = None
    safety_block_method: Optional[str] = None
    # 其他
    context_caching_enabled: Optional[bool] = None


@router.get("/api/model-features/{model_id:path}/schema")
async def get_model_feature_schema(model_id: str, _: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """
    获取模型可配置功能的 Schema
    
    用于前端动态渲染配置表单
    """
    try:
        logger.debug(f"[Models Admin] 获取模型功能 Schema: {model_id}")
        
        # 解析 provider 和 model
        if "/" in model_id:
            provider, model = model_id.split("/", 1)
        else:
            provider = "unknown"
            model = model_id
        
        # 检查是否有可配置功能
        has_features = feature_registry.has_configurable_features(provider, model)
        if not has_features:
            return {
                "success": True,
                "data": {
                    "has_features": False,
                    "supported_features": [],
                    "schema": {}
                }
            }
        
        # 获取功能 Schema
        schema = feature_registry.get_feature_schema(provider, model)
        supported = feature_registry.get_supported_features(provider, model)
        
        return {
            "success": True,
            "data": {
                "has_features": True,
                "supported_features": supported,
                "schema": schema
            }
        }
        
    except Exception as e:
        logger.error(f"[Models Admin] 获取功能 Schema 失败: {e}")
        raise HTTPException(status_code=500, detail={"error": f"获取失败: {e}", "code": "FEATURE_SCHEMA_ERROR"})


@router.get("/api/model-features/{model_id:path}")
async def get_model_features(model_id: str, _: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """获取模型当前的功能配置"""
    try:
        logger.debug(f"[Models Admin] 获取模型功能配置: {model_id}")
        
        model = await model_storage_manager.get_model(model_id)
        if not model:
            # 模型不在数据库中，返回默认配置
            return {
                "success": True,
                "data": ModelFeatureConfig().to_dict()
            }
        
        # 从 model.config 中提取功能配置
        feature_config = ModelFeatureConfig.from_dict(model.config.get("features", {}))
        
        return {
            "success": True,
            "data": feature_config.to_dict()
        }
        
    except Exception as e:
        logger.error(f"[Models Admin] 获取功能配置失败: {e}")
        raise HTTPException(status_code=500, detail={"error": f"获取失败: {e}", "code": "FEATURE_GET_ERROR"})


@router.put("/api/model-features/{model_id:path}")
async def update_model_features(
    model_id: str,
    request: UpdateModelFeaturesRequest,
    _: bool = Depends(verify_admin_session)
) -> Dict[str, Any]:
    """更新模型功能配置"""
    try:
        logger.debug(f"[Models Admin] 更新模型功能配置: {model_id}")
        
        # 获取当前模型
        model = await model_storage_manager.get_model(model_id)
        
        if not model:
            # 模型不存在于数据库，需要先创建
            # 解析 provider
            if "/" in model_id:
                provider, model_name = model_id.split("/", 1)
            else:
                provider = "unknown"
                model_name = model_id
            
            # 创建新模型记录
            now = int(time.time() * 1000)
            model = ModelRecord(
                id=model_id,
                provider=provider,
                name=model_name,
                display_name=model_name,
                capabilities=["chat", "streaming"],
                config={},
                created_at=now,
                updated_at=now
            )
        
        # 更新功能配置
        current_config = model.config or {}
        current_features = current_config.get("features", {})
        
        # 合并更新
        updates = request.model_dump(exclude_none=True)
        current_features.update(updates)
        current_config["features"] = current_features
        
        # 保存到数据库
        success = await model_storage_manager.update_model(model_id, {"config": current_config})
        
        if not success:
            # 尝试添加新模型
            model.config = current_config
            success = await model_storage_manager.add_model(model)
        
        if success:
            logger.info(f"[Models Admin] 模型功能配置已更新: {model_id}")
            return {"success": True, "message": f"模型 {model_id} 功能配置已更新"}
        else:
            raise HTTPException(status_code=500, detail={"error": "更新失败", "code": "FEATURE_UPDATE_ERROR"})
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Models Admin] 更新功能配置失败: {e}")
        raise HTTPException(status_code=500, detail={"error": f"更新失败: {e}", "code": "FEATURE_UPDATE_ERROR"})
