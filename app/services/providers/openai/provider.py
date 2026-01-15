# app/services/providers/openai/provider.py
"""
OpenAI Provider 实现 - 直接透传 OpenAI API 请求

Requirements:
- 5.1: 实现 BaseProvider 接口
- 5.2: 支持模型: gpt-4, gpt-4-turbo, gpt-4o, gpt-3.5-turbo, o1, o1-mini
- 5.3: 支持配置: api_key, base_url, organization_id, timeout
- 5.4: 处理 OpenAI 特定的速率限制和错误响应
- 5.5: 直接透传请求，最小化转换
- 5.6: 支持视觉能力的模型
"""

from typing import Dict, List, Any, AsyncGenerator, Union, Optional
from dataclasses import dataclass
import httpx
import json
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
class OpenAIConfig(ProviderConfig):
    """
    OpenAI 特有配置
    
    继承自 ProviderConfig，添加 OpenAI 特有的配置项。
    
    Requirements: 5.3
    """
    # OpenAI 特有配置
    organization_id: str = ""
    base_url: str = "https://api.openai.com/v1"
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式（隐藏敏感信息）"""
        base = super().to_dict()
        base.update({
            "organization_id": self.organization_id,
            "base_url": self.base_url,
        })
        return base


class OpenAIProvider(BaseProvider):
    """
    OpenAI Provider 实现
    
    直接透传 OpenAI API 请求，最小化转换。
    
    Requirements:
    - 5.1: 实现 BaseProvider 接口
    - 5.2: 支持所有主要 OpenAI 模型
    - 5.3: 支持完整配置选项
    - 5.4: 处理速率限制和错误
    - 5.5: 直接透传请求
    - 5.6: 支持视觉能力
    """
    
    name = "openai"
    display_name = "OpenAI"
    
    # 支持的模型列表
    # Requirements: 5.2
    MODELS = [
        ModelInfo(
            "gpt-4",
            "GPT-4",
            [ProviderCapability.CHAT, ProviderCapability.STREAMING],
            8192,
            8192
        ),
        ModelInfo(
            "gpt-4-turbo",
            "GPT-4 Turbo",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            4096,
            128000
        ),
        ModelInfo(
            "gpt-4o",
            "GPT-4o",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            4096,
            128000,
            is_default=True
        ),
        ModelInfo(
            "gpt-4o-mini",
            "GPT-4o Mini",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            16384,
            128000
        ),
        ModelInfo(
            "gpt-3.5-turbo",
            "GPT-3.5 Turbo",
            [ProviderCapability.CHAT, ProviderCapability.STREAMING],
            4096,
            16385
        ),
        ModelInfo(
            "o1",
            "O1",
            [ProviderCapability.CHAT, ProviderCapability.REASONING, ProviderCapability.STREAMING],
            100000,
            200000
        ),
        ModelInfo(
            "o1-mini",
            "O1 Mini",
            [ProviderCapability.CHAT, ProviderCapability.REASONING, ProviderCapability.STREAMING],
            65536,
            128000
        ),
        ModelInfo(
            "o1-preview",
            "O1 Preview",
            [ProviderCapability.CHAT, ProviderCapability.REASONING, ProviderCapability.STREAMING],
            32768,
            128000
        ),
    ]
    
    def __init__(self, config: OpenAIConfig = None):
        """
        初始化 OpenAIProvider
        
        Args:
            config: OpenAI 配置，如果为 None 则使用默认配置
        """
        if config is None:
            config = OpenAIConfig(enabled=False)
        
        super().__init__(config)
        self.config: OpenAIConfig = config
        logger.info(f"[OpenAIProvider] 初始化完成，启用状态: {self._enabled}")
    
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
                model=f"openai/{model}",
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                request_id=request_id,
            )
        except Exception as e:
            logger.warning(f"[OpenAIProvider] 记录用量失败: {e}")
    
    async def _get_credential_by_key(self, credential_key: str) -> Optional[str]:
        """
        根据凭证 key 获取凭证信息
        
        Args:
            credential_key: 凭证 key (API Key)
            
        Returns:
            API Key 字符串，或 None 如果不存在
        """
        try:
            from app.core.credential_manager import credential_manager as storage_manager
            
            storage = storage_manager.get_storage()
            
            # OpenAI 只支持 API Key 类型
            record = await storage.get_by_key("openai", "keys", credential_key)
            if record:
                return credential_key
            
            return None
            
        except Exception as e:
            logger.error(f"[OpenAIProvider] 根据 key 获取凭证失败: {e}")
            return None
    
    @property
    def supported_models(self) -> List[ModelInfo]:
        """
        返回支持的模型列表
        
        Requirements: 5.2
        """
        return self.MODELS
    
    @property
    def config_schema(self) -> Dict[str, Any]:
        """
        返回配置 JSON Schema，用于前端动态渲染表单
        
        Requirements: 5.3
        """
        return {
            "type": "object",
            "properties": {
                "enabled": {
                    "type": "boolean",
                    "title": "启用",
                    "default": False,
                    "description": "是否启用 OpenAI Provider"
                },
                "api_key": {
                    "type": "string",
                    "title": "API Key",
                    "format": "password",
                    "description": "OpenAI API Key (sk-...)"
                },
                "base_url": {
                    "type": "string",
                    "title": "Base URL",
                    "default": "https://api.openai.com/v1",
                    "description": "OpenAI API 基础 URL，可用于代理或兼容 API"
                },
                "organization_id": {
                    "type": "string",
                    "title": "Organization ID",
                    "description": "OpenAI 组织 ID（可选）"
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
        
        OpenAI 需要 api_key 才能启用。
        
        Returns:
            bool: Provider 是否可用
        """
        return self._enabled and bool(self.config.api_key)
    
    def _get_headers(self, api_key: str = None) -> Dict[str, str]:
        """
        获取请求头
        
        Args:
            api_key: 可选的 API Key，如果不提供则使用配置中的
        
        Returns:
            请求头字典
        """
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        
        if self.config.organization_id:
            headers["OpenAI-Organization"] = self.config.organization_id
        
        return headers
    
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
    
    def _handle_error_response(self, response: httpx.Response) -> None:
        """
        处理错误响应
        
        Requirements: 5.4
        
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
            error_code = error_info.get("code")
        except (json.JSONDecodeError, KeyError):
            message = response.text or f"HTTP {status_code}"
            error_type = "api_error"
            error_code = None
        
        # 映射 HTTP 状态码到 ProviderErrorCode
        if status_code == 401:
            provider_error_code = ProviderErrorCode.AUTH_FAILED
        elif status_code == 429:
            provider_error_code = ProviderErrorCode.RATE_LIMITED
        elif status_code == 404:
            provider_error_code = ProviderErrorCode.MODEL_NOT_FOUND
        elif status_code >= 500:
            provider_error_code = ProviderErrorCode.PROVIDER_ERROR
        else:
            provider_error_code = ProviderErrorCode.INVALID_REQUEST
        
        # 提取 retry-after 头（如果有）
        details = {"status": status_code}
        if "retry-after" in response.headers:
            details["retry_after"] = int(response.headers["retry-after"])
        if error_code:
            details["openai_error_code"] = error_code
        if error_type:
            details["openai_error_type"] = error_type
        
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
        
        直接透传到 OpenAI API，最小化转换。
        
        Requirements: 5.5
        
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
                message="OpenAI Provider is not enabled or API key is missing",
                error_code=ProviderErrorCode.PROVIDER_DISABLED,
                provider=self.name,
            )
        
        # 设置流式标志
        request["stream"] = stream
        
        # 移除内部使用的字段
        request.pop("_provider", None)
        specified_credential = request.pop("_credential", None)
        
        # 如果指定了凭证，使用指定的凭证
        api_key = self.config.api_key
        if specified_credential:
            credential = await self._get_credential_by_key(specified_credential)
            if credential:
                api_key = credential
                logger.debug(f"[OpenAIProvider] 使用指定凭证: {specified_credential[:10]}...")
            else:
                logger.warning(f"[OpenAIProvider] 指定凭证不存在: {specified_credential[:10]}..., 使用默认配置")
        
        logger.debug(f"[OpenAIProvider] 处理请求，模型: {request.get('model')}, 流式: {stream}")
        
        try:
            async with httpx.AsyncClient(**self._get_client_kwargs()) as client:
                headers = self._get_headers(api_key)
                
                if stream:
                    return self._stream_response(client, request, headers)
                else:
                    response = await client.post(
                        "/chat/completions",
                        json=request,
                        headers=headers,
                    )
                    
                    if response.status_code != 200:
                        self._handle_error_response(response)
                    
                    result = response.json()
                    
                    # 记录用量
                    usage = result.get("usage", {})
                    request_id = f"openai-{result.get('id', str(uuid.uuid4())[:8])}"
                    await self._record_usage(
                        model=request.get("model", "openai"),
                        prompt_tokens=usage.get("prompt_tokens", 0),
                        completion_tokens=usage.get("completion_tokens", 0),
                        request_id=request_id,
                    )
                    
                    return result
                    
        except ProviderException:
            raise
        except httpx.TimeoutException as e:
            logger.error(f"[OpenAIProvider] 请求超时: {e}")
            raise ProviderException(
                message=f"Request timeout: {e}",
                error_code=ProviderErrorCode.TIMEOUT_ERROR,
                provider=self.name,
            )
        except httpx.RequestError as e:
            logger.error(f"[OpenAIProvider] 网络错误: {e}")
            raise ProviderException(
                message=f"Network error: {e}",
                error_code=ProviderErrorCode.NETWORK_ERROR,
                provider=self.name,
            )
        except Exception as e:
            logger.error(f"[OpenAIProvider] 未知错误: {e}")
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
        
        Requirements: 5.5
        
        Args:
            client: HTTP 客户端
            request: 请求体
            headers: 请求头
            
        Yields:
            SSE 格式的响应行
        """
        # 估算输入 token 数（基于消息内容长度）
        messages = request.get("messages", [])
        input_content_length = sum(
            len(str(msg.get("content", ""))) for msg in messages
        )
        estimated_input_tokens = input_content_length // 3
        
        # 尝试启用 include_usage 以获取真实用量 (OpenAI 兼容 API)
        # 注意: 某些不完全兼容的 API 可能会因为这个参数报错，所以我们小心处理
        modified_request = request.copy()
        if "stream_options" not in modified_request:
             modified_request["stream_options"] = {"include_usage": True}
        
        # 跟踪输出内容长度
        output_content_length = 0
        final_usage = None
        model = request.get("model", "openai")
        request_id = f"openai-stream-{str(uuid.uuid4())[:8]}"
        
        async with client.stream(
            "POST",
            "/chat/completions",
            json=modified_request,
            headers=headers,
        ) as response:
            if response.status_code != 200:
                # 读取完整响应以获取错误信息
                await response.aread()
                self._handle_error_response(response)
            
            async for line in response.aiter_lines():
                if line:
                    # 记录原始行
                    yield line
                    
                    # 尝试从 delta 跟踪长度，并捕捉 usage
                    if line.startswith("data: ") and not line.endswith("[DONE]"):
                        try:
                            data = json.loads(line[6:])
                            
                            # 捕捉用量信息 (由 include_usage: True 触发)
                            usage = data.get("usage")
                            if usage:
                                final_usage = usage
                                continue # usage chunk 通常没有 choices

                            choices = data.get("choices", [])
                            if choices:
                                delta = choices[0].get("delta", {})
                                content = delta.get("content", "")
                                if content:
                                    output_content_length += len(content)
                        except (json.JSONDecodeError, KeyError, IndexError):
                            pass
        
        # 流结束后记录用量
        if final_usage:
            prompt_tokens = final_usage.get("prompt_tokens", estimated_input_tokens)
            completion_tokens = final_usage.get("completion_tokens", output_content_length // 3)
            logger.info(f"[OpenAIProvider] Streaming usage recorded from API: prompt={prompt_tokens}, completion={completion_tokens}")
        else:
            # 估算
            prompt_tokens = estimated_input_tokens
            completion_tokens = output_content_length // 3
            logger.info(f"[OpenAIProvider] Streaming usage recorded from estimation: prompt={prompt_tokens}, completion={completion_tokens}")

        await self._record_usage(
            model=model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            request_id=request_id,
        )
    
    async def validate_token(self, token: str) -> bool:
        """
        验证 OpenAI API Key 有效性
        
        通过调用 /models 端点验证 API Key。
        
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
                response = await client.get(
                    "/models",
                    headers={"Authorization": f"Bearer {token}"},
                )
                return response.status_code == 200
        except Exception as e:
            logger.warning(f"[OpenAIProvider] Token 验证失败: {e}")
            return False
    
    def supports_capability(self, capability: ProviderCapability) -> bool:
        """
        检查是否支持指定能力
        
        Args:
            capability: 要检查的能力
            
        Returns:
            bool: 是否支持
        """
        # OpenAI 支持的能力
        supported = {
            ProviderCapability.CHAT,
            ProviderCapability.STREAMING,
            ProviderCapability.VISION,
            ProviderCapability.REASONING,
        }
        return capability in supported


# 创建默认实例的工厂函数
def create_openai_provider(config: OpenAIConfig = None) -> OpenAIProvider:
    """
    创建 OpenAIProvider 实例
    
    Args:
        config: 可选的配置，如果为 None 则使用默认配置
        
    Returns:
        OpenAIProvider 实例
    """
    return OpenAIProvider(config)
