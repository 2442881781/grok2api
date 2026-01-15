"""Vertex Gemini Native API Routes

专门用于 Vertex Gemini 的原生 API 端点，支持上下文缓存等功能。
"""

import json
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from typing import Optional, List, Dict, Any

from app.core.logger import logger
from app.core.auth import auth_manager
from app.models.apikey_models import ApiKey

router = APIRouter(prefix="/vertex-gemini/v1beta", tags=["Vertex Gemini Native"])


def _get_allowed_credentials(request: Request) -> Optional[List[str]]:
    """Get allowed credentials for the current user."""
    user = getattr(request.state, "current_user", None)
    if isinstance(user, ApiKey):
        return user.allowed_credentials
    return None


def _normalize_model_name(model: str) -> str:
    """
    标准化模型名称。
    如果模型名包含 vertex-gemini/ 前缀，则去掉它。
    
    Args:
        model: 模型名称，如 "vertex-gemini/gemini-2.5-flash" 或 "gemini-2.5-flash"
    
    Returns:
        标准化后的模型名，如 "gemini-2.5-flash"
    """
    if model.startswith("vertex-gemini/"):
        return model[len("vertex-gemini/"):]
    return model


def _convert_gemini_tools_to_openai(gemini_tools: List[Dict]) -> List[Dict]:
    """
    将 Gemini Native 格式的 tools 转换为 OpenAI 格式

    Gemini 格式:
    [{"functionDeclarations": [{"name": "...", "description": "...", "parameters": {...}}]}]

    OpenAI 格式:
    [{"type": "function", "function": {"name": "...", "description": "...", "parameters": {...}}}]
    """
    openai_tools = []

    for tool in gemini_tools:
        # 处理 functionDeclarations
        func_declarations = tool.get("functionDeclarations", [])
        for func in func_declarations:
            openai_tools.append({
                "type": "function",
                "function": {
                    "name": func.get("name", ""),
                    "description": func.get("description", ""),
                    "parameters": func.get("parameters", {})
                }
            })

        # 处理 codeExecution (代码执行工具)
        if "codeExecution" in tool:
            # 这个由 provider 内部处理，不需要转换
            pass

        # 处理 googleSearch (Google 搜索工具)
        if "googleSearch" in tool:
            # 这个由 provider 内部处理，不需要转换
            pass

    return openai_tools


def _convert_gemini_tool_config_to_openai(tool_config: Dict) -> Any:
    """
    将 Gemini Native 格式的 toolConfig 转换为 OpenAI tool_choice

    Gemini 格式:
    {"functionCallingConfig": {"mode": "AUTO|ANY|NONE", "allowedFunctionNames": [...]}}

    OpenAI 格式:
    - "auto" / "none" / "required"
    - {"type": "function", "function": {"name": "xxx"}}
    """
    func_config = tool_config.get("functionCallingConfig", {})
    mode = func_config.get("mode", "AUTO").upper()
    allowed_names = func_config.get("allowedFunctionNames", [])

    if mode == "NONE":
        return "none"
    elif mode == "AUTO":
        return "auto"
    elif mode == "ANY":
        # 如果指定了函数名，使用第一个
        if allowed_names and len(allowed_names) == 1:
            return {"type": "function", "function": {"name": allowed_names[0]}}
        return "required"

    return "auto"


async def _handle_vertex_generate(
    model: str,
    payload: Dict[str, Any],
    stream: bool = False,
    allowed_credentials: Optional[List[str]] = None
):
    """
    Handle Vertex Gemini Native format requests.
    Uses VertexGeminiProvider to make the actual API call.

    Supports:
    - Text generation (chat completion)
    - Context caching (via cache_name or use_cache)
    - Image generation (when responseModalities includes 'Image')
    - Function Calling (tools with functionDeclarations)
    - Structured Output / JSON Mode (responseMimeType + responseSchema)
    """
    from app.services.providers import provider_registry
    import base64

    try:
        # 获取 VertexGeminiProvider
        vertex_provider = provider_registry.get_provider("vertex-gemini")
        if not vertex_provider:
            return JSONResponse(
                status_code=500,
                content={"error": {"code": 500, "message": "VertexGeminiProvider not registered", "status": "INTERNAL_ERROR"}}
            )

        # 检查是否是图片生成请求
        gen_config = payload.get("generationConfig", {})
        response_modalities = gen_config.get("responseModalities", [])
        is_image_generation = "Image" in response_modalities or "IMAGE" in response_modalities

        # 如果是图片生成模式
        if is_image_generation:
            return await _handle_vertex_image_generate(
                model=model,
                payload=payload,
                vertex_provider=vertex_provider,
                allowed_credentials=allowed_credentials
            )

        # 转换 Gemini Native 格式为 OpenAI 格式
        contents = payload.get("contents", [])
        messages = []

        for content in contents:
            role = content.get("role", "user")
            parts = content.get("parts", [])

            # 转换 role
            if role == "model":
                role = "assistant"

            # 提取文本内容和函数调用响应
            text_parts = []
            tool_calls = []
            tool_call_id_counter = 0

            for part in parts:
                if "text" in part:
                    text_parts.append(part["text"])
                # 处理函数调用 (model 的响应)
                elif "functionCall" in part:
                    fc = part["functionCall"]
                    tool_calls.append({
                        "id": f"call_{tool_call_id_counter}",
                        "type": "function",
                        "function": {
                            "name": fc.get("name", ""),
                            "arguments": json.dumps(fc.get("args", {}))
                        }
                    })
                    tool_call_id_counter += 1
                # 处理函数响应 (user 提供的函数结果)
                elif "functionResponse" in part:
                    fr = part["functionResponse"]
                    # OpenAI 格式需要单独的 tool 角色消息
                    messages.append({
                        "role": "tool",
                        "tool_call_id": f"call_{fr.get('name', '')}",
                        "content": json.dumps(fr.get("response", {}))
                    })
                    continue  # 不添加到当前消息

            # 构建消息
            if text_parts or tool_calls:
                msg = {"role": role}
                if text_parts:
                    msg["content"] = "\n".join(text_parts)
                if tool_calls:
                    msg["tool_calls"] = tool_calls
                    if "content" not in msg:
                        msg["content"] = None
                messages.append(msg)

        # 提取 system instruction
        system_instruction = payload.get("systemInstruction", {})
        if system_instruction:
            sys_parts = system_instruction.get("parts", [])
            for part in sys_parts:
                if "text" in part:
                    messages.insert(0, {"role": "system", "content": part["text"]})

        # 构建 OpenAI 格式请求
        openai_request = {
            "model": model,
            "messages": messages,
            "stream": stream,
        }

        # 传递生成配置
        if gen_config.get("maxOutputTokens"):
            openai_request["max_tokens"] = gen_config["maxOutputTokens"]
        if gen_config.get("temperature") is not None:
            openai_request["temperature"] = gen_config["temperature"]
        if gen_config.get("topP") is not None:
            openai_request["top_p"] = gen_config["topP"]
        if gen_config.get("stopSequences"):
            openai_request["stop"] = gen_config["stopSequences"]

        # 处理 JSON Schema / Structured Output
        response_mime_type = gen_config.get("responseMimeType")
        response_schema = gen_config.get("responseSchema")

        if response_mime_type == "application/json":
            # OpenAI 使用 response_format
            if response_schema:
                openai_request["response_format"] = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "response",
                        "schema": response_schema
                    }
                }
            else:
                openai_request["response_format"] = {"type": "json_object"}
            logger.info(f"[VertexGeminiAPI] JSON mode enabled: {openai_request.get('response_format')}")

        # 处理 Function Calling / Tools
        gemini_tools = payload.get("tools", [])
        if gemini_tools:
            openai_tools = _convert_gemini_tools_to_openai(gemini_tools)
            if openai_tools:
                openai_request["tools"] = openai_tools
                logger.info(f"[VertexGeminiAPI] Function calling enabled with {len(openai_tools)} functions")

        # 处理 toolConfig
        tool_config = payload.get("toolConfig")
        if tool_config:
            tool_choice = _convert_gemini_tool_config_to_openai(tool_config)
            openai_request["tool_choice"] = tool_choice
            logger.info(f"[VertexGeminiAPI] Tool choice: {tool_choice}")

        # 传递上下文缓存参数
        if "cache_name" in payload:
            openai_request["cache_name"] = payload["cache_name"]
        if "use_cache" in payload:
            openai_request["use_cache"] = payload["use_cache"]

        # 调用 VertexGeminiProvider
        result = await vertex_provider.chat_completion(
            openai_request,
            stream=stream,
            allowed_credentials=allowed_credentials
        )
        
        if stream:
            # 流式响应 - 转换为 Gemini Native 格式
            full_content = []
            tool_calls_buffer = {}  # 缓存工具调用 {index: {id, name, arguments}}

            async def transform_stream():
                nonlocal tool_calls_buffer
                async for chunk in result:
                    # OpenAI SSE 格式转换为 Gemini Native 格式
                    if chunk.startswith("data: "):
                        data = chunk[6:]
                        if data.strip() == "[DONE]":
                            # 如果有完整的工具调用，输出
                            for idx in sorted(tool_calls_buffer.keys()):
                                tc = tool_calls_buffer[idx]
                                if tc.get("name") and tc.get("arguments"):
                                    try:
                                        args = json.loads(tc["arguments"])
                                    except:
                                        args = {}
                                    gemini_chunk = {
                                        "candidates": [{
                                            "content": {
                                                "parts": [{
                                                    "functionCall": {
                                                        "name": tc["name"],
                                                        "args": args
                                                    }
                                                }],
                                                "role": "model"
                                            }
                                        }]
                                    }
                                    yield json.dumps(gemini_chunk) + "\n"
                            continue
                        try:
                            openai_chunk = json.loads(data)
                            choice = openai_chunk.get("choices", [{}])[0]
                            delta = choice.get("delta", {})

                            # 处理文本内容
                            content = delta.get("content", "")
                            if content:
                                full_content.append(content)
                                gemini_chunk = {
                                    "candidates": [{
                                        "content": {
                                            "parts": [{"text": content}],
                                            "role": "model"
                                        }
                                    }]
                                }
                                yield json.dumps(gemini_chunk) + "\n"

                            # 处理工具调用（流式累积）
                            tool_calls = delta.get("tool_calls", [])
                            for tc in tool_calls:
                                idx = tc.get("index", 0)
                                if idx not in tool_calls_buffer:
                                    tool_calls_buffer[idx] = {"id": "", "name": "", "arguments": ""}
                                if tc.get("id"):
                                    tool_calls_buffer[idx]["id"] = tc["id"]
                                func = tc.get("function", {})
                                if func.get("name"):
                                    tool_calls_buffer[idx]["name"] = func["name"]
                                if func.get("arguments"):
                                    tool_calls_buffer[idx]["arguments"] += func["arguments"]

                        except Exception as e:
                            logger.warning(f"[VertexGeminiAPI] Stream parse error: {e}")

            return StreamingResponse(
                transform_stream(),
                media_type="application/json"
            )
        else:
            # 非流式响应 - 转换为 Gemini Native 格式
            message = result.get("choices", [{}])[0].get("message", {})
            content = message.get("content", "")
            tool_calls = message.get("tool_calls", [])
            finish_reason = result.get("choices", [{}])[0].get("finish_reason", "stop")

            # 构建 parts
            parts = []
            if content:
                parts.append({"text": content})

            # 转换工具调用为 Gemini 格式
            for tc in tool_calls:
                if tc.get("type") == "function":
                    func = tc.get("function", {})
                    try:
                        args = json.loads(func.get("arguments", "{}"))
                    except:
                        args = {}
                    parts.append({
                        "functionCall": {
                            "name": func.get("name", ""),
                            "args": args
                        }
                    })

            # 映射 finish_reason
            gemini_finish_reason = "STOP"
            if finish_reason == "tool_calls":
                gemini_finish_reason = "STOP"  # Gemini 不区分，都是 STOP
            elif finish_reason == "length":
                gemini_finish_reason = "MAX_TOKENS"
            elif finish_reason == "content_filter":
                gemini_finish_reason = "SAFETY"

            gemini_response = {
                "candidates": [{
                    "content": {
                        "parts": parts if parts else [{"text": ""}],
                        "role": "model"
                    },
                    "finishReason": gemini_finish_reason,
                }],
                "usageMetadata": {
                    "promptTokenCount": result.get("usage", {}).get("prompt_tokens", 0),
                    "candidatesTokenCount": result.get("usage", {}).get("completion_tokens", 0),
                    "totalTokenCount": result.get("usage", {}).get("total_tokens", 0),
                }
            }
            # 记录 AI 响应
            if content:
                logger.info(f"[AI Response] model=vertex-gemini/{model}\n{content}")
            if tool_calls:
                logger.info(f"[AI Response] model=vertex-gemini/{model} function_calls={[tc.get('function', {}).get('name') for tc in tool_calls]}")
            return JSONResponse(content=gemini_response)
            
    except Exception as e:
        logger.error(f"[VertexGeminiAPI] Request failed: {e}")
        return JSONResponse(
            status_code=500,
            content={"error": {"code": 500, "message": str(e), "status": "INTERNAL_ERROR"}}
        )


async def _handle_vertex_image_generate(
    model: str,
    payload: Dict[str, Any],
    vertex_provider,
    allowed_credentials: Optional[List[str]] = None
):
    """
    Handle Vertex AI image generation requests in Gemini Native format.
    
    Uses VertexGeminiProvider.generate_image() to generate images and
    returns the result in Gemini Native format.
    """
    import base64
    import time
    
    try:
        # 提取 prompt 从 contents
        contents = payload.get("contents", [])
        prompt = ""
        for content in contents:
            parts = content.get("parts", [])
            for part in parts:
                if "text" in part:
                    prompt += part["text"] + " "
        prompt = prompt.strip()
        
        if not prompt:
            return JSONResponse(
                status_code=400,
                content={"error": {"code": 400, "message": "No text prompt provided", "status": "INVALID_ARGUMENT"}}
            )
        
        # 提取配置
        gen_config = payload.get("generationConfig", {})
        image_config = gen_config.get("imageConfig", {}) if gen_config else {}
        
        # 解析 aspect_ratio 为 size
        aspect_ratio = image_config.get("aspectRatio", "1:1")
        size_map = {
            "1:1": "1024x1024",
            "16:9": "1792x1024",
            "9:16": "1024x1792",
            "3:2": "1536x1024",
            "2:3": "1024x1536",
            "4:3": "1280x960",
            "3:4": "960x1280",
        }
        size = size_map.get(aspect_ratio, "1024x1024")
        
        # 确定图片质量
        image_size = image_config.get("imageSize", "")
        quality = "hd" if image_size in ["2K", "4K"] else "standard"
        
        # 移除 provider 前缀
        model_name = model.split("/", 1)[1] if "/" in model else model
        
        # 如果模型不是图片生成模型，使用默认的图片生成模型
        if not model_name.endswith("-image") and "image" not in model_name.lower():
            model_name = "gemini-2.5-flash-image"
        
        logger.info(f"[VertexGeminiAPI] Image generation: model={model_name}, prompt={prompt[:50]}...")
        
        # 调用图片生成
        result = await vertex_provider.generate_image(
            prompt=prompt,
            model=model_name,
            n=1,
            size=size,
            quality=quality,
            response_format="b64_json",
            allowed_credentials=allowed_credentials,
        )
        
        # 转换为 Gemini Native 格式响应
        parts = []
        
        for image_data in result.get("data", []):
            b64_data = image_data.get("b64_json", "")
            if b64_data:
                parts.append({
                    "inlineData": {
                        "mimeType": "image/png",
                        "data": b64_data
                    }
                })
            
            # 添加 revised_prompt 作为文本
            revised_prompt = image_data.get("revised_prompt")
            if revised_prompt:
                parts.append({"text": revised_prompt})
        
        gemini_response = {
            "candidates": [{
                "content": {
                    "parts": parts,
                    "role": "model"
                },
                "finishReason": "STOP",
            }],
            "usageMetadata": {
                "promptTokenCount": len(prompt.split()),
                "candidatesTokenCount": 0,
                "totalTokenCount": len(prompt.split()),
            }
        }
        
        logger.info(f"[VertexGeminiAPI] Image generation successful: {len(result.get('data', []))} images")
        return JSONResponse(content=gemini_response)
        
    except Exception as e:
        logger.error(f"[VertexGeminiAPI] Image generation failed: {e}")
        return JSONResponse(
            status_code=500,
            content={"error": {"code": 500, "message": str(e), "status": "INTERNAL_ERROR"}}
        )


@router.post("/models/{model:path}:generateContent")
async def generate_content(
    model: str,
    request: Request,
    _: str = Depends(auth_manager.verify)
):
    """
    Vertex Gemini Native generateContent API.
    
    支持上下文缓存功能：
    - 使用 cache_name 参数指定缓存
    - 使用 use_cache: true 自动选择可用缓存
    
    示例:
    ```json
    {
        "contents": [{"role": "user", "parts": [{"text": "你好"}]}],
        "cache_name": "your-cache-name"  // 或 "use_cache": true
    }
    ```
    """
    try:
        payload = await request.json()
        allowed_credentials = _get_allowed_credentials(request)
        
        # 标准化模型名称（去掉 vertex-gemini/ 前缀，如果有的话）
        normalized_model = _normalize_model_name(model)
        
        return await _handle_vertex_generate(
            model=normalized_model,
            payload=payload,
            stream=False,
            allowed_credentials=allowed_credentials
        )
    except Exception as e:
        logger.error(f"[VertexGeminiAPI] Generate content failed: {e}")
        return JSONResponse(
            status_code=500,
            content={"error": {"code": 500, "message": str(e), "status": "INTERNAL_SERVER_ERROR"}}
        )


@router.post("/models/{model:path}:streamGenerateContent")
async def stream_generate_content(
    model: str,
    request: Request,
    _: str = Depends(auth_manager.verify)
):
    """
    Vertex Gemini Native streamGenerateContent API.
    
    支持上下文缓存功能：
    - 使用 cache_name 参数指定缓存
    - 使用 use_cache: true 自动选择可用缓存
    
    示例:
    ```json
    {
        "contents": [{"role": "user", "parts": [{"text": "你好"}]}],
        "cache_name": "your-cache-name"  // 或 "use_cache": true
    }
    ```
    """
    try:
        payload = await request.json()
        allowed_credentials = _get_allowed_credentials(request)
        
        # 标准化模型名称（去掉 vertex-gemini/ 前缀，如果有的话）
        normalized_model = _normalize_model_name(model)
        
        return await _handle_vertex_generate(
            model=normalized_model,
            payload=payload,
            stream=True,
            allowed_credentials=allowed_credentials
        )
    except Exception as e:
        logger.error(f"[VertexGeminiAPI] Stream generate content failed: {e}")
        return JSONResponse(
            status_code=500,
            content={"error": {"code": 500, "message": str(e), "status": "INTERNAL_SERVER_ERROR"}}
        )


@router.post("/models/{model:path}:embedContent")
async def embed_content(
    model: str,
    request: Request,
    _: str = Depends(auth_manager.verify)
):
    """
    Vertex Gemini Native embedContent API.
    
    注意：目前 VertexGeminiProvider 可能不支持 embedding，
    此端点主要用于保持 API 一致性。
    """
    try:
        payload = await request.json()
        allowed_credentials = _get_allowed_credentials(request)
        
        # 标准化模型名称
        normalized_model = _normalize_model_name(model)
        
        # Vertex AI 目前主要通过 OpenAI 兼容接口提供 embedding
        # 如果需要原生 embedding，可以在这里实现
        return JSONResponse(
            status_code=501,
            content={
                "error": {
                    "code": 501,
                    "message": "Embedding not yet implemented for Vertex Gemini native API. Please use OpenAI compatible endpoint.",
                    "status": "NOT_IMPLEMENTED"
                }
            }
        )
    except Exception as e:
        logger.error(f"[VertexGeminiAPI] Embed content failed: {e}")
        return JSONResponse(
            status_code=500,
            content={"error": {"code": 500, "message": str(e), "status": "INTERNAL_SERVER_ERROR"}}
        )

