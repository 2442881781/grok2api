import json
from fastapi import APIRouter, HTTPException, Depends, Request
from fastapi.responses import Response, JSONResponse, StreamingResponse
from typing import AsyncGenerator

from app.core.logger import logger
from app.services.providers.gemini.native_service import native_gemini_service
from app.core.auth import auth_manager

router = APIRouter(prefix="/gemini/v1beta", tags=["Gemini Native"])


async def log_gemini_streaming_response(
    stream: AsyncGenerator[str, None],
    model: str
) -> AsyncGenerator[str, None]:
    """
    包装 Gemini 流式响应生成器，记录完整的 AI 响应内容
    """
    full_content = []

    async for chunk in stream:
        yield chunk

        # 尝试解析并收集响应内容
        try:
            data = json.loads(chunk.strip())
            candidates = data.get("candidates", [])
            if candidates:
                parts = candidates[0].get("content", {}).get("parts", [])
                for part in parts:
                    text = part.get("text", "")
                    if text:
                        full_content.append(text)
        except (json.JSONDecodeError, KeyError, IndexError):
            pass

    # 流结束后记录完整响应
    if full_content:
        complete_response = "".join(full_content)
        logger.info(f"[AI Response] model={model}\n{complete_response}")


def log_gemini_non_streaming_response(response: dict, model: str) -> None:
    """
    记录 Gemini 非流式 AI 响应内容
    """
    try:
        candidates = response.get("candidates", [])
        if candidates:
            parts = candidates[0].get("content", {}).get("parts", [])
            content_parts = []
            for part in parts:
                text = part.get("text", "")
                if text:
                    content_parts.append(text)
            if content_parts:
                content = "".join(content_parts)
                logger.info(f"[AI Response] model={model}\n{content}")
    except (KeyError, IndexError, TypeError) as e:
        logger.warning(f"[AI Response] 解析 Gemini 响应失败: {e}")

# --- Request Models (Optional, for docs only, not used for validation anymore) ---
# We removed Pydantic models to ensure full transparency/proxying.

from typing import List, Optional, Dict, Any
from app.models.apikey_models import ApiKey

def _get_allowed_credentials(request: Request) -> Optional[List[str]]:
    """Get allowed credentials for the current user."""
    user = getattr(request.state, "current_user", None)
    if isinstance(user, ApiKey):
        return user.allowed_credentials
    return None


async def _handle_vertex_generate(
    model: str, 
    payload: Dict[str, Any], 
    stream: bool = False,
    allowed_credentials: Optional[List[str]] = None
):
    """
    Handle Gemini Native format requests for Vertex AI models.
    Uses VertexGeminiProvider to make the actual API call.
    
    Supports:
    - Text generation (chat completion)
    - Image generation (when responseModalities includes 'Image')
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
            
            # 提取文本内容
            text_parts = []
            for part in parts:
                if "text" in part:
                    text_parts.append(part["text"])
            
            if text_parts:
                messages.append({
                    "role": role,
                    "content": "\n".join(text_parts)
                })
        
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
        
        # 调用 VertexGeminiProvider
        result = await vertex_provider.chat_completion(
            openai_request,
            stream=stream,
            allowed_credentials=allowed_credentials
        )
        
        if stream:
            # 流式响应 - 转换为 Gemini Native 格式
            full_content = []

            async def transform_stream():
                async for chunk in result:
                    # OpenAI SSE 格式转换为 Gemini Native 格式
                    if chunk.startswith("data: "):
                        data = chunk[6:]
                        if data.strip() == "[DONE]":
                            continue
                        try:
                            openai_chunk = json.loads(data)
                            delta = openai_chunk.get("choices", [{}])[0].get("delta", {})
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
                        except:
                            pass

                # 流结束后记录完整响应 (已在 Provider 层记录，此处不再重复)

            return StreamingResponse(
                transform_stream(),
                media_type="application/json"
            )
        else:
            # 非流式响应 - 转换为 Gemini Native 格式
            content = result.get("choices", [{}])[0].get("message", {}).get("content", "")
            gemini_response = {
                "candidates": [{
                    "content": {
                        "parts": [{"text": content}],
                        "role": "model"
                    },
                    "finishReason": "STOP",
                }],
                "usageMetadata": {
                    "promptTokenCount": result.get("usage", {}).get("prompt_tokens", 0),
                    "candidatesTokenCount": result.get("usage", {}).get("completion_tokens", 0),
                    "totalTokenCount": result.get("usage", {}).get("total_tokens", 0),
                }
            }
            # 记录 AI 响应
            if content:
                logger.info(f"[AI Response] model={model}\n{content}")
            return JSONResponse(content=gemini_response)
            
    except Exception as e:
        logger.error(f"[GeminiAPI] Vertex AI proxy failed: {e}")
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
        
        logger.info(f"[GeminiAPI] Image generation: model={model_name}, prompt={prompt[:50]}...")
        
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
        
        logger.info(f"[GeminiAPI] Image generation successful: {len(result.get('data', []))} images")
        return JSONResponse(content=gemini_response)
        
    except Exception as e:
        logger.error(f"[GeminiAPI] Image generation failed: {e}")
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
    Native generateContent Proxy.
    Forwards request body directly to Google Gemini API.
    For vertex-gemini models, uses the VertexGeminiProvider instead.
    """
    try:
        payload = await request.json()
        allowed_credentials = _get_allowed_credentials(request)

        # 检测 Vertex AI 模型
        if model.startswith("vertex-gemini/"):
            return await _handle_vertex_generate(model, payload, stream=False, allowed_credentials=allowed_credentials)

        result = await native_gemini_service.generate_content(
            model=model,
            payload=payload,
            stream=False,
            allowed_credentials=allowed_credentials
        )
        if isinstance(result, (JSONResponse, Response)):
            return result

        # 记录 AI 响应
        log_gemini_non_streaming_response(result, model)
        return JSONResponse(content=result)
    except Exception as e:
        logger.error(f"[GeminiAPI] Proxy failed: {e}")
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
    Native streamGenerateContent Proxy.
    Streams response directly from Google Gemini API.
    For vertex-gemini models, uses the VertexGeminiProvider instead.
    """
    try:
        payload = await request.json()
        allowed_credentials = _get_allowed_credentials(request)
        
        # 检测 Vertex AI 模型
        if model.startswith("vertex-gemini/"):
            return await _handle_vertex_generate(model, payload, stream=True, allowed_credentials=allowed_credentials)
        
        return await native_gemini_service.generate_content(
            model=model,
            payload=payload,
            stream=True,
            allowed_credentials=allowed_credentials
        )
    except Exception as e:
        logger.error(f"[GeminiAPI] Stream Proxy failed: {e}")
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
    try:
        payload = await request.json()
        allowed_credentials = _get_allowed_credentials(request)
        
        result = await native_gemini_service.embed_content(
            model=model, 
            payload=payload,
            allowed_credentials=allowed_credentials
        )
        
        if isinstance(result, (JSONResponse, Response)):
            return result
            
        return JSONResponse(content=result)
    except Exception as e:
        logger.error(f"[GeminiAPI] Embed failed: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})

# ==================== Image Generation ====================
# Image generation is now supported for Vertex AI models!
# When generationConfig.responseModalities includes "Image", the request
# will be routed to VertexGeminiProvider.generate_image() and return
# images in Gemini Native format (inlineData with base64 encoded PNG).
#
# Supported models: vertex-gemini/gemini-2.5-flash-image, vertex-gemini/gemini-3-pro-image-preview
