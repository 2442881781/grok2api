# app/services/providers/grok/provider.py
"""
Grok Provider 实现 - 封装现有 GrokClient 为 Provider 接口

Requirements:
- 4.1: 实现 BaseProvider 接口，包含所有现有 Grok 功能
- 4.2: 支持所有当前模型: grok-3-fast, grok-4.1, grok-imagine-0.9 等
- 4.3: 保持现有 token pool 管理 (sso/ssoSuper 类型)
- 4.4: 维护当前 proxy, CF clearance, statsig 配置选项
- 4.5: 迁移时现有 Grok 配置无需修改即可工作
- 4.6: 支持图片上传和视频生成功能
"""

from typing import Dict, List, Any, AsyncGenerator, Union, Optional, Tuple
from dataclasses import dataclass, field
from pathlib import Path

from app.services.providers.base import (
    BaseProvider, 
    ProviderConfig, 
    ModelInfo, 
    ProviderCapability
)
from app.services.grok.client import GrokClient
from app.services.grok.token import token_manager
from app.services.grok.upload import ImageUploadManager
from app.services.grok.create import PostCreateManager
from app.services.grok.cache import image_cache_service, video_cache_service
from app.services.grok.statsig import get_dynamic_headers
from app.models.grok_models import Models, _MODEL_CONFIG
from app.core.config import setting
from app.core.logger import logger


@dataclass
class GrokConfig(ProviderConfig):
    """
    Grok 特有配置
    
    继承自 ProviderConfig，添加 Grok 特有的配置项。
    """
    # CF Clearance 配置
    cf_clearance: str = ""
    
    # Statsig 配置
    x_statsig_id: str = ""
    dynamic_statsig: bool = True
    
    # 过滤和显示配置
    filtered_tags: str = "xaiartifact,xai:tool_usage_card"
    show_thinking: bool = True
    temporary: bool = False
    
    # 代理池配置
    proxy_pool_url: str = ""
    proxy_pool_interval: int = 300
    
    # 缓存代理配置
    cache_proxy_url: str = ""
    
    # 并发配置
    max_upload_concurrency: int = 20
    max_request_concurrency: int = 100
    
    # 流式响应超时配置
    stream_first_response_timeout: int = 30
    stream_chunk_timeout: int = 120
    stream_total_timeout: int = 600
    
    # 重试配置
    retry_status_codes: List[int] = field(default_factory=lambda: [401, 429])
    
    @classmethod
    def from_setting(cls) -> 'GrokConfig':
        """从全局配置创建 GrokConfig 实例"""
        grok_cfg = setting.grok_config
        return cls(
            enabled=True,  # Grok 默认启用
            api_key="",    # Grok 使用 token pool，不需要 api_key
            base_url="https://grok.com",
            proxy_url=grok_cfg.get("proxy_url", ""),
            timeout=120,
            max_retries=3,
            cf_clearance=grok_cfg.get("cf_clearance", ""),
            x_statsig_id=grok_cfg.get("x_statsig_id", ""),
            dynamic_statsig=grok_cfg.get("dynamic_statsig", True),
            filtered_tags=grok_cfg.get("filtered_tags", "xaiartifact,xai:tool_usage_card"),
            show_thinking=grok_cfg.get("show_thinking", True),
            temporary=grok_cfg.get("temporary", False),
            proxy_pool_url=grok_cfg.get("proxy_pool_url", ""),
            proxy_pool_interval=grok_cfg.get("proxy_pool_interval", 300),
            cache_proxy_url=grok_cfg.get("cache_proxy_url", ""),
            max_upload_concurrency=grok_cfg.get("max_upload_concurrency", 20),
            max_request_concurrency=grok_cfg.get("max_request_concurrency", 100),
            stream_first_response_timeout=grok_cfg.get("stream_first_response_timeout", 30),
            stream_chunk_timeout=grok_cfg.get("stream_chunk_timeout", 120),
            stream_total_timeout=grok_cfg.get("stream_total_timeout", 600),
            retry_status_codes=grok_cfg.get("retry_status_codes", [401, 429]),
        )
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式（隐藏敏感信息）"""
        base = super().to_dict()
        base.update({
            "cf_clearance": "***" if self.cf_clearance else "",
            "x_statsig_id": "***" if self.x_statsig_id else "",
            "dynamic_statsig": self.dynamic_statsig,
            "filtered_tags": self.filtered_tags,
            "show_thinking": self.show_thinking,
            "temporary": self.temporary,
            "proxy_pool_url": self.proxy_pool_url,
            "proxy_pool_interval": self.proxy_pool_interval,
            "cache_proxy_url": self.cache_proxy_url,
            "max_upload_concurrency": self.max_upload_concurrency,
            "max_request_concurrency": self.max_request_concurrency,
            "stream_first_response_timeout": self.stream_first_response_timeout,
            "stream_chunk_timeout": self.stream_chunk_timeout,
            "stream_total_timeout": self.stream_total_timeout,
            "retry_status_codes": self.retry_status_codes,
        })
        return base


class GrokProvider(BaseProvider):
    """
    Grok Provider 实现
    
    封装现有 GrokClient，实现 BaseProvider 接口。
    保持与现有功能的完全兼容性。
    
    Requirements:
    - 4.1: 实现 BaseProvider 接口
    - 4.2: 支持所有当前模型
    - 4.3: 保持 token pool 管理
    - 4.4: 维护配置选项
    - 4.5: 向后兼容
    - 4.6: 支持图片上传和视频生成
    """
    
    name = "grok"
    display_name = "Grok (xAI)"
    
    def __init__(self, config: GrokConfig = None):
        """
        初始化 GrokProvider
        
        Args:
            config: Grok 配置，如果为 None 则从全局配置加载
        """
        if config is None:
            config = GrokConfig.from_setting()
        
        super().__init__(config)
        self.config: GrokConfig = config
        logger.info(f"[GrokProvider] 初始化完成，启用状态: {self._enabled}")
    
    @property
    def supported_models(self) -> List[ModelInfo]:
        """
        返回支持的模型列表
        
        从 grok_models._MODEL_CONFIG 动态生成模型列表。
        """
        models = []
        for model_id, config in _MODEL_CONFIG.items():
            # 确定模型能力
            capabilities = [ProviderCapability.CHAT, ProviderCapability.STREAMING]
            
            # 视频/图片生成模型
            if config.get("is_video_model"):
                capabilities.append(ProviderCapability.IMAGE_GEN)
                capabilities.append(ProviderCapability.VIDEO_GEN)
            
            # 推理模型 (thinking 模型)
            if "thinking" in model_id.lower() or "reasoning" in model_id.lower():
                capabilities.append(ProviderCapability.REASONING)
            
            # Expert 模式也算推理
            if "expert" in model_id.lower():
                capabilities.append(ProviderCapability.REASONING)
            
            # 默认模型
            is_default = model_id == "grok-4.1"
            
            models.append(ModelInfo(
                id=model_id,
                name=config.get("display_name", model_id),
                capabilities=capabilities,
                max_tokens=config.get("default_max_output_tokens", 8192),
                context_window=config.get("supported_max_output_tokens", 131072),
                is_default=is_default,
            ))
        
        return models
    
    @property
    def config_schema(self) -> Dict[str, Any]:
        """
        返回配置 JSON Schema，用于前端动态渲染表单
        """
        return {
            "type": "object",
            "properties": {
                "enabled": {
                    "type": "boolean", 
                    "title": "启用", 
                    "default": True,
                    "description": "是否启用 Grok Provider"
                },
                "cf_clearance": {
                    "type": "string", 
                    "title": "CF Clearance",
                    "description": "Cloudflare 验证值，用于绕过 CF 保护"
                },
                "x_statsig_id": {
                    "type": "string", 
                    "title": "X Statsig ID",
                    "description": "Statsig ID，用于请求头"
                },
                "dynamic_statsig": {
                    "type": "boolean", 
                    "title": "动态 Statsig", 
                    "default": True,
                    "description": "是否动态生成 Statsig ID"
                },
                "proxy_url": {
                    "type": "string", 
                    "title": "服务代理",
                    "description": "HTTP/SOCKS5 代理地址"
                },
                "proxy_pool_url": {
                    "type": "string", 
                    "title": "代理池 URL",
                    "description": "代理池 API 地址"
                },
                "proxy_pool_interval": {
                    "type": "integer", 
                    "title": "代理池刷新间隔(秒)", 
                    "default": 300,
                    "description": "代理池刷新间隔时间"
                },
                "cache_proxy_url": {
                    "type": "string",
                    "title": "缓存代理",
                    "description": "图片/视频缓存下载代理"
                },
                "filtered_tags": {
                    "type": "string", 
                    "title": "过滤标签",
                    "description": "需要过滤的响应标签，逗号分隔"
                },
                "show_thinking": {
                    "type": "boolean", 
                    "title": "显示思考", 
                    "default": True,
                    "description": "是否显示模型思考过程"
                },
                "temporary": {
                    "type": "boolean", 
                    "title": "临时会话", 
                    "default": False,
                    "description": "是否使用临时会话模式"
                },
                "timeout": {
                    "type": "integer", 
                    "title": "超时(秒)", 
                    "default": 120,
                    "description": "请求超时时间"
                },
                "max_upload_concurrency": {
                    "type": "integer",
                    "title": "最大上传并发",
                    "default": 20,
                    "description": "图片上传最大并发数"
                },
                "max_request_concurrency": {
                    "type": "integer",
                    "title": "最大请求并发",
                    "default": 100,
                    "description": "API 请求最大并发数"
                },
                "stream_first_response_timeout": {
                    "type": "integer",
                    "title": "首次响应超时(秒)",
                    "default": 30,
                    "description": "流式响应首次数据超时"
                },
                "stream_chunk_timeout": {
                    "type": "integer",
                    "title": "数据块超时(秒)",
                    "default": 120,
                    "description": "流式响应数据块间隔超时"
                },
                "stream_total_timeout": {
                    "type": "integer",
                    "title": "总超时(秒)",
                    "default": 600,
                    "description": "流式响应总超时时间"
                },
            }
        }
    
    async def chat_completion(
        self, 
        request: Dict[str, Any],
        stream: bool = False
    ) -> Union[AsyncGenerator[Dict, None], Dict]:
        """
        执行聊天补全请求
        
        委托给现有的 GrokClient.openai_to_grok 方法。
        
        Args:
            request: OpenAI 格式的请求体
            stream: 是否使用流式响应
            
        Returns:
            流式: AsyncGenerator 产生 SSE 格式的响应块
            非流式: Dict 格式的完整响应
        """
        # 设置流式标志
        request["stream"] = stream
        
        logger.debug(f"[GrokProvider] 处理请求，模型: {request.get('model')}, 流式: {stream}")
        
        # 委托给 GrokClient
        return await GrokClient.openai_to_grok(request)
    
    async def validate_token(self, token: str) -> bool:
        """
        验证 Grok Token 有效性
        
        通过 token_manager 验证 token。
        
        Args:
            token: 要验证的 token 字符串
            
        Returns:
            bool: Token 是否有效
        """
        try:
            # 尝试获取 token 的限制信息来验证
            auth_token = f"sso-rw={token};sso={token}"
            result = await token_manager.check_limits(auth_token, "grok-4.1")
            return result is not None
        except Exception as e:
            logger.warning(f"[GrokProvider] Token 验证失败: {e}")
            return False
    
    async def test_credential(self, credential: str, credential_type: str) -> Dict[str, Any]:
        """
        测试 Grok SSO 凭证可用性
        
        通过 token_manager.check_limits 验证凭证，并返回详细的测试结果。
        
        Args:
            credential: SSO cookie 值
            credential_type: 凭证类型（sso 或 ssoSuper）
            
        Returns:
            Dict 包含测试结果详情
        """
        from app.models.grok_models import TokenType
        
        try:
            auth_token = f"sso-rw={credential};sso={credential}"
            result = await token_manager.check_limits(auth_token, "grok-4-fast")
            
            if result and result.get("unsupported"):
                logger.debug(f"[GrokProvider] 限制接口不可用，跳过限制校验: {credential[:10]}...")
                return {
                    "success": True,
                    "message": "无法获取限制信息（接口不可用），但凭证可能有效",
                    "data": {
                        "valid": True,
                        "limits_supported": False
                    }
                }
            if result:
                logger.debug(f"[GrokProvider] 凭证测试成功: {credential[:10]}...")
                return {
                    "success": True,
                    "message": "凭证有效",
                    "data": {
                        "valid": True,
                        "limits_supported": True,
                        "remaining_queries": result.get("remainingTokens", -1),
                        "limit": result.get("limit", -1)
                    }
                }
            else:
                logger.warning(f"[GrokProvider] 凭证测试失败: {credential[:10]}...")
                
                # 获取凭证详细状态
                all_credentials = token_manager.get_tokens()
                credential_type_enum = TokenType.SUPER if credential_type == "ssoSuper" else TokenType.NORMAL
                credential_data = all_credentials.get(credential_type_enum.value, {}).get(credential)
                
                if credential_data:
                    if credential_data.get("status") == "expired":
                        return {
                            "success": False,
                            "message": "凭证已失效",
                            "data": {"valid": False, "error_type": "expired", "error_code": 401}
                        }
                    elif credential_data.get("remainingQueries") == 0:
                        return {
                            "success": False,
                            "message": "凭证已被限流",
                            "data": {"valid": False, "error_type": "limited", "error_code": "rate_limited"}
                        }
                    else:
                        return {
                            "success": False,
                            "message": "服务器被block或网络错误",
                            "data": {"valid": False, "error_type": "blocked", "error_code": 403}
                        }
                else:
                    return {
                        "success": False,
                        "message": "凭证数据异常",
                        "data": {"valid": False, "error_type": "unknown", "error_code": "data_error"}
                    }
                    
        except Exception as e:
            logger.error(f"[GrokProvider] 凭证测试异常: {e}")
            return {
                "success": False,
                "message": f"测试失败: {str(e)}",
                "data": {"valid": False, "error_type": "unknown", "error_code": "TEST_ERROR"}
            }
    
    def is_enabled(self) -> bool:
        """
        检查 Provider 是否启用
        
        Grok 使用 token pool，不需要 api_key，
        只要有可用的 token 就认为是启用的。
        
        Returns:
            bool: Provider 是否可用
        """
        return self._enabled
    
    def get_token_stats(self) -> Dict[str, Any]:
        """
        获取 Token 统计信息
        
        Returns:
            Token 统计数据
        """
        try:
            tokens = token_manager.get_tokens()
            if tokens is None:
                # Token data not loaded yet
                return {
                    "total": 0,
                    "normal": {"total": 0, "active": 0},
                    "super": {"total": 0, "active": 0}
                }
            
            normal_count = len(tokens.get("ssoNormal", {}))
            super_count = len(tokens.get("ssoSuper", {}))
            
            # 统计活跃 token
            active_normal = sum(
                1 for t in tokens.get("ssoNormal", {}).values() 
                if t.get("status") == "active"
            )
            active_super = sum(
                1 for t in tokens.get("ssoSuper", {}).values() 
                if t.get("status") == "active"
            )
            
            return {
                "total": normal_count + super_count,
                "normal": {
                    "total": normal_count,
                    "active": active_normal,
                },
                "super": {
                    "total": super_count,
                    "active": active_super,
                }
            }
        except Exception as e:
            logger.warning(f"[GrokProvider] 获取 Token 统计失败: {e}")
            return {
                "total": 0,
                "normal": {"total": 0, "active": 0},
                "super": {"total": 0, "active": 0}
            }
    
    def supports_capability(self, capability: ProviderCapability) -> bool:
        """
        检查是否支持指定能力
        
        Args:
            capability: 要检查的能力
            
        Returns:
            bool: 是否支持
        """
        # Grok 支持的能力
        supported = {
            ProviderCapability.CHAT,
            ProviderCapability.STREAMING,
            ProviderCapability.IMAGE_GEN,
            ProviderCapability.VIDEO_GEN,
            ProviderCapability.REASONING,
        }
        return capability in supported
    
    # ==================== Grok 特有功能 ====================
    
    async def upload_image(self, image_input: str, token: str = None) -> Tuple[str, str]:
        """
        上传图片到 Grok
        
        支持 Base64 和 URL 两种输入格式。
        
        Args:
            image_input: Base64 编码的图片或图片 URL
            token: 可选的认证 token，如果不提供则自动获取
            
        Returns:
            (file_id, file_uri) 元组
            
        Requirements: 4.6
        """
        if token is None:
            token = token_manager.get_token("grok-4.1")
        
        logger.debug(f"[GrokProvider] 上传图片: {image_input[:50]}...")
        return await ImageUploadManager.upload(image_input, token)
    
    async def create_video_session(
        self, 
        file_id: str, 
        file_uri: str, 
        token: str = None
    ) -> Optional[Dict[str, Any]]:
        """
        创建视频生成会话
        
        在视频生成前需要先创建会话。
        
        Args:
            file_id: 上传图片返回的文件 ID
            file_uri: 上传图片返回的文件 URI
            token: 可选的认证 token
            
        Returns:
            会话信息字典，包含 post_id 等
            
        Requirements: 4.6
        """
        if token is None:
            token = token_manager.get_token("grok-imagine-0.9")
        
        logger.debug(f"[GrokProvider] 创建视频会话: file_id={file_id}")
        return await PostCreateManager.create(file_id, file_uri, token)
    
    async def download_image(
        self, 
        image_path: str, 
        token: str = None,
        as_base64: bool = False
    ) -> Optional[Union[Path, str]]:
        """
        下载 Grok 生成的图片
        
        Args:
            image_path: 图片路径 (从 assets.grok.com)
            token: 可选的认证 token
            as_base64: 是否返回 Base64 格式
            
        Returns:
            如果 as_base64=True，返回 Base64 字符串
            否则返回缓存文件路径
            
        Requirements: 4.6
        """
        if token is None:
            token = token_manager.get_token("grok-4.1")
        
        if as_base64:
            return await image_cache_service.download_base64(image_path, token)
        else:
            return await image_cache_service.download_image(image_path, token)
    
    async def download_video(
        self, 
        video_path: str, 
        token: str = None
    ) -> Optional[Path]:
        """
        下载 Grok 生成的视频
        
        Args:
            video_path: 视频路径 (从 assets.grok.com)
            token: 可选的认证 token
            
        Returns:
            缓存文件路径
            
        Requirements: 4.6
        """
        if token is None:
            token = token_manager.get_token("grok-imagine-0.9")
        
        return await video_cache_service.download_video(video_path, token)
    
    def get_dynamic_headers(self, pathname: str = "/rest/app-chat/conversations/new") -> Dict[str, str]:
        """
        获取动态请求头
        
        包含 CF clearance 和 Statsig ID 处理。
        
        Args:
            pathname: 请求路径
            
        Returns:
            请求头字典
            
        Requirements: 4.4
        """
        return get_dynamic_headers(pathname)
    
    def get_cf_clearance(self) -> str:
        """
        获取 CF Clearance 值
        
        Returns:
            CF Clearance 字符串
            
        Requirements: 4.4
        """
        return self.config.cf_clearance or setting.grok_config.get("cf_clearance", "")
    
    def get_statsig_id(self) -> str:
        """
        获取 Statsig ID
        
        如果启用动态 Statsig，则返回空字符串（由 get_dynamic_headers 动态生成）
        
        Returns:
            Statsig ID 字符串
            
        Requirements: 4.4
        """
        if self.config.dynamic_statsig:
            return ""  # 动态生成
        return self.config.x_statsig_id or setting.grok_config.get("x_statsig_id", "")
    
    async def generate_image(
        self, 
        prompt: str, 
        reference_image: str = None
    ) -> AsyncGenerator[str, None]:
        """
        生成图片
        
        使用 grok-imagine-0.9 模型生成图片。
        
        Args:
            prompt: 图片描述提示词
            reference_image: 可选的参考图片 (Base64 或 URL)
            
        Yields:
            SSE 格式的响应流
            
        Requirements: 4.6
        """
        messages = [{"role": "user", "content": prompt}]
        
        # 如果有参考图片，添加到消息中
        if reference_image:
            messages = [{
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": reference_image}}
                ]
            }]
        
        request = {
            "model": "grok-imagine-0.9",
            "messages": messages,
            "stream": True
        }
        
        async for chunk in await self.chat_completion(request, stream=True):
            yield chunk
    
    async def generate_video(
        self, 
        prompt: str, 
        reference_image: str
    ) -> AsyncGenerator[str, None]:
        """
        生成视频
        
        使用 grok-imagine-0.9 模型从图片生成视频。
        
        Args:
            prompt: 视频描述提示词
            reference_image: 参考图片 (Base64 或 URL)，必需
            
        Yields:
            SSE 格式的响应流
            
        Requirements: 4.6
        """
        messages = [{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": reference_image}}
            ]
        }]
        
        request = {
            "model": "grok-imagine-0.9",
            "messages": messages,
            "stream": True
        }
        
        async for chunk in await self.chat_completion(request, stream=True):
            yield chunk


# 创建默认实例的工厂函数
def create_grok_provider(config: GrokConfig = None) -> GrokProvider:
    """
    创建 GrokProvider 实例
    
    Args:
        config: 可选的配置，如果为 None 则从全局配置加载
        
    Returns:
        GrokProvider 实例
    """
    return GrokProvider(config)
