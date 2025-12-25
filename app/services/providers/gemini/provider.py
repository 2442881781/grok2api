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


@dataclass
class GeminiConfig(ProviderConfig):
    """
    Gemini 特有配置
    
    继承自 ProviderConfig，添加 Gemini 特有的配置项。
    
    Requirements: 7.5
    """
    # Gemini 特有配置
    base_url: str = "https://generativelanguage.googleapis.com/v1beta"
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
    
    # 支持的模型列表
    # Requirements: 7.2
    MODELS = [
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
        ModelInfo(
            "gemini-1.5-pro",
            "Gemini 1.5 Pro",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            8192,
            1048576,
            is_default=True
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
        ModelInfo(
            "gemini-2.0-flash-exp",
            "Gemini 2.0 Flash (Experimental)",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            8192,
            1048576
        ),
    ]
    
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
    
    def is_enabled(self) -> bool:
        """
        检查 Provider 是否启用
        
        Gemini 需要 api_key 才能启用。
        
        Returns:
            bool: Provider 是否可用
        """
        return self._enabled and bool(self.config.api_key)
    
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
    
    def _get_api_url(self, model: str, stream: bool = False) -> str:
        """
        获取 API URL
        
        Args:
            model: 模型名称
            stream: 是否流式
            
        Returns:
            完整的 API URL
        """
        action = "streamGenerateContent" if stream else "generateContent"
        return f"{self.config.base_url}/models/{model}:{action}?key={self.config.api_key}"

    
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
                    "model": "",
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
                        "total_tokens": 0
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
            "model": response.get("modelVersion", ""),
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
                "total_tokens": prompt_tokens + completion_tokens
            }
        }

    def _transform_stream_chunk(self, data: Dict) -> Optional[str]:
        """
        转换流式响应块为 OpenAI SSE 格式
        
        Requirements: 7.4
        
        Args:
            data: Gemini 流式响应数据
            
        Returns:
            OpenAI SSE 格式的字符串，或 None 如果应该跳过
        """
        candidates = data.get("candidates", [])
        
        if not candidates:
            # 检查是否被安全过滤阻止
            prompt_feedback = data.get("promptFeedback", {})
            block_reason = prompt_feedback.get("blockReason")
            
            if block_reason:
                chunk = {
                    "id": f"chatcmpl-{str(uuid.uuid4())[:8]}",
                    "object": "chat.completion.chunk",
                    "created": int(time.time()),
                    "model": "",
                    "choices": [{
                        "index": 0,
                        "delta": {"content": f"[Content blocked: {block_reason}]"},
                        "finish_reason": "content_filter"
                    }]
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
            "id": f"chatcmpl-{str(uuid.uuid4())[:8]}",
            "object": "chat.completion.chunk",
            "created": int(time.time()),
            "model": "",
            "choices": [{
                "index": 0,
                "delta": {"content": text_content} if text_content else {},
                "finish_reason": finish_reason
            }]
        }
        
        return f"data: {json.dumps(chunk)}\n\n"

    
    def _handle_error_response(self, response: httpx.Response) -> None:
        """
        处理错误响应
        
        Args:
            response: HTTP 响应对象
            
        Raises:
            ProviderException: 包含错误详情的异常
        """
        status_code = response.status_code
        
        try:
            error_data = response.json()
            error_info = error_data.get("error", {})
            message = error_info.get("message", response.text)
            error_status = error_info.get("status", "UNKNOWN")
        except (json.JSONDecodeError, KeyError):
            message = response.text or f"HTTP {status_code}"
            error_status = "UNKNOWN"
        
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
    
    async def chat_completion(
        self,
        request: Dict[str, Any],
        stream: bool = False
    ) -> Union[AsyncGenerator[str, None], Dict]:
        """
        执行聊天补全请求
        
        将 OpenAI 格式请求转换为 Gemini 格式，发送请求，
        然后将响应转换回 OpenAI 格式。
        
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
                message="Gemini Provider is not enabled or API key is missing",
                error_code=ProviderErrorCode.PROVIDER_DISABLED,
                provider=self.name,
            )
        
        # 获取模型名称
        model = request.get("model", "gemini-1.5-pro")
        
        # 移除内部使用的字段
        request.pop("_provider", None)
        
        # 转换请求格式
        gemini_request = self._transform_request(request)
        
        logger.debug(f"[GeminiProvider] 处理请求，模型: {model}, 流式: {stream}")
        
        try:
            async with httpx.AsyncClient(**self._get_client_kwargs()) as client:
                url = self._get_api_url(model, stream)
                headers = {"Content-Type": "application/json"}
                
                if stream:
                    return self._stream_response(client, url, gemini_request, headers, model)
                else:
                    response = await client.post(
                        url,
                        json=gemini_request,
                        headers=headers,
                    )
                    
                    if response.status_code != 200:
                        self._handle_error_response(response)
                    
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
            raise ProviderException(
                message=f"Request timeout: {e}",
                error_code=ProviderErrorCode.TIMEOUT_ERROR,
                provider=self.name,
            )
        except httpx.RequestError as e:
            logger.error(f"[GeminiProvider] 网络错误: {e}")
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
    
    async def _stream_response(
        self,
        client: httpx.AsyncClient,
        url: str,
        request: Dict[str, Any],
        headers: Dict[str, str],
        model: str = "gemini-1.5-pro",
    ) -> AsyncGenerator[str, None]:
        """
        处理流式响应
        
        Requirements: 7.4
        
        Args:
            client: HTTP 客户端
            url: API URL
            request: Gemini 格式的请求体
            headers: 请求头
            model: 模型名称
            
        Yields:
            OpenAI SSE 格式的响应行
        """
        # 用量统计变量
        total_prompt_tokens = 0
        total_completion_tokens = 0
        request_id = f"gemini-stream-{str(uuid.uuid4())[:8]}"
        
        # 添加 alt=sse 参数以获取 SSE 格式
        if "?" in url:
            url += "&alt=sse"
        else:
            url += "?alt=sse"
        
        async with client.stream(
            "POST",
            url,
            json=request,
            headers=headers,
        ) as response:
            if response.status_code != 200:
                # 读取完整响应以获取错误信息
                await response.aread()
                self._handle_error_response(response)
            
            async for line in response.aiter_lines():
                line = line.strip()
                
                if not line:
                    continue
                
                if line.startswith("data:"):
                    data_str = line[5:].strip()
                    
                    if data_str and data_str != "[DONE]":
                        try:
                            data = json.loads(data_str)
                            
                            # 提取用量信息
                            usage_metadata = data.get("usageMetadata", {})
                            if usage_metadata:
                                total_prompt_tokens = usage_metadata.get("promptTokenCount", total_prompt_tokens)
                                total_completion_tokens = usage_metadata.get("candidatesTokenCount", total_completion_tokens)
                            
                            chunk = self._transform_stream_chunk(data)
                            if chunk:
                                yield chunk
                        except json.JSONDecodeError:
                            logger.warning(f"[GeminiProvider] 无法解析 SSE 数据: {data_str}")
            
            # 发送结束标记
            yield "data: [DONE]\n\n"
        
        # 记录流式响应用量
        await self._record_usage(
            model=model,
            prompt_tokens=total_prompt_tokens,
            completion_tokens=total_completion_tokens,
            request_id=request_id,
        )
    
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
