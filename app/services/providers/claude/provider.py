# app/services/providers/claude/provider.py
"""
Claude Provider 实现 - 将 OpenAI 格式请求转换为 Anthropic 格式

Requirements:
- 6.1: 实现 BaseProvider 接口
- 6.2: 支持模型: claude-3-opus, claude-3-sonnet, claude-3-haiku, claude-3.5-sonnet
- 6.3: 将 OpenAI 格式请求转换为 Anthropic 格式
- 6.4: 将 Anthropic 格式响应转换为 OpenAI 格式
- 6.5: 支持配置: api_key, base_url, max_tokens, timeout
- 6.6: 格式化 thinking/reasoning 内容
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
class ClaudeConfig(ProviderConfig):
    """
    Claude 特有配置
    
    继承自 ProviderConfig，添加 Claude 特有的配置项。
    
    Requirements: 6.5
    """
    # Claude 特有配置
    base_url: str = "https://api.anthropic.com"
    anthropic_version: str = "2023-06-01"
    max_tokens: int = 4096
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式（隐藏敏感信息）"""
        base = super().to_dict()
        base.update({
            "anthropic_version": self.anthropic_version,
            "max_tokens": self.max_tokens,
        })
        return base


class ClaudeProvider(BaseProvider):
    """
    Claude Provider 实现
    
    将 OpenAI 格式请求转换为 Anthropic 格式，并将响应转换回 OpenAI 格式。
    
    Requirements:
    - 6.1: 实现 BaseProvider 接口
    - 6.2: 支持所有主要 Claude 模型
    - 6.3: OpenAI → Anthropic 请求转换
    - 6.4: Anthropic → OpenAI 响应转换
    - 6.5: 支持完整配置选项
    - 6.6: 格式化 thinking/reasoning 内容
    """
    
    name = "claude"
    display_name = "Claude (Anthropic)"
    
    # 支持的模型列表
    # Requirements: 6.2
    MODELS = [
        ModelInfo(
            "claude-3-opus-20240229",
            "Claude 3 Opus",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            4096,
            200000
        ),
        ModelInfo(
            "claude-3-sonnet-20240229",
            "Claude 3 Sonnet",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            4096,
            200000
        ),
        ModelInfo(
            "claude-3-haiku-20240307",
            "Claude 3 Haiku",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            4096,
            200000
        ),
        ModelInfo(
            "claude-3-5-sonnet-20241022",
            "Claude 3.5 Sonnet",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            8192,
            200000,
            is_default=True
        ),
        ModelInfo(
            "claude-3-5-haiku-20241022",
            "Claude 3.5 Haiku",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            8192,
            200000
        ),
    ]
    
    def __init__(self, config: ClaudeConfig = None):
        """
        初始化 ClaudeProvider
        
        Args:
            config: Claude 配置，如果为 None 则使用默认配置
        """
        if config is None:
            config = ClaudeConfig(enabled=False)
        
        super().__init__(config)
        self.config: ClaudeConfig = config
        logger.info(f"[ClaudeProvider] 初始化完成，启用状态: {self._enabled}")
    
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
                model=f"claude/{model}",
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                request_id=request_id,
            )
        except Exception as e:
            logger.warning(f"[ClaudeProvider] 记录用量失败: {e}")
    
    @property
    def supported_models(self) -> List[ModelInfo]:
        """
        返回支持的模型列表
        
        Requirements: 6.2
        """
        return self.MODELS
    
    @property
    def config_schema(self) -> Dict[str, Any]:
        """
        返回配置 JSON Schema，用于前端动态渲染表单
        
        Requirements: 6.5
        """
        return {
            "type": "object",
            "properties": {
                "enabled": {
                    "type": "boolean",
                    "title": "启用",
                    "default": False,
                    "description": "是否启用 Claude Provider"
                },
                "api_key": {
                    "type": "string",
                    "title": "API Key",
                    "format": "password",
                    "description": "Anthropic API Key (sk-ant-...)"
                },
                "base_url": {
                    "type": "string",
                    "title": "Base URL",
                    "default": "https://api.anthropic.com",
                    "description": "Anthropic API 基础 URL"
                },
                "max_tokens": {
                    "type": "integer",
                    "title": "默认 Max Tokens",
                    "default": 4096,
                    "description": "默认最大输出 token 数"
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
        
        Claude 需要 api_key 才能启用。
        
        Returns:
            bool: Provider 是否可用
        """
        return self._enabled and bool(self.config.api_key)
    
    def _get_headers(self) -> Dict[str, str]:
        """
        获取请求头
        
        Returns:
            请求头字典
        """
        return {
            "x-api-key": self.config.api_key,
            "anthropic-version": self.config.anthropic_version,
            "Content-Type": "application/json",
        }
    
    def _get_client_kwargs(self) -> Dict[str, Any]:
        """
        获取 httpx 客户端参数
        
        Returns:
            客户端参数字典
        """
        kwargs = {
            "base_url": self.config.base_url,
            "timeout": httpx.Timeout(self.config.timeout, connect=30.0),
        }
        
        if self.config.proxy_url:
            kwargs["proxy"] = self.config.proxy_url
        
        return kwargs

    def _transform_request(self, request: Dict[str, Any]) -> Dict[str, Any]:
        """
        将 OpenAI 格式请求转换为 Anthropic 格式
        
        Requirements: 6.3
        
        Args:
            request: OpenAI 格式的请求体
            
        Returns:
            Anthropic 格式的请求体
        """
        messages = request.get("messages", [])
        system_prompt = ""
        anthropic_messages = []
        
        for msg in messages:
            role = msg.get("role")
            content = msg.get("content")
            
            if role == "system":
                # 系统消息提取为单独的 system 字段
                if isinstance(content, str):
                    system_prompt = content
                elif isinstance(content, list):
                    # 处理多部分内容
                    text_parts = [p.get("text", "") for p in content if p.get("type") == "text"]
                    system_prompt = "\n".join(text_parts)
            else:
                # 转换消息角色
                anthropic_role = "user" if role == "user" else "assistant"
                
                # 转换消息内容
                anthropic_content = self._transform_content(content)
                
                anthropic_messages.append({
                    "role": anthropic_role,
                    "content": anthropic_content
                })
        
        # 构建 Anthropic 请求
        anthropic_request = {
            "model": request.get("model"),
            "max_tokens": request.get("max_tokens", self.config.max_tokens),
            "messages": anthropic_messages,
        }
        
        # 添加系统提示（如果有）
        if system_prompt:
            anthropic_request["system"] = system_prompt
        
        # 转换其他参数
        if "temperature" in request:
            anthropic_request["temperature"] = request["temperature"]
        
        if "top_p" in request:
            anthropic_request["top_p"] = request["top_p"]
        
        if "stop" in request:
            stop = request["stop"]
            if isinstance(stop, str):
                anthropic_request["stop_sequences"] = [stop]
            elif isinstance(stop, list):
                anthropic_request["stop_sequences"] = stop
        
        return anthropic_request
    
    def _transform_content(self, content: Any) -> Any:
        """
        转换消息内容格式
        
        Args:
            content: OpenAI 格式的内容
            
        Returns:
            Anthropic 格式的内容
        """
        if isinstance(content, str):
            return content
        
        if isinstance(content, list):
            anthropic_content = []
            for part in content:
                part_type = part.get("type")
                
                if part_type == "text":
                    anthropic_content.append({
                        "type": "text",
                        "text": part.get("text", "")
                    })
                elif part_type == "image_url":
                    # 转换图片格式
                    image_url = part.get("image_url", {})
                    url = image_url.get("url", "")
                    
                    if url.startswith("data:"):
                        # Base64 编码的图片
                        # 格式: data:image/jpeg;base64,/9j/4AAQ...
                        media_type, base64_data = self._parse_data_url(url)
                        anthropic_content.append({
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": media_type,
                                "data": base64_data
                            }
                        })
                    else:
                        # URL 格式的图片 - Anthropic 也支持 URL
                        anthropic_content.append({
                            "type": "image",
                            "source": {
                                "type": "url",
                                "url": url
                            }
                        })
            
            return anthropic_content
        
        return content
    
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
        将 Anthropic 响应转换为 OpenAI 格式
        
        Requirements: 6.4
        
        Args:
            response: Anthropic 格式的响应
            
        Returns:
            OpenAI 格式的响应
        """
        # 提取内容
        content_blocks = response.get("content", [])
        text_content = ""
        thinking_content = ""
        
        for block in content_blocks:
            block_type = block.get("type")
            if block_type == "text":
                text_content += block.get("text", "")
            elif block_type == "thinking":
                # Requirements: 6.6 - 格式化 thinking 内容
                thinking_content += block.get("thinking", "")
        
        # 如果有 thinking 内容，添加到响应中
        # Requirements: 6.6
        final_content = text_content
        if thinking_content:
            final_content = f"<thinking>\n{thinking_content}\n</thinking>\n\n{text_content}"
        
        # 映射 stop_reason 到 finish_reason
        stop_reason = response.get("stop_reason", "stop")
        finish_reason_map = {
            "end_turn": "stop",
            "stop_sequence": "stop",
            "max_tokens": "length",
            "tool_use": "tool_calls",
        }
        finish_reason = finish_reason_map.get(stop_reason, "stop")
        
        # 构建 OpenAI 格式响应
        return {
            "id": f"chatcmpl-{response.get('id', str(uuid.uuid4())[:8])}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": response.get("model", ""),
            "choices": [{
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": final_content
                },
                "finish_reason": finish_reason
            }],
            "usage": {
                "prompt_tokens": response.get("usage", {}).get("input_tokens", 0),
                "completion_tokens": response.get("usage", {}).get("output_tokens", 0),
                "total_tokens": (
                    response.get("usage", {}).get("input_tokens", 0) +
                    response.get("usage", {}).get("output_tokens", 0)
                )
            }
        }

    def _transform_stream_chunk(self, event_type: str, data: Dict) -> Optional[str]:
        """
        转换流式响应块为 OpenAI SSE 格式
        
        Requirements: 6.4
        
        Args:
            event_type: Anthropic 事件类型
            data: 事件数据
            
        Returns:
            OpenAI SSE 格式的字符串，或 None 如果应该跳过
        """
        if event_type == "message_start":
            # 消息开始
            message = data.get("message", {})
            chunk = {
                "id": f"chatcmpl-{message.get('id', str(uuid.uuid4())[:8])}",
                "object": "chat.completion.chunk",
                "created": int(time.time()),
                "model": message.get("model", ""),
                "choices": [{
                    "index": 0,
                    "delta": {"role": "assistant", "content": ""},
                    "finish_reason": None
                }]
            }
            return f"data: {json.dumps(chunk)}\n\n"
        
        elif event_type == "content_block_start":
            # 内容块开始
            content_block = data.get("content_block", {})
            if content_block.get("type") == "thinking":
                # 开始 thinking 块
                chunk = {
                    "id": f"chatcmpl-{str(uuid.uuid4())[:8]}",
                    "object": "chat.completion.chunk",
                    "created": int(time.time()),
                    "model": "",
                    "choices": [{
                        "index": 0,
                        "delta": {"content": "<thinking>\n"},
                        "finish_reason": None
                    }]
                }
                return f"data: {json.dumps(chunk)}\n\n"
            return None
        
        elif event_type == "content_block_delta":
            # 内容增量
            delta = data.get("delta", {})
            delta_type = delta.get("type")
            
            text = ""
            if delta_type == "text_delta":
                text = delta.get("text", "")
            elif delta_type == "thinking_delta":
                text = delta.get("thinking", "")
            
            if text:
                chunk = {
                    "id": f"chatcmpl-{str(uuid.uuid4())[:8]}",
                    "object": "chat.completion.chunk",
                    "created": int(time.time()),
                    "model": "",
                    "choices": [{
                        "index": 0,
                        "delta": {"content": text},
                        "finish_reason": None
                    }]
                }
                return f"data: {json.dumps(chunk)}\n\n"
            return None
        
        elif event_type == "content_block_stop":
            # 内容块结束
            # 检查是否是 thinking 块结束
            return None
        
        elif event_type == "message_delta":
            # 消息增量（通常包含 stop_reason）
            delta = data.get("delta", {})
            stop_reason = delta.get("stop_reason")
            
            if stop_reason:
                finish_reason_map = {
                    "end_turn": "stop",
                    "stop_sequence": "stop",
                    "max_tokens": "length",
                    "tool_use": "tool_calls",
                }
                finish_reason = finish_reason_map.get(stop_reason, "stop")
                
                chunk = {
                    "id": f"chatcmpl-{str(uuid.uuid4())[:8]}",
                    "object": "chat.completion.chunk",
                    "created": int(time.time()),
                    "model": "",
                    "choices": [{
                        "index": 0,
                        "delta": {},
                        "finish_reason": finish_reason
                    }]
                }
                return f"data: {json.dumps(chunk)}\n\n"
            return None
        
        elif event_type == "message_stop":
            # 消息结束
            return "data: [DONE]\n\n"
        
        return None
    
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
            error_type = error_info.get("type", "api_error")
        except (json.JSONDecodeError, KeyError):
            message = response.text or f"HTTP {status_code}"
            error_type = "api_error"
        
        # 映射 HTTP 状态码到 ProviderErrorCode
        if status_code == 401:
            provider_error_code = ProviderErrorCode.AUTH_FAILED
        elif status_code == 429:
            provider_error_code = ProviderErrorCode.RATE_LIMITED
        elif status_code == 404:
            provider_error_code = ProviderErrorCode.MODEL_NOT_FOUND
        elif status_code == 400:
            provider_error_code = ProviderErrorCode.INVALID_REQUEST
        elif status_code >= 500:
            provider_error_code = ProviderErrorCode.PROVIDER_ERROR
        else:
            provider_error_code = ProviderErrorCode.PROVIDER_ERROR
        
        # 提取 retry-after 头（如果有）
        details = {"status": status_code}
        if "retry-after" in response.headers:
            details["retry_after"] = int(response.headers["retry-after"])
        if error_type:
            details["anthropic_error_type"] = error_type
        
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
        
        将 OpenAI 格式请求转换为 Anthropic 格式，发送请求，
        然后将响应转换回 OpenAI 格式。
        
        Requirements: 6.3, 6.4
        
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
                message="Claude Provider is not enabled or API key is missing",
                error_code=ProviderErrorCode.PROVIDER_DISABLED,
                provider=self.name,
            )
        
        # 移除内部使用的字段
        request.pop("_provider", None)
        
        # 转换请求格式
        anthropic_request = self._transform_request(request)
        anthropic_request["stream"] = stream
        
        logger.debug(f"[ClaudeProvider] 处理请求，模型: {request.get('model')}, 流式: {stream}")
        
        try:
            async with httpx.AsyncClient(**self._get_client_kwargs()) as client:
                headers = self._get_headers()
                
                if stream:
                    return self._stream_response(client, anthropic_request, headers)
                else:
                    response = await client.post(
                        "/v1/messages",
                        json=anthropic_request,
                        headers=headers,
                    )
                    
                    if response.status_code != 200:
                        self._handle_error_response(response)
                    
                    # 转换响应格式
                    result = self._transform_response(response.json())
                    
                    # 记录用量
                    usage = result.get("usage", {})
                    request_id = f"claude-{result.get('id', str(uuid.uuid4())[:8])}"
                    await self._record_usage(
                        model=request.get("model", "claude"),
                        prompt_tokens=usage.get("prompt_tokens", 0),
                        completion_tokens=usage.get("completion_tokens", 0),
                        request_id=request_id,
                    )
                    
                    return result
                    
        except ProviderException:
            raise
        except httpx.TimeoutException as e:
            logger.error(f"[ClaudeProvider] 请求超时: {e}")
            raise ProviderException(
                message=f"Request timeout: {e}",
                error_code=ProviderErrorCode.TIMEOUT_ERROR,
                provider=self.name,
            )
        except httpx.RequestError as e:
            logger.error(f"[ClaudeProvider] 网络错误: {e}")
            raise ProviderException(
                message=f"Network error: {e}",
                error_code=ProviderErrorCode.NETWORK_ERROR,
                provider=self.name,
            )
        except Exception as e:
            logger.error(f"[ClaudeProvider] 未知错误: {e}")
            raise ProviderException(
                message=f"Unexpected error: {e}",
                error_code=ProviderErrorCode.PROVIDER_ERROR,
                provider=self.name,
            )
    
    async def _stream_response(
        self,
        client: httpx.AsyncClient,
        request: Dict[str, Any],
        headers: Dict[str, str],
    ) -> AsyncGenerator[str, None]:
        """
        处理流式响应
        
        Requirements: 6.4
        
        Args:
            client: HTTP 客户端
            request: Anthropic 格式的请求体
            headers: 请求头
            
        Yields:
            OpenAI SSE 格式的响应行
        """
        # 用量统计变量
        total_input_tokens = 0
        total_output_tokens = 0
        model_name = request.get("model", "claude")
        request_id = f"claude-stream-{str(uuid.uuid4())[:8]}"
        
        async with client.stream(
            "POST",
            "/v1/messages",
            json=request,
            headers=headers,
        ) as response:
            if response.status_code != 200:
                # 读取完整响应以获取错误信息
                await response.aread()
                self._handle_error_response(response)
            
            current_event_type = None
            
            async for line in response.aiter_lines():
                line = line.strip()
                
                if not line:
                    continue
                
                if line.startswith("event:"):
                    current_event_type = line[6:].strip()
                elif line.startswith("data:"):
                    data_str = line[5:].strip()
                    
                    if data_str and current_event_type:
                        try:
                            data = json.loads(data_str)
                            
                            # 提取用量信息
                            if current_event_type == "message_start":
                                message = data.get("message", {})
                                usage = message.get("usage", {})
                                total_input_tokens = usage.get("input_tokens", 0)
                            elif current_event_type == "message_delta":
                                usage = data.get("usage", {})
                                total_output_tokens = usage.get("output_tokens", 0)
                            
                            chunk = self._transform_stream_chunk(current_event_type, data)
                            if chunk:
                                yield chunk
                        except json.JSONDecodeError:
                            logger.warning(f"[ClaudeProvider] 无法解析 SSE 数据: {data_str}")
        
        # 记录流式响应用量
        await self._record_usage(
            model=model_name,
            prompt_tokens=total_input_tokens,
            completion_tokens=total_output_tokens,
            request_id=request_id,
        )
    
    async def validate_token(self, token: str) -> bool:
        """
        验证 Claude API Key 有效性
        
        Anthropic 没有专门的验证端点，尝试发送最小请求来验证。
        
        Args:
            token: 要验证的 API Key
            
        Returns:
            bool: API Key 是否有效
        """
        try:
            async with httpx.AsyncClient(
                base_url=self.config.base_url,
                timeout=httpx.Timeout(10.0, connect=5.0),
                proxy=self.config.proxy_url or None,
            ) as client:
                # 发送一个最小的请求来验证 API Key
                response = await client.post(
                    "/v1/messages",
                    headers={
                        "x-api-key": token,
                        "anthropic-version": self.config.anthropic_version,
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": "claude-3-haiku-20240307",
                        "max_tokens": 1,
                        "messages": [{"role": "user", "content": "hi"}]
                    }
                )
                # 如果返回 200 或 400（请求格式问题但认证成功），则认为 token 有效
                # 401 表示认证失败
                return response.status_code != 401
        except Exception as e:
            logger.warning(f"[ClaudeProvider] Token 验证失败: {e}")
            return False
    
    def supports_capability(self, capability: ProviderCapability) -> bool:
        """
        检查是否支持指定能力
        
        Args:
            capability: 要检查的能力
            
        Returns:
            bool: 是否支持
        """
        # Claude 支持的能力
        supported = {
            ProviderCapability.CHAT,
            ProviderCapability.STREAMING,
            ProviderCapability.VISION,
        }
        return capability in supported


# 创建默认实例的工厂函数
def create_claude_provider(config: ClaudeConfig = None) -> ClaudeProvider:
    """
    创建 ClaudeProvider 实例
    
    Args:
        config: 可选的配置，如果为 None 则使用默认配置
        
    Returns:
        ClaudeProvider 实例
    """
    return ClaudeProvider(config)
