# app/services/providers/gemini/provider.py
"""
Gemini Provider 实现 - 将 OpenAI 格式请求转换为 Google Gemini 格式

Requirements:
- 7.1: 实现 BaseProvider 接口
- 7.2: 支持模型: gemini-pro, gemini-pro-vision, gemini-1.5-pro, gemini-1.5-flash
- 7.3: 将 OpenAI 格式请求转换为 Gemini 格式
- 7.4: 将 Gemini 格式响应转换为 OpenAI 格式
- 7.5: 支持配置: api_key, project_id, location, timeout
- 7.6: 处理 Google 特定的安全设置和内容过滤

支持两种 API 端点：
1. Generative Language API (generativelanguage.googleapis.com) - 使用 API Key
2. Code Assist API (cloudcode-pa.googleapis.com) - 使用 OAuth Token
"""

from typing import Dict, List, Any, AsyncGenerator, Union, Optional
from dataclasses import dataclass
import httpx
import json
import time
import uuid

from app.services.providers.base import (
    BaseProvider,
    ProviderConfig,
    ModelInfo,
    ProviderCapability,
)
from app.core.exception import ProviderException, ProviderErrorCode
from app.core.logger import logger
from app.services.usage import get_usage_service


# API 端点常量
GENERATIVE_LANGUAGE_API_BASE = "https://generativelanguage.googleapis.com/v1beta"
CODE_ASSIST_API_BASE = "https://cloudcode-pa.googleapis.com"
CODE_ASSIST_API_VERSION = "v1internal"


@dataclass
class GeminiConfig(ProviderConfig):
    """
    Gemini 特有配置
    
    继承自 ProviderConfig，添加 Gemini 特有的配置项。
    
    Requirements: 7.5
    """
    # Gemini 特有配置
    base_url: str = GENERATIVE_LANGUAGE_API_BASE
    project_id: str = ""
    location: str = "us-central1"
    # 安全设置 - Requirements: 7.6
    safety_settings_enabled: bool = True
    block_threshold: str = "BLOCK_MEDIUM_AND_ABOVE"  # BLOCK_NONE, BLOCK_LOW_AND_ABOVE, BLOCK_MEDIUM_AND_ABOVE, BLOCK_ONLY_HIGH
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式（隐藏敏感信息）"""
        base = super().to_dict()
        base.update({
            "project_id": self.project_id,
            "location": self.location,
            "safety_settings_enabled": self.safety_settings_enabled,
            "block_threshold": self.block_threshold,
        })
        return base


class GeminiProvider(BaseProvider):
    """
    Gemini Provider 实现
    
    将 OpenAI 格式请求转换为 Google Gemini 格式，并将响应转换回 OpenAI 格式。
    
    Requirements:
    - 7.1: 实现 BaseProvider 接口
    - 7.2: 支持所有主要 Gemini 模型
    - 7.3: OpenAI → Gemini 请求转换
    - 7.4: Gemini → OpenAI 响应转换
    - 7.5: 支持完整配置选项
    - 7.6: 处理安全设置和内容过滤
    """
    
    name = "gemini"
    display_name = "Gemini (Google)"
    
    # Web 客户端缓存 - 按凭证 key 索引（类变量，跨实例共享）
    _web_client_cache: Dict[str, Any] = {}
    _last_credential_key: Optional[str] = None
    
    # 支持的模型列表
    # Requirements: 7.2
    # 参考: https://ai.google.dev/gemini-api/docs/models
    MODELS = [
        # Gemini 2.5 系列 (最新)
        ModelInfo(
            "gemini-2.5-pro",
            "Gemini 2.5 Pro",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            8192,
            1048576,
            is_default=True
        ),
        ModelInfo(
            "gemini-2.5-flash",
            "Gemini 2.5 Flash",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            8192,
            1048576
        ),
        ModelInfo(
            "gemini-2.5-flash-lite",
            "Gemini 2.5 Flash Lite",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            8192,
            1048576
        ),
        # Gemini 2.0 系列
        ModelInfo(
            "gemini-2.0-flash",
            "Gemini 2.0 Flash",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            8192,
            1048576
        ),
        ModelInfo(
            "gemini-2.0-flash-exp",
            "Gemini 2.0 Flash (Experimental)",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            8192,
            1048576
        ),
        ModelInfo(
            "gemini-2.0-flash-lite",
            "Gemini 2.0 Flash Lite",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            8192,
            1048576
        ),
        # Gemini 1.5 系列
        ModelInfo(
            "gemini-1.5-pro",
            "Gemini 1.5 Pro",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            8192,
            1048576
        ),
        ModelInfo(
            "gemini-1.5-flash",
            "Gemini 1.5 Flash",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            8192,
            1048576
        ),
        ModelInfo(
            "gemini-1.5-flash-8b",
            "Gemini 1.5 Flash 8B",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            8192,
            1048576
        ),
        # Legacy 模型
        ModelInfo(
            "gemini-pro",
            "Gemini Pro",
            [ProviderCapability.CHAT, ProviderCapability.STREAMING],
            8192,
            32768
        ),
        ModelInfo(
            "gemini-pro-vision",
            "Gemini Pro Vision",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            4096,
            16384
        ),
    ]
    
    # 是否允许未知模型（支持新发布的模型）
    ALLOW_UNKNOWN_MODELS = True
    
    # 安全类别 - Requirements: 7.6
    SAFETY_CATEGORIES = [
        "HARM_CATEGORY_HARASSMENT",
        "HARM_CATEGORY_HATE_SPEECH",
        "HARM_CATEGORY_SEXUALLY_EXPLICIT",
        "HARM_CATEGORY_DANGEROUS_CONTENT",
    ]
    
    def __init__(self, config: GeminiConfig = None):
        """
        初始化 GeminiProvider
        
        Args:
            config: Gemini 配置，如果为 None 则使用默认配置
        """
        if config is None:
            config = GeminiConfig(enabled=False)
        
        super().__init__(config)
        self.config: GeminiConfig = config
        logger.info(f"[GeminiProvider] 初始化完成，启用状态: {self._enabled}")
    
    def supports_model(self, model_id: str) -> bool:
        """
        检查是否支持指定模型
        
        支持两种模式：
        1. 严格模式：只允许 MODELS 列表中的模型
        2. 宽松模式：允许任何以 'gemini' 开头的模型（支持新发布的模型）
        
        Args:
            model_id: 模型ID（可以带或不带 provider 前缀）
            
        Returns:
            bool: 是否支持该模型
        """
        # 移除 provider 前缀
        if "/" in model_id:
            model_id = model_id.split("/", 1)[1]
        
        # 如果在已知模型列表中，直接返回 True
        if self.get_model_info(model_id) is not None:
            return True
        
        # 如果允许未知模型，检查是否是 Gemini 模型
        if self.ALLOW_UNKNOWN_MODELS:
            # 支持任何以 'gemini' 开头的模型名称
            return model_id.lower().startswith('gemini')
        
        return False
    
    async def _record_usage(
        self,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        request_id: Optional[str] = None
    ) -> None:
        """记录用量数据
        
        Args:
            model: 模型名称
            prompt_tokens: 输入 token 数
            completion_tokens: 输出 token 数
            request_id: 请求 ID
        """
        try:
            usage_service = await get_usage_service()
            await usage_service.record_usage(
                model=f"gemini/{model}",
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                request_id=request_id,
            )
        except Exception as e:
            logger.warning(f"[GeminiProvider] 记录用量失败: {e}")
    
    @property
    def supported_models(self) -> List[ModelInfo]:
        """
        返回支持的模型列表
        
        Requirements: 7.2
        """
        return self.MODELS
    
    @property
    def config_schema(self) -> Dict[str, Any]:
        """
        返回配置 JSON Schema，用于前端动态渲染表单
        
        Requirements: 7.5
        """
        return {
            "type": "object",
            "properties": {
                "enabled": {
                    "type": "boolean",
                    "title": "启用",
                    "default": False,
                    "description": "是否启用 Gemini Provider"
                },
                "api_key": {
                    "type": "string",
                    "title": "API Key",
                    "format": "password",
                    "description": "Google AI API Key"
                },
                "base_url": {
                    "type": "string",
                    "title": "Base URL",
                    "default": "https://generativelanguage.googleapis.com/v1beta",
                    "description": "Gemini API 基础 URL"
                },
                "project_id": {
                    "type": "string",
                    "title": "Project ID",
                    "description": "Google Cloud Project ID（可选，用于 Vertex AI）"
                },
                "location": {
                    "type": "string",
                    "title": "Location",
                    "default": "us-central1",
                    "description": "Google Cloud 区域（用于 Vertex AI）"
                },
                "safety_settings_enabled": {
                    "type": "boolean",
                    "title": "启用安全设置",
                    "default": True,
                    "description": "是否启用内容安全过滤"
                },
                "block_threshold": {
                    "type": "string",
                    "title": "屏蔽阈值",
                    "default": "BLOCK_MEDIUM_AND_ABOVE",
                    "enum": ["BLOCK_NONE", "BLOCK_LOW_AND_ABOVE", "BLOCK_MEDIUM_AND_ABOVE", "BLOCK_ONLY_HIGH"],
                    "description": "内容安全屏蔽级别"
                },
                "proxy_url": {
                    "type": "string",
                    "title": "代理",
                    "description": "HTTP/SOCKS5 代理地址"
                },
                "timeout": {
                    "type": "integer",
                    "title": "超时(秒)",
                    "default": 120,
                    "description": "请求超时时间"
                },
                "max_retries": {
                    "type": "integer",
                    "title": "最大重试",
                    "default": 3,
                    "description": "请求失败时的最大重试次数"
                },
            },
            "required": ["api_key"]
        }
    
    async def _has_oauth_credentials(self) -> bool:
        """
        检查是否有可用的 OAuth 凭证
        
        Returns:
            bool: 是否有 OAuth 凭证
        """
        try:
            from app.services.token.manager_v2 import credential_manager, TokenType
            tokens = await credential_manager.get_tokens_by_provider("gemini")
            oauth_tokens = tokens.get(TokenType.OAUTH.value, {})
            # 检查是否有活跃的 OAuth 凭证
            for token_data in oauth_tokens.values():
                if token_data.get("status") == "active":
                    return True
            return False
        except Exception as e:
            logger.debug(f"[GeminiProvider] 检查 OAuth 凭证失败: {e}")
            return False
    
    def is_enabled(self) -> bool:
        """
        检查 Provider 是否启用
        
        Gemini 支持两种认证方式:
        1. API Key: 需要配置 api_key
        2. OAuth: 需要有可用的 OAuth 凭证
        
        Returns:
            bool: Provider 是否可用
        """
        # 如果有 API Key，直接启用
        if self._enabled and bool(self.config.api_key):
            return True
        
        # 否则检查是否启用了 OAuth 模式（默认启用）
        # OAuth 凭证的检查在实际请求时进行
        return self._enabled
    
    def _get_client_kwargs(self) -> Dict[str, Any]:
        """
        获取 httpx 客户端参数
        
        Returns:
            客户端参数字典
        """
        kwargs = {
            "timeout": httpx.Timeout(self.config.timeout, connect=30.0),
        }
        
        if self.config.proxy_url:
            kwargs["proxy"] = self.config.proxy_url
        
        return kwargs
    
    def _get_api_url(self, model: str, stream: bool = False, use_oauth: bool = False, api_key: Optional[str] = None) -> str:
        """
        获取 API URL
        
        根据认证方式选择不同的 API 端点：
        - API Key 模式: 使用 Generative Language API (generativelanguage.googleapis.com)
        - OAuth 模式: 使用 Code Assist API (cloudcode-pa.googleapis.com)
        
        Args:
            model: 模型名称
            stream: 是否流式
            use_oauth: 是否使用 OAuth 认证
            api_key: API Key（如果为 None，使用 config 中的 api_key）
            
        Returns:
            完整的 API URL
        """
        action = "streamGenerateContent" if stream else "generateContent"
        
        if use_oauth:
            # OAuth 模式使用 Code Assist API
            # 格式: https://cloudcode-pa.googleapis.com/v1internal:generateContent
            return f"{CODE_ASSIST_API_BASE}/{CODE_ASSIST_API_VERSION}:{action}"
        else:
            # API Key 模式使用 Generative Language API
            # 格式: https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key=xxx
            key = api_key or self.config.api_key
            base_url = f"{self.config.base_url}/models/{model}:{action}"
            return f"{base_url}?key={key}"

    
    def _get_safety_settings(self) -> List[Dict[str, str]]:
        """
        获取安全设置
        
        Requirements: 7.6
        
        Returns:
            安全设置列表
        """
        if not self.config.safety_settings_enabled:
            # 禁用所有安全过滤
            return [
                {"category": cat, "threshold": "BLOCK_NONE"}
                for cat in self.SAFETY_CATEGORIES
            ]
        
        return [
            {"category": cat, "threshold": self.config.block_threshold}
            for cat in self.SAFETY_CATEGORIES
        ]

    def _transform_request(self, request: Dict[str, Any]) -> Dict[str, Any]:
        """
        将 OpenAI 格式请求转换为 Gemini 格式
        
        Requirements: 7.3
        
        Args:
            request: OpenAI 格式的请求体
            
        Returns:
            Gemini 格式的请求体
        """
        messages = request.get("messages", [])
        gemini_contents = []
        system_instruction = None
        
        for msg in messages:
            role = msg.get("role")
            content = msg.get("content")
            
            if role == "system":
                # 系统消息作为 system_instruction
                if isinstance(content, str):
                    system_instruction = content
                elif isinstance(content, list):
                    text_parts = [p.get("text", "") for p in content if p.get("type") == "text"]
                    system_instruction = "\n".join(text_parts)
            else:
                # 转换消息角色
                gemini_role = "user" if role == "user" else "model"
                
                # 转换消息内容
                gemini_parts = self._transform_content(content)
                
                gemini_contents.append({
                    "role": gemini_role,
                    "parts": gemini_parts
                })
        
        # 构建 Gemini 请求
        gemini_request = {
            "contents": gemini_contents,
            "safetySettings": self._get_safety_settings(),
        }
        
        # 添加系统指令（如果有）
        if system_instruction:
            gemini_request["systemInstruction"] = {
                "parts": [{"text": system_instruction}]
            }
        
        # 构建生成配置
        generation_config = {}
        
        if "max_tokens" in request:
            generation_config["maxOutputTokens"] = request["max_tokens"]
        
        if "temperature" in request:
            generation_config["temperature"] = request["temperature"]
        
        if "top_p" in request:
            generation_config["topP"] = request["top_p"]
        
        if "stop" in request:
            stop = request["stop"]
            if isinstance(stop, str):
                generation_config["stopSequences"] = [stop]
            elif isinstance(stop, list):
                generation_config["stopSequences"] = stop
        
        if generation_config:
            gemini_request["generationConfig"] = generation_config
        
        return gemini_request
    
    def _transform_request_for_code_assist(self, request: Dict[str, Any], model: str) -> Dict[str, Any]:
        """
        将 OpenAI 格式请求转换为 Code Assist API 格式
        
        Code Assist API (cloudcode-pa.googleapis.com) 需要特殊的请求格式，
        与标准的 Generative Language API 不同。
        
        Args:
            request: OpenAI 格式的请求体
            model: 模型名称
            
        Returns:
            Code Assist API 格式的请求体
        """
        # 先转换为标准 Gemini 格式
        gemini_request = self._transform_request(request)
        
        # 生成唯一 ID
        request_id = str(uuid.uuid4())
        session_id = str(uuid.uuid4())
        
        # 构建 Code Assist API 请求格式
        code_assist_request = {
            "model": model,
            "userAgent": "grok2api",
            "project": self.config.project_id or "",
            "requestId": request_id,
            "request": {
                "contents": gemini_request.get("contents", []),
                "sessionId": session_id,
            }
        }
        
        # 添加系统指令（如果有）
        if "systemInstruction" in gemini_request:
            code_assist_request["request"]["systemInstruction"] = gemini_request["systemInstruction"]
        
        # 添加生成配置（如果有）
        if "generationConfig" in gemini_request:
            code_assist_request["request"]["generationConfig"] = gemini_request["generationConfig"]
        
        # 注意：Code Assist API 不需要 safetySettings
        
        return code_assist_request

    def _transform_content(self, content: Any) -> List[Dict[str, Any]]:
        """
        转换消息内容格式
        
        Args:
            content: OpenAI 格式的内容
            
        Returns:
            Gemini 格式的 parts 列表
        """
        if isinstance(content, str):
            return [{"text": content}]
        
        if isinstance(content, list):
            gemini_parts = []
            for part in content:
                part_type = part.get("type")
                
                if part_type == "text":
                    gemini_parts.append({"text": part.get("text", "")})
                elif part_type == "image_url":
                    # 转换图片格式
                    image_url = part.get("image_url", {})
                    url = image_url.get("url", "")
                    
                    if url.startswith("data:"):
                        # Base64 编码的图片
                        media_type, base64_data = self._parse_data_url(url)
                        gemini_parts.append({
                            "inlineData": {
                                "mimeType": media_type,
                                "data": base64_data
                            }
                        })
                    else:
                        # URL 格式的图片 - Gemini 使用 fileData
                        gemini_parts.append({
                            "fileData": {
                                "mimeType": "image/jpeg",  # 默认假设 JPEG
                                "fileUri": url
                            }
                        })
            
            return gemini_parts
        
        return [{"text": str(content)}]
    
    def _parse_data_url(self, data_url: str) -> tuple:
        """
        解析 data URL
        
        Args:
            data_url: data:image/jpeg;base64,/9j/4AAQ... 格式的 URL
            
        Returns:
            (media_type, base64_data) 元组
        """
        if not data_url.startswith("data:"):
            return "image/jpeg", data_url
        
        # 移除 "data:" 前缀
        data_url = data_url[5:]
        
        # 分割 media_type 和 base64 数据
        if ";base64," in data_url:
            media_type, base64_data = data_url.split(";base64,", 1)
        else:
            # 默认假设是 JPEG
            media_type = "image/jpeg"
            base64_data = data_url
        
        return media_type, base64_data

    
    def _transform_response(self, response: Dict) -> Dict:
        """
        将 Gemini 响应转换为 OpenAI 格式
        
        Requirements: 7.4
        
        Args:
            response: Gemini 格式的响应
            
        Returns:
            OpenAI 格式的响应
        """
        # 提取候选响应
        candidates = response.get("candidates", [])
        
        if not candidates:
            # 检查是否被安全过滤阻止
            # Requirements: 7.6
            prompt_feedback = response.get("promptFeedback", {})
            block_reason = prompt_feedback.get("blockReason")
            
            if block_reason:
                return {
                    "id": f"chatcmpl-{str(uuid.uuid4())[:8]}",
                    "object": "chat.completion",
                    "created": int(time.time()),
                    "model": model,
                    "choices": [{
                        "index": 0,
                        "message": {
                            "role": "assistant",
                            "content": f"[Content blocked by safety filter: {block_reason}]"
                        },
                        "finish_reason": "content_filter"
                    }],
                    "usage": {
                        "prompt_tokens": 0,
                        "completion_tokens": 0,
                        "total_tokens": 0,
                        "input_tokens": 0,
                        "output_tokens": 0,
                    }
                }
            
            # 空响应
            return {
                "id": f"chatcmpl-{str(uuid.uuid4())[:8]}",
                "object": "chat.completion",
                "created": int(time.time()),
                "model": "",
                "choices": [{
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": ""
                    },
                    "finish_reason": "stop"
                }],
                "usage": {
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0
                }
            }
        
        candidate = candidates[0]
        content_parts = candidate.get("content", {}).get("parts", [])
        
        # 提取文本内容
        text_content = ""
        for part in content_parts:
            if "text" in part:
                text_content += part["text"]
        
        # 映射 finishReason 到 finish_reason
        finish_reason_map = {
            "STOP": "stop",
            "MAX_TOKENS": "length",
            "SAFETY": "content_filter",
            "RECITATION": "content_filter",
            "OTHER": "stop",
        }
        gemini_finish_reason = candidate.get("finishReason", "STOP")
        finish_reason = finish_reason_map.get(gemini_finish_reason, "stop")
        
        # 检查安全评级 - Requirements: 7.6
        safety_ratings = candidate.get("safetyRatings", [])
        for rating in safety_ratings:
            if rating.get("blocked", False):
                finish_reason = "content_filter"
                break
        
        # 提取 token 使用量
        usage_metadata = response.get("usageMetadata", {})
        prompt_tokens = usage_metadata.get("promptTokenCount", 0)
        completion_tokens = usage_metadata.get("candidatesTokenCount", 0)
        
        # 构建 OpenAI 格式响应
        return {
            "id": f"chatcmpl-{str(uuid.uuid4())[:8]}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": model,
            "choices": [{
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": text_content
                },
                "finish_reason": finish_reason
            }],
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": prompt_tokens + completion_tokens,
                "input_tokens": prompt_tokens,
                "output_tokens": completion_tokens,
            }
        }

    def _transform_stream_chunk(
        self, 
        data: Dict, 
        model: str = "",
        request_id: str = "",
        created: int = 0,
        usage: Optional[Dict[str, int]] = None
    ) -> Optional[str]:
        """
        转换流式响应块为 OpenAI SSE 格式
        
        Requirements: 7.4
        
        Args:
            data: Gemini 流式响应数据
            model: 模型名称，用于填充 chunk 的 model 字段
            request_id: 稳定的请求 ID
            created: 稳定的创建时间戳
            usage: 用量信息（仅在最后一个 chunk 时提供）
            
        Returns:
            OpenAI SSE 格式的字符串，或 None 如果应该跳过
        """
        candidates = data.get("candidates", [])
        
        # 使用提供的 ID 或生成随机 ID
        id_to_use = request_id or f"chatcmpl-{str(uuid.uuid4())[:8]}"
        created_to_use = created or int(time.time())

        if not candidates:
            # 检查是否被安全过滤阻止
            prompt_feedback = data.get("promptFeedback", {})
            block_reason = prompt_feedback.get("blockReason")
            
            if block_reason:
                chunk = {
                "id": id_to_use,
                "object": "chat.completion.chunk",
                "created": created_to_use,
                "model": model,
                "choices": [{
                    "index": 0,
                    "delta": {"content": f"[Content blocked: {block_reason}]"},
                    "finish_reason": "content_filter"
                }]
            }
                if usage:
                    chunk["usage"] = {
                        "prompt_tokens": int(usage.get("prompt_tokens", 0)),
                        "completion_tokens": int(usage.get("completion_tokens", 0)),
                        "total_tokens": int(usage.get("total_tokens", 0))
                    }
                return f"data: {json.dumps(chunk)}\n\n"
            return None
        
        candidate = candidates[0]
        content_parts = candidate.get("content", {}).get("parts", [])
        
        # 提取文本内容
        text_content = ""
        for part in content_parts:
            if "text" in part:
                text_content += part["text"]
        
        # 检查是否是最后一个块
        finish_reason = None
        gemini_finish_reason = candidate.get("finishReason")
        if gemini_finish_reason:
            finish_reason_map = {
                "STOP": "stop",
                "MAX_TOKENS": "length",
                "SAFETY": "content_filter",
                "RECITATION": "content_filter",
                "OTHER": "stop",
            }
            finish_reason = finish_reason_map.get(gemini_finish_reason, "stop")
        
        chunk = {
            "id": id_to_use,
            "object": "chat.completion.chunk",
            "created": created_to_use,
            "model": model,
            "choices": [{
                "index": 0,
                "delta": {"content": text_content} if text_content else {},
                "finish_reason": finish_reason
            }]
        }
        
        # 添加用量信息
        if usage:
            prompt_tokens = int(usage.get("prompt_tokens", 0))
            completion_tokens = int(usage.get("completion_tokens", 0))
            total_tokens = int(usage.get("total_tokens", 0))
            chunk["usage"] = {
                # OpenAI Chat Completions API format (snake_case)
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
                # OpenAI Responses API format (snake_case, different names)
                "input_tokens": prompt_tokens,
                "output_tokens": completion_tokens,
                # Vercel AI SDK LanguageModelUsage format (camelCase)
                "inputTokens": prompt_tokens,
                "outputTokens": completion_tokens,
                "totalTokens": total_tokens
            }
        
        return f"data: {json.dumps(chunk)}\n\n"

    
    def _handle_error_response(self, response: httpx.Response) -> None:
        """
        处理错误响应
        
        支持两种错误格式：
        1. 标准 Gemini API: {"error": {"message": "...", "status": "..."}}
        2. Code Assist API: [{"error": {"message": "...", "code": ...}}] 或其他格式
        
        Args:
            response: HTTP 响应对象
            
        Raises:
            ProviderException: 包含错误详情的异常
        """
        status_code = response.status_code
        message = ""
        error_status = "UNKNOWN"
        
        try:
            error_data = response.json()
            
            # 处理列表格式的错误响应（Code Assist API）
            if isinstance(error_data, list):
                if error_data:
                    first_error = error_data[0]
                    if isinstance(first_error, dict):
                        error_info = first_error.get("error", first_error)
                        if isinstance(error_info, dict):
                            message = error_info.get("message", str(first_error))
                            error_status = str(error_info.get("code", error_info.get("status", "UNKNOWN")))
                        else:
                            message = str(error_info)
                    else:
                        message = str(first_error)
                else:
                    message = response.text or f"HTTP {status_code}"
            # 处理字典格式的错误响应（标准 Gemini API）
            elif isinstance(error_data, dict):
                error_info = error_data.get("error", {})
                if isinstance(error_info, dict):
                    message = error_info.get("message", response.text)
                    error_status = error_info.get("status", "UNKNOWN")
                else:
                    message = str(error_info) or response.text
            else:
                message = str(error_data) or response.text
                
        except (json.JSONDecodeError, KeyError, TypeError):
            message = response.text or f"HTTP {status_code}"
            error_status = "UNKNOWN"
        
        # 确保 message 不为空
        if not message:
            message = f"HTTP {status_code}"
        
        # 记录错误详情用于调试
        logger.warning(f"[GeminiProvider] API 错误: status={status_code}, message={message[:200]}")
        
        # 映射 HTTP 状态码到 ProviderErrorCode
        if status_code == 401 or status_code == 403:
            provider_error_code = ProviderErrorCode.AUTH_FAILED
        elif status_code == 429:
            provider_error_code = ProviderErrorCode.RATE_LIMITED
        elif status_code == 404:
            provider_error_code = ProviderErrorCode.MODEL_NOT_FOUND
        elif status_code == 400:
            # 检查是否是安全过滤错误
            if "SAFETY" in message.upper() or "blocked" in message.lower():
                provider_error_code = ProviderErrorCode.INVALID_REQUEST
            else:
                provider_error_code = ProviderErrorCode.INVALID_REQUEST
        elif status_code >= 500:
            provider_error_code = ProviderErrorCode.PROVIDER_ERROR
        else:
            provider_error_code = ProviderErrorCode.PROVIDER_ERROR
        
        # 提取详细信息
        details = {"status": status_code}
        if error_status:
            details["gemini_error_status"] = error_status
        
        raise ProviderException(
            message=message,
            error_code=provider_error_code,
            provider=self.name,
            details=details,
        )
    
    async def _get_oauth_credential(self) -> Optional[tuple]:
        """
        获取可用的 OAuth 凭证
        
        Returns:
            (credential_key, access_token) 或 None
        """
        try:
            from app.services.token.manager_v2 import credential_manager, TokenType
            from app.services.oauth.token_cache import TokenCacheService
            
            # 获取所有 Gemini OAuth 凭证
            tokens = await credential_manager.get_tokens_by_provider("gemini")
            oauth_tokens = tokens.get(TokenType.OAUTH.value, {})
            
            if not oauth_tokens:
                logger.debug("[GeminiProvider] 没有可用的 OAuth 凭证")
                return None
            
            # 获取 TokenCache 服务
            token_cache = TokenCacheService.get_instance()
            
            # 遍历所有活跃的 OAuth 凭证，尝试获取 access_token
            for credential_key, token_data in oauth_tokens.items():
                if token_data.get("status") != "active":
                    continue
                
                # 从缓存获取 access_token（会自动刷新过期的 token）
                access_token = await token_cache.get_token(credential_key)
                if access_token:
                    logger.debug(f"[GeminiProvider] 获取到 OAuth access_token: {credential_key[:10]}...")
                    return (credential_key, access_token)
            
            logger.warning("[GeminiProvider] 所有 OAuth 凭证都无法获取 access_token")
            return None
            
        except Exception as e:
            logger.error(f"[GeminiProvider] 获取 OAuth 凭证失败: {e}")
            return None
    
    async def _get_api_key_credential(self) -> Optional[tuple]:
        """
        获取可用的 API Key 凭证
        
        从数据库获取所有活跃的 Gemini API Key，过滤掉失败的凭证。
        
        Returns:
            (credential_key, api_key) 或 None
        """
        try:
            from app.services.token.manager_v2 import credential_manager, TokenType
            
            # 获取所有 Gemini 凭证
            tokens = await credential_manager.get_tokens_by_provider("gemini")
            api_keys = tokens.get(TokenType.KEYS.value, {})
            
            if not api_keys:
                logger.debug("[GeminiProvider] 没有可用的 API Key 凭证")
                return None
            
            # 遍历所有活跃的 API Key 凭证
            for credential_key, token_data in api_keys.items():
                if token_data.get("status") != "active":
                    continue
                
                logger.debug(f"[GeminiProvider] 获取到 API Key: {credential_key[:10]}...")
                return (credential_key, credential_key)  # API Key 本身就是凭证
            
            logger.warning("[GeminiProvider] 所有 API Key 凭证都不可用")
            return None
            
        except Exception as e:
            logger.error(f"[GeminiProvider] 获取 API Key 凭证失败: {e}")
            return None
    
    async def _record_api_key_failure(self, api_key: str, status_code: int, message: str = "") -> None:
        """
        记录 API Key 调用失败
        
        Args:
            api_key: API Key
            status_code: HTTP 状态码
            message: 错误信息
        """
        try:
            from app.services.token.manager_v2 import credential_manager
            error_msg = message or f"HTTP {status_code}"
            await credential_manager.record_failure("gemini", api_key, status_code, error_msg)
            logger.warning(f"[GeminiProvider] 记录 API Key 失败: {api_key[:10]}... - {error_msg}")
        except Exception as e:
            logger.warning(f"[GeminiProvider] 记录 API Key 失败失败: {e}")
    
    async def _record_api_key_success(self, api_key: str) -> None:
        """
        记录 API Key 调用成功，重置失败计数
        
        Args:
            api_key: API Key
        """
        try:
            from app.services.token.manager_v2 import credential_manager
            await credential_manager.reset_failure("gemini", api_key)
        except Exception as e:
            logger.warning(f"[GeminiProvider] 记录 API Key 成功失败: {e}")

    async def _get_next_credential(self) -> Optional[Dict[str, Any]]:
        """
        获取下一个可用的凭证（使用通用 Round Robin 负载均衡）
        
        支持的凭证类型:
        - api_key: API Key
        - oauth-cli: OAuth CLI (Code Assist API)
        - oauth-web-b: OAuth Web 商业版 (Cookie)
        - oauth-web-c: OAuth Web 消费者版 (Cookie)
        
        Returns:
            {
                "type": "api_key" | "oauth-cli" | "oauth-web-b" | "oauth-web-c",
                "credential_key": str,
                "access_token": str | None,  # 仅 OAuth CLI 有
                "credential_data": dict | None,  # OAuth Web 凭证数据
            }
            或 None 如果没有可用凭证
        """
        try:
            from app.services.token.manager_v2 import credential_manager, TokenType
            from app.services.oauth.token_cache import TokenCacheService
            
            # 定义 OAuth CLI 凭证验证器（需要能获取到 access_token）
            async def oauth_cli_validator(credential) -> bool:
                if credential.credential_type != TokenType.OAUTH_CLI.value:
                    return True  # 非 OAuth CLI 凭证不需要验证
                
                token_cache = TokenCacheService.get_instance()
                access_token = await token_cache.get_token(credential.credential_key)
                return access_token is not None
            
            # 使用通用的 Round Robin 选择凭证
            credential = await credential_manager.select_credential_with_callback(
                "gemini", 
                validator=oauth_cli_validator
            )
            
            if not credential:
                return None
            
            # 构建返回结果
            if credential.credential_type == TokenType.OAUTH_CLI.value:
                token_cache = TokenCacheService.get_instance()
                access_token = await token_cache.get_token(credential.credential_key)
                return {
                    "type": "oauth-cli",
                    "credential_key": credential.credential_key,
                    "access_token": access_token,
                    "credential_data": None,
                }
            elif credential.credential_type in [TokenType.OAUTH_WEB_B.value, TokenType.OAUTH_WEB_C.value]:
                # OAuth Web 凭证，需要获取完整凭证数据
                from app.core.credential_manager import credential_manager as storage_manager
                storage = storage_manager.get_storage()
                record = await storage.get_by_key("gemini", credential.credential_type, credential.credential_key)
                
                if record and record.note:
                    # 凭证数据存储在 note 字段中（JSON 格式）
                    try:
                        credential_data = json.loads(record.note) if record.note.startswith("{") else {}
                    except json.JSONDecodeError:
                        credential_data = {}
                    
                    if credential_data:
                        return {
                            "type": credential.credential_type,
                            "credential_key": credential.credential_key,
                            "access_token": None,
                            "credential_data": credential_data,
                        }
                return None
            else:
                return {
                    "type": "api_key",
                    "credential_key": credential.credential_key,
                    "access_token": None,
                    "credential_data": None,
                }
            
        except Exception as e:
            logger.error(f"[GeminiProvider] 获取凭证失败: {e}")
            return None

    async def _get_credential_by_key(self, credential_key: str) -> Optional[Dict[str, Any]]:
        """
        根据凭证 key 获取凭证信息
        
        Args:
            credential_key: 凭证 key
            
        Returns:
            凭证信息字典，或 None 如果不存在
        """
        try:
            from app.services.token.manager_v2 import credential_manager, TokenType
            from app.services.oauth.token_cache import TokenCacheService
            from app.core.credential_manager import credential_manager as storage_manager
            
            storage = storage_manager.get_storage()
            
            # 尝试各种凭证类型
            for cred_type in [TokenType.KEYS.value, TokenType.OAUTH_CLI.value, 
                              TokenType.OAUTH_WEB_B.value, TokenType.OAUTH_WEB_C.value]:
                record = await storage.get_by_key("gemini", cred_type, credential_key)
                if record:
                    if cred_type == TokenType.OAUTH_CLI.value:
                        token_cache = TokenCacheService.get_instance()
                        access_token = await token_cache.get_token(credential_key)
                        return {
                            "type": "oauth-cli",
                            "credential_key": credential_key,
                            "access_token": access_token,
                            "credential_data": None,
                        }
                    elif cred_type in [TokenType.OAUTH_WEB_B.value, TokenType.OAUTH_WEB_C.value]:
                        # 凭证数据存储在 note 字段中（JSON 格式）
                        try:
                            credential_data = json.loads(record.note) if record.note and record.note.startswith("{") else {}
                        except json.JSONDecodeError:
                            credential_data = {}
                        
                        if credential_data:
                            return {
                                "type": cred_type,
                                "credential_key": credential_key,
                                "access_token": None,
                                "credential_data": credential_data,
                            }
                    else:
                        return {
                            "type": "api_key",
                            "credential_key": credential_key,
                            "access_token": None,
                            "credential_data": None,
                        }
            
            return None
            
        except Exception as e:
            logger.error(f"[GeminiProvider] 根据 key 获取凭证失败: {e}")
            return None

    async def chat_completion(
        self,
        request: Dict[str, Any],
        stream: bool = False
    ) -> Union[AsyncGenerator[str, None], Dict]:
        """
        执行聊天补全请求
        
        将 OpenAI 格式请求转换为 Gemini 格式，发送请求，
        然后将响应转换回 OpenAI 格式。
        
        支持三种认证方式:
        1. API Key: 使用 Generative Language API + ?key= 参数
        2. OAuth CLI: 使用 Code Assist API + Authorization: Bearer header
        3. OAuth Web: 使用 Cookie 方式调用 Gemini 网页版 API
        
        Requirements: 7.3, 7.4
        
        Args:
            request: OpenAI 格式的请求体
            stream: 是否使用流式响应
            
        Returns:
            流式: AsyncGenerator 产生 SSE 格式的响应行
            非流式: Dict 格式的完整响应
            
        Raises:
            ProviderException: 请求失败时抛出
        """
        if not self.is_enabled():
            raise ProviderException(
                message="Gemini Provider is not enabled",
                error_code=ProviderErrorCode.PROVIDER_DISABLED,
                provider=self.name,
            )
        
        # 获取模型名称
        model = request.get("model", "gemini-1.5-pro")
        
        # 移除内部使用的字段
        request.pop("_provider", None)
        specified_credential = request.pop("_credential", None)
        
        # 如果指定了凭证，使用指定的凭证
        if specified_credential:
            credential = await self._get_credential_by_key(specified_credential)
            if credential:
                logger.debug(f"[GeminiProvider] 使用指定凭证: {specified_credential[:10]}...")
            else:
                logger.warning(f"[GeminiProvider] 指定凭证不存在: {specified_credential[:10]}..., 回退到自动选择")
                credential = await self._get_next_credential()
        else:
            # 获取凭证（轮询 API Key 和 OAuth）
            credential = await self._get_next_credential()
        
        if not credential:
            # 如果数据库没有凭证，尝试使用配置文件中的 API Key
            if self.config.api_key:
                credential = {
                    "type": "api_key",
                    "credential_key": self.config.api_key,
                    "access_token": None,
                    "credential_data": None,
                }
                logger.debug(f"[GeminiProvider] 使用配置 API Key 认证，模型: {model}")
            else:
                raise ProviderException(
                    message="没有可用的 Gemini 凭证 (API Key 或 OAuth)",
                    error_code=ProviderErrorCode.AUTH_FAILED,
                    provider=self.name,
                )
        
        # 解析凭证信息
        credential_type = credential["type"]
        credential_key = credential["credential_key"]
        access_token = credential.get("access_token")
        credential_data = credential.get("credential_data")
        
        logger.info(f"[GeminiProvider] 使用 {credential_type} 认证，模型: {model}, credential: {credential_key[:10]}...")
        
        # OAuth Web 凭证使用专门的客户端
        if credential_type in ["oauth-web-b", "oauth-web-c"]:
            return await self._chat_completion_with_web_client(
                request, model, stream, credential_key, credential_data, credential_type
            )
        
        # OAuth CLI 或 API Key 模式
        use_oauth = credential_type == "oauth-cli"
        
        # 根据认证方式选择请求格式
        if use_oauth:
            # OAuth 模式使用 Code Assist API 格式
            gemini_request = self._transform_request_for_code_assist(request, model)
        else:
            # API Key 模式使用标准 Gemini 格式
            gemini_request = self._transform_request(request)
        
        # 设置凭证变量（用于记录成功/失败）
        oauth_credential_key = credential_key if use_oauth else None
        api_key_credential = credential_key if not use_oauth else None
        
        try:
            if stream:
                # 流式响应：返回生成器，让生成器自己管理 client 生命周期
                return self._stream_response_with_client(
                    gemini_request, model, use_oauth, access_token, oauth_credential_key, api_key_credential
                )
            else:
                # 非流式响应：在 async with 块内完成请求
                async with httpx.AsyncClient(**self._get_client_kwargs()) as client:
                    url = self._get_api_url(model, stream=False, use_oauth=use_oauth, api_key=api_key_credential)
                    headers = {"Content-Type": "application/json"}
                    
                    # OAuth 模式添加 Authorization header
                    if use_oauth and access_token:
                        headers["Authorization"] = f"Bearer {access_token}"
                    
                    response = await client.post(
                        url,
                        json=gemini_request,
                        headers=headers,
                    )
                    
                    if response.status_code != 200:
                        # 记录失败
                        error_msg = self._extract_error_message(response)
                        if use_oauth:
                            await self._record_oauth_failure(credential_key, response.status_code, error_msg)
                        else:
                            await self._record_api_key_failure(credential_key, response.status_code, error_msg)
                        self._handle_error_response(response)
                    
                    # 记录成功
                    if use_oauth:
                        self._record_oauth_success(credential_key)
                    else:
                        await self._record_api_key_success(credential_key)
                    
                    # 转换响应格式
                    result = self._transform_response(response.json())
                    
                    # 记录用量
                    usage = result.get("usage", {})
                    request_id = f"gemini-{result.get('id', str(uuid.uuid4())[:8])}"
                    await self._record_usage(
                        model=model,
                        prompt_tokens=usage.get("prompt_tokens", 0),
                        completion_tokens=usage.get("completion_tokens", 0),
                        request_id=request_id,
                    )
                    
                    return result
                    
        except ProviderException:
            raise
        except httpx.TimeoutException as e:
            logger.error(f"[GeminiProvider] 请求超时: {e}")
            if use_oauth:
                await self._record_oauth_failure(credential_key, 0, str(e))
            else:
                await self._record_api_key_failure(credential_key, 0, str(e))
            raise ProviderException(
                message=f"Request timeout: {e}",
                error_code=ProviderErrorCode.TIMEOUT_ERROR,
                provider=self.name,
            )
        except httpx.RequestError as e:
            logger.error(f"[GeminiProvider] 网络错误: {e}")
            if use_oauth:
                await self._record_oauth_failure(credential_key, 0, str(e))
            else:
                await self._record_api_key_failure(credential_key, 0, str(e))
            raise ProviderException(
                message=f"Network error: {e}",
                error_code=ProviderErrorCode.NETWORK_ERROR,
                provider=self.name,
            )
        except Exception as e:
            logger.error(f"[GeminiProvider] 未知错误: {e}")
            raise ProviderException(
                message=f"Unexpected error: {e}",
                error_code=ProviderErrorCode.PROVIDER_ERROR,
                provider=self.name,
            )
    
    def _record_oauth_success(self, credential_key: str) -> None:
        """记录 OAuth 调用成功"""
        try:
            from app.services.oauth.token_cache import TokenCacheService
            token_cache = TokenCacheService.get_instance()
            token_cache.record_successful_call(credential_key)
        except Exception as e:
            logger.warning(f"[GeminiProvider] 记录 OAuth 成功失败: {e}")
    
    async def _record_oauth_failure(self, credential_key: str, status_code: int, message: str = "") -> None:
        """记录 OAuth 调用失败"""
        try:
            from app.services.oauth.token_cache import TokenCacheService
            token_cache = TokenCacheService.get_instance()
            error_msg = f"HTTP {status_code}" if status_code else message
            token_cache.record_failed_call(credential_key, error_msg)
        except Exception as e:
            logger.warning(f"[GeminiProvider] 记录 OAuth 失败失败: {e}")
    
    async def _chat_completion_with_web_client(
        self,
        request: Dict[str, Any],
        model: str,
        stream: bool,
        credential_key: str,
        credential_data: Dict[str, Any],
        credential_type: str,
    ) -> Union[AsyncGenerator[str, None], Dict]:
        """
        使用 Gemini Web 客户端执行聊天补全
        
        支持客户端缓存：
        - 相同凭证复用 client，保持会话上下文
        - 切换凭证时创建新 client
        
        Args:
            request: OpenAI 格式请求
            model: 模型名称
            stream: 是否流式
            credential_key: 凭证 key (SECURE_1PSID)
            credential_data: 凭证数据
            credential_type: 凭证类型 (oauth-web-b 或 oauth-web-c)
            
        Returns:
            OpenAI 格式响应
        """
        from app.services.providers.gemini.web_client import (
            create_gemini_web_client,
            GeminiWebError,
            CookieExpiredError,
        )
        
        try:
            # 验证凭证数据
            if credential_type == "oauth-web-b":
                # 商业版需要 SECURE_C_SES, CSESIDX, CONFIG_ID
                required_fields = ["SECURE_C_SES", "CSESIDX", "CONFIG_ID"]
                missing_fields = [f for f in required_fields if not credential_data.get(f)]
                if missing_fields:
                    raise ProviderException(
                        message=f"Gemini 商业版凭证缺少必需字段: {', '.join(missing_fields)}",
                        error_code=ProviderErrorCode.AUTH_FAILED,
                        provider=self.name,
                    )
            else:
                # 消费者版需要 SNLM0E
                if not credential_data.get("SNLM0E"):
                    raise ProviderException(
                        message="Gemini Web 凭证缺少 SNLM0E token，请刷新凭证",
                        error_code=ProviderErrorCode.AUTH_FAILED,
                        provider=self.name,
                    )
            
            # 构建缓存 key
            cache_key = f"{credential_type}:{credential_key}"
            
            # 检查是否可以复用缓存的客户端
            if cache_key in GeminiProvider._web_client_cache:
                client = GeminiProvider._web_client_cache[cache_key]
                logger.info(f"[GeminiProvider] 复用缓存的 Web 客户端: {cache_key[:30]}...")
            else:
                # 创建新客户端
                client = create_gemini_web_client(
                    credential_type=credential_type,
                    credential_data=credential_data,
                    timeout=self.config.timeout,
                    debug=False,
                )
                # 缓存客户端
                GeminiProvider._web_client_cache[cache_key] = client
                logger.info(f"[GeminiProvider] 创建并缓存新的 Web 客户端: {cache_key[:30]}...")
            
            # 更新最后使用的凭证 key
            GeminiProvider._last_credential_key = cache_key
            
            # 提取消息
            messages = request.get("messages", [])
            
            version_name = "商业版" if credential_type == "oauth-web-b" else "消费者版"
            logger.debug(f"[GeminiProvider] 使用 Gemini Web ({version_name}) 调用，模型: {model}")
            
            if stream:
                # 流式响应 - await chat_completion 返回异步生成器
                return await client.chat_completion(messages, model, stream=True)
            else:
                # 非流式响应
                result = await client.chat_completion(messages, model, stream=False)
                
                # 记录用量
                usage = result.get("usage", {})
                request_id = f"gemini-web-{result.get('id', str(uuid.uuid4())[:8])}"
                await self._record_usage(
                    model=model,
                    prompt_tokens=usage.get("prompt_tokens", 0),
                    completion_tokens=usage.get("completion_tokens", 0),
                    request_id=request_id,
                )
                
                return result
                
        except CookieExpiredError as e:
            logger.warning(f"[GeminiProvider] Gemini Web Cookie 已过期: {e}")
            # 记录失败（带 401 状态码，触发立即失效）
            await self._record_web_credential_failure(credential_key, credential_type, str(e), status_code=401)
            raise ProviderException(
                message=f"Gemini Web Cookie 已过期: {e}",
                error_code=ProviderErrorCode.AUTH_FAILED,
                provider=self.name,
            )
        except GeminiWebError as e:
            logger.error(f"[GeminiProvider] Gemini Web 调用失败: {e}")
            await self._record_web_credential_failure(credential_key, credential_type, str(e))
            raise ProviderException(
                message=f"Gemini Web 调用失败: {e}",
                error_code=ProviderErrorCode.PROVIDER_ERROR,
                provider=self.name,
            )
        except Exception as e:
            logger.error(f"[GeminiProvider] Gemini Web 未知错误: {e}")
            raise ProviderException(
                message=f"Gemini Web 错误: {e}",
                error_code=ProviderErrorCode.PROVIDER_ERROR,
                provider=self.name,
            )
    
    async def _record_web_credential_failure(
        self,
        credential_key: str,
        credential_type: str,
        error_message: str,
        status_code: int = 0
    ) -> None:
        """记录 Web 凭证调用失败，并清除缓存"""
        # 清除失败凭证的缓存客户端
        cache_key = f"{credential_type}:{credential_key}"
        if cache_key in GeminiProvider._web_client_cache:
            del GeminiProvider._web_client_cache[cache_key]
            logger.info(f"[GeminiProvider] 已清除失败凭证的缓存客户端: {cache_key[:30]}...")
        
        try:
            from app.services.token.manager_v2 import credential_manager
            await credential_manager.record_failure("gemini", credential_key, status_code, error_message)
        except Exception as e:
            logger.warning(f"[GeminiProvider] 记录 Web 凭证失败失败: {e}")
    
    async def _stream_response_with_client(
        self,
        request: Dict[str, Any],
        model: str,
        use_oauth: bool,
        access_token: Optional[str],
        oauth_credential_key: Optional[str] = None,
        api_key_credential: Optional[str] = None,
    ) -> AsyncGenerator[str, None]:
        """
        处理流式响应（自己管理 client 生命周期）
        
        这个方法创建自己的 httpx client，确保在整个流式响应期间 client 保持打开状态。
        
        注意：流式响应中的错误会以 SSE 格式返回给客户端，而不是抛出异常，
        因为一旦流式响应开始，HTTP headers 已经发送，无法再修改响应状态码。
        
        Args:
            request: Gemini/Code Assist 格式的请求体（已转换）
            model: 模型名称
            use_oauth: 是否使用 OAuth 认证
            access_token: OAuth access token
            oauth_credential_key: OAuth 凭证 key（用于记录成功/失败）
            api_key_credential: API Key 凭证（用于记录成功/失败）
            
        Yields:
            OpenAI SSE 格式的响应行
        """
        # 准备稳定的 ID 和时间戳（OpenAI 规范要求全流一致）
        request_id = f"chatcmpl-gemini-{str(uuid.uuid4())[:8]}"
        created_time = int(time.time())
        
        # 用量统计变量
        total_prompt_tokens = 0
        total_completion_tokens = 0
        
        url = self._get_api_url(model, stream=True, use_oauth=use_oauth, api_key=api_key_credential)
        headers = {"Content-Type": "application/json"}
        
        # OAuth 模式添加 Authorization header
        if use_oauth and access_token:
            headers["Authorization"] = f"Bearer {access_token}"
            # Code Assist API 使用 Accept header 而不是 alt=sse 参数
            headers["Accept"] = "text/event-stream"
        else:
            # Generative Language API 使用 alt=sse 参数
            if "?" in url:
                url += "&alt=sse"
            else:
                url += "?alt=sse"
        
        # 创建 client 并在整个流式响应期间保持打开
        async with httpx.AsyncClient(**self._get_client_kwargs()) as client:
            try:
                async with client.stream(
                    "POST",
                    url,
                    json=request,
                    headers=headers,
                ) as response:
                    if response.status_code != 200:
                        # 读取完整响应以获取错误信息
                        await response.aread()
                        # 记录失败
                        error_message = self._extract_error_message(response)
                        if oauth_credential_key:
                            await self._record_oauth_failure(oauth_credential_key, response.status_code)
                        elif api_key_credential:
                            await self._record_api_key_failure(api_key_credential, response.status_code, error_message)
                        
                        # 流式响应中的错误：以 SSE 格式返回错误信息，而不是抛出异常
                        # 因为一旦开始流式响应，HTTP headers 已经发送，无法再修改
                        logger.warning(f"[GeminiProvider] 流式请求错误: status={response.status_code}, message={error_message[:200]}")
                        
                        error_chunk = {
                            "id": f"chatcmpl-error-{str(uuid.uuid4())[:8]}",
                            "object": "chat.completion.chunk",
                            "created": int(time.time()),
                            "model": model,
                            "choices": [{
                                "index": 0,
                                "delta": {"content": f"[Error: {error_message}]"},
                                "finish_reason": "error"
                            }]
                        }
                        yield f"data: {json.dumps(error_chunk)}\n\n"
                        yield "data: [DONE]\n\n"
                        return
                    
                    # 记录成功（流式响应开始即视为成功）
                    if oauth_credential_key:
                        self._record_oauth_success(oauth_credential_key)
                    elif api_key_credential:
                        await self._record_api_key_success(api_key_credential)
                    
                    total_prompt_tokens = 0
                    total_completion_tokens = 0
                    final_finish_reason = None
                    
                    # 准备稳定的 ID 和时间戳（OpenAI 规范要求全流一致）
                    request_id = f"chatcmpl-gemini-{str(uuid.uuid4())[:8]}"
                    created_time = int(time.time())
                    
                    logger.debug(f"[GeminiProvider] 开始流式处理: id={request_id}, model={model}")
                    
                    async for line in response.aiter_lines():
                        line = line.strip()
                        
                        if not line:
                            continue
                        
                        if line.startswith("data:"):
                            data_str = line[5:].strip()
                            
                            if data_str and data_str != "[DONE]":
                                try:
                                    data = json.loads(data_str)
                                    
                                    # 提取并更新用量信息
                                    usage_metadata = data.get("usageMetadata", {})
                                    if usage_metadata:
                                        p_count = usage_metadata.get("promptTokenCount")
                                        if p_count is not None:
                                            total_prompt_tokens = int(p_count)
                                        c_count = usage_metadata.get("candidatesTokenCount")
                                        if c_count is not None:
                                            total_completion_tokens = int(c_count)
                                    
                                    # 检查是否是最后一个 chunk（带有结束原因）
                                    candidates = data.get("candidates", [])
                                    finish_reason = None
                                    if candidates:
                                        finish_reason = candidates[0].get("finishReason")
                                    
                                    # 如果有 finish_reason，不要这里立即发送结束 chunk
                                    # 而是发送内容（如果有），然后记录 finish_reason 等待流结束或下一个 usage 更新
                                    
                                    # 1. 发送内容
                                    if candidates:
                                        # 我们暂时把 finishReason剥离，只发送内容
                                        # 只有在该 chunk 既有内容又有 finishReason 时才需要这样做
                                        # 但为了简化，我们可以复用 _transform_stream_chunk，但强制 finish_reason=None
                                        # 然后自己在最后发送一个单独的 finish chunk
                                        
                                        # 创建一个不带 finishReason 的临时数据副本用于发送内容
                                        content_only_data = data.copy()
                                        if content_only_data.get("candidates"):
                                             content_only_cand = content_only_data["candidates"][0].copy()
                                             if "finishReason" in content_only_cand:
                                                 del content_only_cand["finishReason"]
                                             content_only_data["candidates"] = [content_only_cand]
                                        
                                        chunk = self._transform_stream_chunk(
                                            content_only_data, 
                                            model=model, 
                                            request_id=request_id,
                                            created=created_time,
                                            usage=None
                                        )
                                        if chunk:
                                            yield chunk

                                    # 2. 如果当前 chunk 有 finishReason，记录下来，准备在最后发送
                                    if finish_reason:
                                        final_finish_reason = finish_reason

                                except Exception as e:
                                    logger.warning(f"[GeminiProvider] 流数据处理异常: {e}, 原始数据: {data_str[:100]}")
                    
                    # 循环结束后，发送最终的 chunk (带 usage 和 finish_reason)
                    # 映射 finish_reason
                    finish_map = {
                        "STOP": "stop",
                        "MAX_TOKENS": "length",
                        "SAFETY": "content_filter",
                        "RECITATION": "content_filter",
                        "OTHER": "stop"
                    }
                    final_reason_mapped = finish_map.get(final_finish_reason, "stop") if final_finish_reason else "stop"

                    # 第一个结束 chunk：包含 finish_reason，usage 为 null
                    finish_chunk = {
                        "id": request_id,
                        "object": "chat.completion.chunk",
                        "created": created_time,
                        "model": model,
                        "choices": [{
                            "index": 0,
                            "delta": {},
                            "finish_reason": final_reason_mapped
                        }],
                        "usage": None
                    }
                    yield f"data: {json.dumps(finish_chunk)}\n\n"
                    
                    # 第二个结束 chunk：choices 为空数组，包含完整 usage（严格 OpenAI 规范）
                    usage_chunk = {
                        "id": request_id,
                        "object": "chat.completion.chunk",
                        "created": created_time,
                        "model": model,
                        "choices": [],
                        "usage": {
                            "prompt_tokens": int(total_prompt_tokens),
                            "completion_tokens": int(total_completion_tokens),
                            "total_tokens": int(total_prompt_tokens + total_completion_tokens),
                            "input_tokens": int(total_prompt_tokens),
                            "output_tokens": int(total_completion_tokens),
                        }
                    }
                    yield f"data: {json.dumps(usage_chunk)}\n\n"
                    yield "data: [DONE]\n\n"
                    
            except httpx.TimeoutException as e:
                logger.error(f"[GeminiProvider] 流式请求超时: {e}")
                if oauth_credential_key:
                    await self._record_oauth_failure(oauth_credential_key, 0, str(e))
                elif api_key_credential:
                    await self._record_api_key_failure(api_key_credential, 0, str(e))
                # 流式响应中的超时错误：以 SSE 格式返回
                error_chunk = {
                    "id": f"chatcmpl-error-{str(uuid.uuid4())[:8]}",
                    "object": "chat.completion.chunk",
                    "created": int(time.time()),
                    "model": model,
                    "choices": [{
                        "index": 0,
                        "delta": {"content": f"[Error: Request timeout - {e}]"},
                        "finish_reason": "error"
                    }]
                }
                yield f"data: {json.dumps(error_chunk)}\n\n"
                yield "data: [DONE]\n\n"
            except httpx.RequestError as e:
                logger.error(f"[GeminiProvider] 流式请求网络错误: {e}")
                if oauth_credential_key:
                    await self._record_oauth_failure(oauth_credential_key, 0, str(e))
                elif api_key_credential:
                    await self._record_api_key_failure(api_key_credential, 0, str(e))
                # 流式响应中的网络错误：以 SSE 格式返回
                error_chunk = {
                    "id": f"chatcmpl-error-{str(uuid.uuid4())[:8]}",
                    "object": "chat.completion.chunk",
                    "created": int(time.time()),
                    "model": model,
                    "choices": [{
                        "index": 0,
                        "delta": {"content": f"[Error: Network error - {e}]"},
                        "finish_reason": "error"
                    }]
                }
                yield f"data: {json.dumps(error_chunk)}\n\n"
                yield "data: [DONE]\n\n"
            except Exception as e:
                logger.error(f"[GeminiProvider] 流式请求未知错误: {e}")
                if oauth_credential_key:
                    await self._record_oauth_failure(oauth_credential_key, 0, str(e))
                # 流式响应中的未知错误：以 SSE 格式返回
                error_chunk = {
                    "id": f"chatcmpl-error-{str(uuid.uuid4())[:8]}",
                    "object": "chat.completion.chunk",
                    "created": int(time.time()),
                    "model": model,
                    "choices": [{
                        "index": 0,
                        "delta": {"content": f"[Error: {e}]"},
                        "finish_reason": "error"
                    }]
                }
                yield f"data: {json.dumps(error_chunk)}\n\n"
                yield "data: [DONE]\n\n"
        
        # 记录流式响应用量
        await self._record_usage(
            model=model,
            prompt_tokens=total_prompt_tokens,
            completion_tokens=total_completion_tokens,
            request_id=request_id,
        )
    
    def _extract_error_message(self, response: httpx.Response) -> str:
        """
        从响应中提取错误信息
        
        Args:
            response: HTTP 响应对象
            
        Returns:
            错误信息字符串
        """
        # 记录完整响应体用于调试
        logger.warning(f"[GeminiProvider] 完整错误响应: {response.text}")
        
        try:
            error_data = response.json()
            
            # 处理列表格式的错误响应（Code Assist API）
            if isinstance(error_data, list):
                if error_data:
                    first_error = error_data[0]
                    if isinstance(first_error, dict):
                        error_info = first_error.get("error", first_error)
                        if isinstance(error_info, dict):
                            return error_info.get("message", str(first_error))
                        return str(error_info)
                    return str(first_error)
                return response.text or f"HTTP {response.status_code}"
            # 处理字典格式的错误响应（标准 Gemini API）
            elif isinstance(error_data, dict):
                error_info = error_data.get("error", {})
                if isinstance(error_info, dict):
                    return error_info.get("message", response.text)
                return str(error_info) or response.text
            else:
                return str(error_data) or response.text
                
        except (json.JSONDecodeError, KeyError, TypeError):
            return response.text or f"HTTP {response.status_code}"
    
    async def validate_token(self, token: str) -> bool:
        """
        验证 Gemini API Key 有效性
        
        通过调用 models 列表端点验证 API Key。
        
        Args:
            token: 要验证的 API Key
            
        Returns:
            bool: API Key 是否有效
        """
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(10.0, connect=5.0),
                proxy=self.config.proxy_url or None,
            ) as client:
                url = f"{self.config.base_url}/models?key={token}"
                response = await client.get(url)
                return response.status_code == 200
        except Exception as e:
            logger.warning(f"[GeminiProvider] Token 验证失败: {e}")
            return False
    
    async def test_credential(self, credential: str, credential_type: str) -> Dict[str, Any]:
        """
        测试 Gemini 凭证可用性

        支持多种凭证类型：
        - keys: API Key，通过调用 models 端点验证
        - oauth: OAuth refresh_token，通过尝试刷新 token 验证
        - oauth-web: Cookie 凭证（旧版，向后兼容）
        - oauth-web-b: Cookie 凭证（商业版 business.gemini.google）
        - oauth-web-c: Cookie 凭证（消费者版 gemini.google.com）

        Args:
            credential: 凭证值（API Key、refresh_token 或 SECURE_1PSID）
            credential_type: 凭证类型

        Returns:
            Dict 包含测试结果详情
        """
        if credential_type == "oauth":
            return await self._test_oauth_credential(credential)
        elif credential_type in ["oauth-web", "oauth-web-b", "oauth-web-c"]:
            return await self._test_oauth_web_credential(credential, credential_type)
        else:
            # API Key 测试
            return await self._test_api_key_credential(credential)
    
    async def _test_api_key_credential(self, api_key: str) -> Dict[str, Any]:
        """测试 Gemini API Key"""
        try:
            is_valid = await self.validate_token(api_key)
            if is_valid:
                return {
                    "success": True,
                    "message": "API Key 有效",
                    "data": {"valid": True}
                }
            else:
                return {
                    "success": False,
                    "message": "API Key 无效",
                    "data": {"valid": False, "error_type": "invalid", "error_code": "INVALID_API_KEY"}
                }
        except Exception as e:
            logger.error(f"[GeminiProvider] API Key 测试异常: {e}")
            return {
                "success": False,
                "message": f"测试失败: {str(e)}",
                "data": {"valid": False, "error_type": "unknown", "error_code": "TEST_ERROR"}
            }
    
    async def _test_oauth_credential(self, refresh_token: str) -> Dict[str, Any]:
        """
        测试 Gemini OAuth 凭证
        
        通过尝试刷新 token 来验证 refresh_token 是否有效
        """
        from app.services.oauth.gemini import GeminiOAuthService, OAuthConfig, OAuthException, mask_token
        
        service = GeminiOAuthService(OAuthConfig.get_default())
        
        try:
            # 尝试刷新 token
            token_info = await service.refresh_token(refresh_token)
            
            logger.debug(f"[GeminiProvider] OAuth 凭证测试成功: {mask_token(refresh_token)}")
            
            return {
                "success": True,
                "message": "凭证有效",
                "data": {
                    "valid": True,
                    "expires_at": token_info.expires_at,
                    "email": token_info.email,
                    "token_status": token_info.get_token_status()
                }
            }
        except OAuthException as e:
            logger.warning(f"[GeminiProvider] OAuth 凭证测试失败: {e.message}")
            
            is_permanent = e.details.get("is_permanent", False)
            
            return {
                "success": False,
                "message": f"凭证无效: {e.message}",
                "data": {
                    "valid": False,
                    "error_type": "expired" if is_permanent else "temporary",
                    "error_code": e.error_code
                }
            }
        except Exception as e:
            logger.error(f"[GeminiProvider] OAuth 凭证测试异常: {e}")
            return {
                "success": False,
                "message": f"测试失败: {str(e)}",
                "data": {
                    "valid": False,
                    "error_type": "unknown",
                    "error_code": "TEST_ERROR"
                }
            }

    async def _test_oauth_web_credential(self, credential_key: str, credential_type: str = "oauth-web") -> Dict[str, Any]:
        """
        测试 Gemini OAuth-Web 凭证 (Cookie 方式)

        通过尝试刷新 SNlM0e token 来验证凭证是否有效。
        credential_key 是 SECURE_1PSID 值 (消费者版) 或 SECURE_C_SES 值 (商业版)。

        Args:
            credential_key: SECURE_1PSID 值 (消费者版) 或 SECURE_C_SES 值 (商业版)
            credential_type: 凭证类型 (oauth-web, oauth-web-b, oauth-web-c)

        Returns:
            Dict 包含测试结果详情
        """
        from app.core.credential_manager import credential_manager as storage_manager
        from app.core.credential_storage import (
            PROVIDER_GEMINI, 
            CREDENTIAL_TYPE_OAUTH_WEB,
            CREDENTIAL_TYPE_OAUTH_WEB_B,
            CREDENTIAL_TYPE_OAUTH_WEB_C,
        )
        import json

        try:
            # 从存储获取完整凭证数据
            storage = storage_manager.get_storage()
            
            # 尝试从指定的凭证类型获取
            record = await storage.get_by_key(
                PROVIDER_GEMINI,
                credential_type,
                credential_key
            )
            
            # 如果没找到，尝试从旧的 oauth-web 类型获取（向后兼容）
            if not record and credential_type in [CREDENTIAL_TYPE_OAUTH_WEB_B, CREDENTIAL_TYPE_OAUTH_WEB_C]:
                record = await storage.get_by_key(
                    PROVIDER_GEMINI,
                    CREDENTIAL_TYPE_OAUTH_WEB,
                    credential_key
                )

            if not record:
                return {
                    "success": False,
                    "message": "凭证不存在",
                    "data": {"valid": False, "error_type": "not_found", "error_code": "CREDENTIAL_NOT_FOUND"}
                }

            # 解析凭证数据
            try:
                credential_data = json.loads(record.note) if record.note and record.note.startswith("{") else {}
            except json.JSONDecodeError:
                credential_data = {}

            # 商业版凭证测试
            if credential_type == CREDENTIAL_TYPE_OAUTH_WEB_B:
                return await self._test_business_web_credential(credential_key, credential_data)
            
            # 消费者版凭证测试
            return await self._test_consumer_web_credential(credential_key, credential_type, credential_data, record)

        except Exception as e:
            logger.error(f"[GeminiProvider] OAuth-Web 凭证测试异常: {e}")
            return {
                "success": False,
                "message": f"测试失败: {str(e)}",
                "data": {"valid": False, "error_type": "exception", "error_code": "TEST_EXCEPTION"}
            }
    
    async def _test_business_web_credential(self, credential_key: str, credential_data: Dict[str, Any]) -> Dict[str, Any]:
        """测试商业版 Web 凭证"""
        from app.services.providers.gemini.web_client import (
            GeminiBusinessWebClient,
            GeminiBusinessWebClientConfig,
            CookieExpiredError,
            GeminiWebError,
        )
        
        # 检查必需字段
        required_fields = ["SECURE_C_SES", "CSESIDX", "CONFIG_ID"]
        missing_fields = [f for f in required_fields if not credential_data.get(f)]
        
        if missing_fields:
            return {
                "success": False,
                "message": f"凭证数据不完整，缺少: {', '.join(missing_fields)}",
                "data": {"valid": False, "error_type": "incomplete", "error_code": "INCOMPLETE_CREDENTIAL"}
            }
        
        try:
            # 创建客户端并尝试获取 JWT
            config = GeminiBusinessWebClientConfig(
                secure_c_ses=credential_data.get("SECURE_C_SES", ""),
                csesidx=credential_data.get("CSESIDX", ""),
                config_id=credential_data.get("CONFIG_ID", ""),
                host_c_oses=credential_data.get("HOST_C_OSES", ""),
                timeout=30.0,
                debug=False,
            )
            
            client = GeminiBusinessWebClient(config)
            
            # 尝试刷新 JWT (这会验证凭证是否有效)
            import httpx
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(30.0, connect=10.0),
                follow_redirects=True,
                verify=False,
            ) as http_client:
                jwt = await client._refresh_jwt(http_client)
            
            if jwt:
                logger.debug(f"[GeminiProvider] 商业版 OAuth-Web 凭证测试成功: {credential_key[:20]}...")
                return {
                    "success": True,
                    "message": "凭证有效",
                    "data": {
                        "valid": True,
                        "jwt_obtained": True,
                        "version": "business",
                    }
                }
            else:
                return {
                    "success": False,
                    "message": "无法获取 JWT",
                    "data": {"valid": False, "error_type": "jwt_failed", "error_code": "JWT_FAILED"}
                }
                
        except CookieExpiredError as e:
            logger.warning(f"[GeminiProvider] 商业版凭证已过期: {e}")
            return {
                "success": False,
                "message": f"凭证已过期: {str(e)}",
                "data": {"valid": False, "error_type": "expired", "error_code": "COOKIE_EXPIRED"}
            }
        except GeminiWebError as e:
            logger.warning(f"[GeminiProvider] 商业版凭证测试失败: {e}")
            return {
                "success": False,
                "message": f"凭证无效: {str(e)}",
                "data": {"valid": False, "error_type": "invalid", "error_code": "CREDENTIAL_INVALID"}
            }
        except Exception as e:
            logger.error(f"[GeminiProvider] 商业版凭证测试异常: {e}")
            return {
                "success": False,
                "message": f"测试失败: {str(e)}",
                "data": {"valid": False, "error_type": "exception", "error_code": "TEST_EXCEPTION"}
            }
    
    async def _test_consumer_web_credential(
        self, 
        credential_key: str, 
        credential_type: str, 
        credential_data: Dict[str, Any],
        record: Any
    ) -> Dict[str, Any]:
        """测试消费者版 Web 凭证"""
        from app.services.oauth.gemini_web import (
            get_gemini_web_service_by_credential_type,
            GeminiWebCredential,
            GeminiWebOAuthException,
            mask_cookie,
        )
        from app.core.credential_manager import credential_manager as storage_manager
        from app.core.credential_storage import (
            PROVIDER_GEMINI, 
            CREDENTIAL_TYPE_OAUTH_WEB_B,
        )
        import json
        
        if not credential_data.get("FULL_COOKIE"):
            return {
                "success": False,
                "message": "凭证数据不完整",
                "data": {"valid": False, "error_type": "incomplete", "error_code": "INCOMPLETE_CREDENTIAL"}
            }

        try:
            # 创建凭证对象
            credential = GeminiWebCredential.from_dict(credential_data)

            # 根据凭证类型获取对应的服务
            service = get_gemini_web_service_by_credential_type(credential_type)
            updated_credential = await service.refresh_tokens(credential)

            version_name = "商业版" if credential_type == CREDENTIAL_TYPE_OAUTH_WEB_B else "消费者版"
            logger.debug(f"[GeminiProvider] OAuth-Web 凭证测试成功 ({version_name}): {mask_cookie(credential_key)}")

            # 更新存储的凭证数据
            storage = storage_manager.get_storage()
            await storage.update_note(
                PROVIDER_GEMINI,
                credential_type,
                credential_key,
                json.dumps(updated_credential.to_dict(), ensure_ascii=False)
            )

            return {
                "success": True,
                "message": "凭证有效",
                "data": {
                    "valid": True,
                    "snlm0e_updated": bool(updated_credential.snlm0e),
                    "models": updated_credential.models,
                    "version": updated_credential.version.value if hasattr(updated_credential.version, 'value') else str(updated_credential.version),
                }
            }

        except GeminiWebOAuthException as e:
            logger.warning(f"[GeminiProvider] OAuth-Web 凭证测试失败: {e.message}")
            return {
                "success": False,
                "message": f"凭证无效: {e.message}",
                "data": {
                    "valid": False,
                    "error_type": "expired",
                    "error_code": e.error_code
                }
            }
        except Exception as e:
            logger.error(f"[GeminiProvider] OAuth-Web 凭证测试异常: {e}")
            return {
                "success": False,
                "message": f"测试失败: {str(e)}",
                "data": {
                    "valid": False,
                    "error_type": "unknown",
                    "error_code": "TEST_ERROR"
                }
            }

    def supports_capability(self, capability: ProviderCapability) -> bool:
        """
        检查是否支持指定能力
        
        Args:
            capability: 要检查的能力
            
        Returns:
            bool: 是否支持
        """
        # Gemini 支持的能力
        supported = {
            ProviderCapability.CHAT,
            ProviderCapability.STREAMING,
            ProviderCapability.VISION,
        }
        return capability in supported


# 创建默认实例的工厂函数
def create_gemini_provider(config: GeminiConfig = None) -> GeminiProvider:
    """
    创建 GeminiProvider 实例
    
    Args:
        config: 可选的配置，如果为 None 则使用默认配置
        
    Returns:
        GeminiProvider 实例
    """
    return GeminiProvider(config)
