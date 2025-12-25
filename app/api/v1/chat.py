"""聊天API路由 - OpenAI兼容的聊天接口

Requirements:
- 3.1: 使用 provider/model 命名规范
- 3.2: 模型名称包含 provider 前缀时路由到指定 Provider
- 11.1: 返回标准化错误响应，包含 provider name 和 error details
"""

from fastapi import APIRouter, Depends, HTTPException, Request
from typing import Optional
from fastapi.responses import StreamingResponse, JSONResponse

from app.core.auth import auth_manager
from app.core.exception import GrokApiException, ProviderException
from app.core.logger import logger
from app.services.grok.client import GrokClient
from app.services.providers.router import ModelRouter
from app.services.providers.registry import provider_registry
from app.models.openai_schema import OpenAIChatRequest


router = APIRouter(prefix="/chat", tags=["聊天"])


@router.post("/completions", response_model=None)
async def chat_completions(request_body: OpenAIChatRequest, request: Request, _: Optional[str] = Depends(auth_manager.verify)):
    """
    创建聊天补全（支持流式和非流式）
    
    支持两种模型ID格式:
    - provider/model 格式 (如 "grok/grok-3", "openai/gpt-4")
    - 纯模型名格式 (如 "grok-3") - 使用默认 Provider 映射
    
    Requirements: 3.1, 3.2, 11.1
    """
    try:
        logger.info(f"[Chat] 收到聊天请求, model={request_body.model}")
        
        # 检查是否有启用的 Provider
        enabled_providers = provider_registry.list_enabled_providers()
        
        if enabled_providers:
            # 使用新的多 Provider 架构 - 通过 Model Router 路由请求
            try:
                result = await ModelRouter.route_chat_completion(request_body.model_dump())
                
                # 流式响应
                if request_body.stream:
                    return StreamingResponse(
                        content=result,
                        media_type="text/event-stream",
                        headers={
                            "Cache-Control": "no-cache",
                            "Connection": "keep-alive",
                            "X-Accel-Buffering": "no"
                        }
                    )
                
                # 非流式响应
                return result
                
            except ProviderException as e:
                logger.error(f"[Chat] Provider 错误: {e}")
                return JSONResponse(
                    status_code=e.http_status,
                    content=e.to_dict()
                )
        else:
            # 回退到旧的 Grok 客户端（向后兼容）
            result = await GrokClient.openai_to_grok(request_body.model_dump())
            
            # 流式响应
            if request_body.stream:
                return StreamingResponse(
                    content=result,
                    media_type="text/event-stream",
                    headers={
                        "Cache-Control": "no-cache",
                        "Connection": "keep-alive",
                        "X-Accel-Buffering": "no"
                    }
                )
            
            # 非流式响应
            return result
        
    except ProviderException as e:
        logger.error(f"[Chat] Provider 错误: {e}")
        return JSONResponse(
            status_code=e.http_status,
            content=e.to_dict()
        )
    except GrokApiException as e:
        logger.error(f"[Chat] Grok API错误: {e} - 详情: {e.details}")
        raise HTTPException(
            status_code=500,
            detail={
                "error": {
                    "message": str(e),
                    "type": e.error_code or "grok_api_error",
                    "code": e.error_code or "unknown"
                }
            }
        )
    except Exception as e:
        logger.error(f"[Chat] 处理失败: {e}")
        raise HTTPException(
            status_code=500,
            detail={
                "error": {
                    "message": "服务器内部错误",
                    "type": "internal_error",
                    "code": "internal_server_error"
                }
            }
        )
