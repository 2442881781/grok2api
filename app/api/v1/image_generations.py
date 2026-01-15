"""
图片生成 API - OpenAI 兼容接口
提供 /v1/images/generations 端点

支持的 Provider:
- vertex-gemini: 使用 Gemini 图片生成模型
- grok: 使用 Grok Imagine 模型
"""

from typing import Optional, List
from fastapi import APIRouter, HTTPException, Header, Depends
from pydantic import BaseModel, Field

from app.core.logger import logger
from app.services.providers.registry import provider_registry
from app.services.apikey.service import api_key_service


router = APIRouter()


class ImageGenerationRequest(BaseModel):
    """OpenAI 格式的图片生成请求"""
    prompt: str = Field(..., description="图片描述提示词")
    model: str = Field(default="vertex-gemini/gemini-2.5-flash-image", description="模型名称")
    n: int = Field(default=1, ge=1, le=4, description="生成图片数量")
    size: str = Field(default="1024x1024", description="图片尺寸")
    quality: str = Field(default="standard", description="图片质量 (standard 或 hd)")
    response_format: str = Field(default="b64_json", description="返回格式 (b64_json 或 url)")
    style: Optional[str] = Field(default=None, description="图片风格 (仅部分模型支持)")
    user: Optional[str] = Field(default=None, description="用户标识")


class ImageData(BaseModel):
    """生成的图片数据"""
    b64_json: Optional[str] = None
    url: Optional[str] = None
    revised_prompt: Optional[str] = None


class ImageGenerationResponse(BaseModel):
    """图片生成响应"""
    created: int
    data: List[ImageData]


async def verify_api_key(authorization: Optional[str] = Header(None)) -> dict:
    """
    验证 API Key 并返回允许的凭证信息
    
    Returns:
        dict: 包含 api_key 和 allowed_credentials
    """
    if not authorization:
        raise HTTPException(status_code=401, detail="Missing Authorization header")
    
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Invalid Authorization header format")
    
    api_key = authorization[7:]
    
    # 验证 API Key
    key_info = await api_key_service.validate_key(api_key)
    if not key_info:
        raise HTTPException(status_code=401, detail="Invalid API key")
    
    return {
        "api_key": api_key,
        "allowed_credentials": key_info.allowed_credentials,
        "allowed_providers": key_info.allowed_providers,
        "key_name": key_info.name,
    }


@router.post("/v1/images/generations", response_model=ImageGenerationResponse)
async def create_image(
    request: ImageGenerationRequest,
    auth_info: dict = Depends(verify_api_key)
):
    """
    生成图片 - OpenAI 兼容接口
    
    支持的模型:
    - vertex-gemini/gemini-2.5-flash-image (推荐)
    - vertex-gemini/gemini-3-pro-image-preview (高质量)
    - grok/grok-imagine-0.9
    
    示例请求:
    ```json
    {
        "prompt": "一只可爱的猫咪在草地上玩耍",
        "model": "vertex-gemini/gemini-2.5-flash-image",
        "size": "1024x1024",
        "quality": "standard"
    }
    ```
    """
    model = request.model
    
    # 解析 provider 和 model
    if "/" in model:
        provider_name, model_name = model.split("/", 1)
    else:
        # 默认使用 vertex-gemini
        provider_name = "vertex-gemini"
        model_name = model
    
    # 检查 provider 是否在允许列表中
    allowed_providers = auth_info.get("allowed_providers")
    if allowed_providers and provider_name not in allowed_providers:
        raise HTTPException(
            status_code=403,
            detail=f"Provider '{provider_name}' is not allowed for this API key"
        )
    
    # 获取 provider
    provider = provider_registry.get_provider(provider_name)
    if not provider:
        raise HTTPException(
            status_code=400,
            detail=f"Provider '{provider_name}' not found"
        )
    
    if not provider.is_enabled():
        raise HTTPException(
            status_code=400,
            detail=f"Provider '{provider_name}' is disabled"
        )
    
    # 检查 provider 是否支持图片生成
    if not hasattr(provider, 'generate_image'):
        raise HTTPException(
            status_code=400,
            detail=f"Provider '{provider_name}' does not support image generation"
        )
    
    try:
        logger.info(f"[ImageGen] Generating image with {provider_name}/{model_name}")
        
        # 调用 provider 的图片生成方法
        result = await provider.generate_image(
            prompt=request.prompt,
            model=model_name,
            n=request.n,
            size=request.size,
            quality=request.quality,
            response_format=request.response_format,
            allowed_credentials=auth_info.get("allowed_credentials"),
        )
        
        logger.info(f"[ImageGen] Image generation successful")
        return result
        
    except Exception as e:
        logger.error(f"[ImageGen] Image generation failed: {e}")
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )
