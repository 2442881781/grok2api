"""聊天API路由 - OpenAI兼容的聊天接口

Requirements:
- 3.1: 使用 provider/model 命名规范
- 3.2: 模型名称包含 provider 前缀时路由到指定 Provider
- 11.1: 返回标准化错误响应，包含 provider name 和 error details
- 支持指定凭证进行请求
"""

import json
from fastapi import APIRouter, Depends, HTTPException, Request, Header
from typing import Optional, AsyncGenerator
from fastapi.responses import StreamingResponse, JSONResponse

from app.core.auth import auth_manager
from app.core.exception import ProviderException
from app.core.logger import logger
from app.services.providers.router import ModelRouter
from app.models.openai_schema import OpenAIChatRequest


router = APIRouter(prefix="/chat", tags=["聊天"])


async def log_streaming_response(
    stream: AsyncGenerator[str, None],
    model: str
) -> AsyncGenerator[str, None]:
    """
    包装流式响应生成器，记录完整的 AI 响应内容

    Args:
        stream: 原始流式响应生成器
        model: 模型名称

    Yields:
        原始流式响应块
    """
    full_content = []

    async for chunk in stream:
        yield chunk

        # 尝试解析并收集响应内容
        try:
            if chunk.startswith("data: "):
                data_str = chunk[6:].strip()
                if data_str and data_str != "[DONE]":
                    data = json.loads(data_str)
                    if "choices" in data and len(data["choices"]) > 0:
                        choice = data["choices"][0]
                        delta = choice.get("delta", {})
                        content = delta.get("content", "")
                        if content:
                            full_content.append(content)
        except (json.JSONDecodeError, KeyError, IndexError):
            pass

    # 流结束后记录完整响应
    if full_content:
        complete_response = "".join(full_content)
        logger.info(f"[AI Response] model={model}\n{complete_response}")


def log_non_streaming_response(response: dict, model: str) -> None:
    """
    记录非流式 AI 响应内容

    Args:
        response: 完整响应字典
        model: 模型名称
    """
    try:
        if "choices" in response and len(response["choices"]) > 0:
            choice = response["choices"][0]
            message = choice.get("message", {})
            content = message.get("content", "")
            if content:
                logger.info(f"[AI Response] model={model}\n{content}")
    except (KeyError, IndexError, TypeError) as e:
        logger.warning(f"[AI Response] 解析响应失败: {e}")


@router.post("/completions", response_model=None)
async def chat_completions(
    request_body: OpenAIChatRequest, 
    request: Request, 
    _: Optional[str] = Depends(auth_manager.verify),
    x_credential: Optional[str] = Header(None, alias="X-Credential")
):
    """
    创建聊天补全（支持流式和非流式）
    
    支持两种模型ID格式:
    - provider/model 格式 (如 "grok/grok-3", "openai/gpt-4", "gemini/gemini-2.5-flash")
    - 纯模型名格式 (如 "grok-3") - 使用默认 Provider 映射
    
    支持指定凭证:
    - 通过 X-Credential 请求头传递凭证值
    - 如果不传则从凭证池中自动选择
    
    Requirements: 3.1, 3.2, 11.1
    """
    try:
        logger.info(f"[Chat] 收到聊天请求, model={request_body.model}")
        
        # 准备请求数据
        request_data = request_body.model_dump()
        
        # 如果指定了凭证，添加到请求中
        if x_credential:
            request_data["_credential"] = x_credential
            logger.debug(f"[Chat] 使用指定凭证: {x_credential[:10]}...")
        
        # 统一通过 ModelRouter 路由请求到对应的 Provider
        result = await ModelRouter.route_chat_completion(request_data)

        # 流式响应
        if request_body.stream:
            # 包装流式响应以记录 AI 响应内容
            logged_stream = log_streaming_response(result, request_body.model)
            return StreamingResponse(
                content=logged_stream,
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "X-Accel-Buffering": "no"
                }
            )

        # 非流式响应 - 记录 AI 响应内容
        log_non_streaming_response(result, request_body.model)
        return result
        
    except ProviderException as e:
        logger.error(f"[Chat] Provider 错误 [{e.provider}]: {e}")
        return JSONResponse(
            status_code=e.http_status,
            content=e.to_dict()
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
