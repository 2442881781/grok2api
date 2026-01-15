# app/services/providers/vertex/provider.py
"""
Vertex AI Gemini Provider - 使用 Google Gen AI SDK 和 Vertex AI 后端

特点:
- 使用 Google Cloud 的 $300 赠金
- 支持 API Key (Express Mode) 和 Service Account 认证
- 使用 google-genai 统一 SDK
"""

from typing import Dict, List, Any, AsyncGenerator, Optional
from dataclasses import dataclass, field
import json
import time
import uuid
import asyncio

from app.services.providers.base import (
    BaseProvider,
    ProviderConfig,
    ModelInfo,
    ProviderCapability,
)
from app.core.exception import ProviderException, ProviderErrorCode
from app.core.logger import logger
from app.services.usage import get_usage_service


# Vertex AI 区域配置
VERTEX_AI_LOCATIONS = [
    "us-central1",
    "us-east4", 
    "us-west1",
    "europe-west1",
    "europe-west4",
    "asia-northeast1",
    "asia-southeast1",
]


@dataclass
class VertexGeminiConfig(ProviderConfig):
    """
    Vertex AI Gemini 配置

    支持两种认证方式:
    1. API Key (Express Mode) - 简单快速，适合开发测试
    2. Service Account - 生产环境推荐
    """
    # Vertex AI 特有配置
    project_id: str = ""  # Google Cloud Project ID
    location: str = "us-central1"  # Vertex AI 区域

    # 认证方式
    use_express_mode: bool = True  # 是否使用 Express Mode (API Key)

    # 工具设置
    google_search_grounding: bool = True  # 是否开启 Google Search 联网搜索
    code_execution_enabled: bool = True   # 是否开启代码执行
    url_context_enabled: bool = False     # 是否开启 URL 上下文（读取网页）

    # 安全设置
    safety_settings_enabled: bool = True
    block_threshold: str = "OFF"  # OFF, LOW, MEDIUM, HIGH

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式（隐藏敏感信息）"""
        base = super().to_dict()
        base.update({
            "project_id": self.project_id,
            "location": self.location,
            "use_express_mode": self.use_express_mode,
            "google_search_grounding": self.google_search_grounding,
            "code_execution_enabled": self.code_execution_enabled,
            "url_context_enabled": self.url_context_enabled,
            "safety_settings_enabled": self.safety_settings_enabled,
            "block_threshold": self.block_threshold,
        })
        return base


class VertexGeminiProvider(BaseProvider):
    """
    Vertex AI Gemini Provider
    
    使用 Google Cloud Vertex AI 后端访问 Gemini 模型。
    可使用 $300 赠金。
    """
    
    name = "vertex-gemini"
    display_name = "Vertex AI Gemini"
    
    # 支持的模型列表 (Vertex AI 上可用的 Gemini 模型)
    MODELS = [
        # Gemini 3 系列 (Preview)
        ModelInfo(
            "gemini-3-pro-preview",
            "Gemini 3 Pro Preview (Vertex AI)",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            8192,
            2097152
        ),
        ModelInfo(
            "gemini-3-flash-preview",
            "Gemini 3 Flash Preview (Vertex AI)",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            8192,
            1048576
        ),
        # Gemini 2.5 系列 (User Specified)
        ModelInfo(
            "gemini-2.5-flash",
            "Gemini 2.5 Flash (Vertex AI)",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            8192,
            1048576,
            is_default=True
        ),
        # Gemini 2.0 系列 (Experimental)
        ModelInfo(
            "gemini-2.0-flash-exp",
            "Gemini 2.0 Flash Exp (Vertex AI)",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            32768, # Output tokens limits vary
            1048576
        ),
        # Gemini 1.5 系列 (Stable)
        ModelInfo(
            "gemini-1.5-pro-002",
            "Gemini 1.5 Pro 002 (Vertex AI)",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            8192,
            2097152
        ),
        ModelInfo(
            "gemini-1.5-flash-002",
            "Gemini 1.5 Flash 002 (Vertex AI)",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            8192,
            1048576
        ),
        ModelInfo(
            "gemini-1.5-pro",
            "Gemini 1.5 Pro (Vertex AI)",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            8192,
            2097152
        ),
        ModelInfo(
            "gemini-1.5-flash",
            "Gemini 1.5 Flash (Vertex AI)",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            8192,
            1048576
        ),
        # 图片生成模型
        ModelInfo(
            "gemini-2.5-flash-image",
            "Gemini 2.5 Flash Image (Vertex AI)",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.IMAGE_GEN, ProviderCapability.STREAMING],
            8192,
            1048576
        ),
        ModelInfo(
            "gemini-3-pro-image-preview",
            "Gemini 3 Pro Image Preview (Vertex AI)",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.IMAGE_GEN, ProviderCapability.STREAMING],
            8192,
            2097152
        ),
    ]
    
    # 允许未知模型（支持新发布的模型）
    ALLOW_UNKNOWN_MODELS = True
    
    # 安全类别
    SAFETY_CATEGORIES = [
        "HARM_CATEGORY_HARASSMENT",
        "HARM_CATEGORY_HATE_SPEECH", 
        "HARM_CATEGORY_SEXUALLY_EXPLICIT",
        "HARM_CATEGORY_DANGEROUS_CONTENT",
    ]
    
    def __init__(self, config: VertexGeminiConfig = None):
        """初始化 Vertex AI Gemini Provider"""
        if config is None:
            config = VertexGeminiConfig(enabled=False)
        
        super().__init__(config)
        self.config: VertexGeminiConfig = config
        self._client = None
        logger.info(f"[VertexGeminiProvider] 初始化完成，启用状态: {self._enabled}")

    async def _record_usage(
        self,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        request_id: Optional[str] = None
    ) -> None:
        """记录用量数据"""
        try:
            usage_service = await get_usage_service()
            await usage_service.record_usage(
                model=f"vertex-gemini/{model}",
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                request_id=request_id,
            )
        except Exception as e:
            logger.warning(f"[VertexGemini] 记录用量失败: {e}")
    
    def _get_client(self, api_key: str = None):
        """
        获取 Google Gen AI Client
        
        Args:
            api_key: API Key (可选，用于 Express Mode)
                     支持格式: "key" 或 "key@project_id@location"
        """
        from google import genai
        
        raw_key = api_key or self.config.api_key
        
        # 默认配置
        project = self.config.project_id
        location = self.config.location
        key = raw_key
        
        # 解析组合键: key@project_id@location
        if raw_key and "@" in raw_key:
            parts = raw_key.split("@")
            if len(parts) >= 2:
                key = parts[0].strip()
                project = parts[1].strip()
                logger.debug(f"[VertexGemini] Key parsed. Project: {project}")
            if len(parts) >= 3:
                location = parts[2].strip()
                logger.debug(f"[VertexGemini] Key parsed. Location: {location}")
        
        if key:
            key = key.strip()
            logger.info(f"[VertexGemini] Initializing client with API Key (Express Mode).")
            
            # 使用最简配置，由 SDK 自动处理 Project/Location 绑定
            # 如果提供了 API Key，SDK 不允许传入 project/location
            return genai.Client(vertexai=True, api_key=key)
        else:
            # Standard Mode: 使用 ADC (Application Default Credentials)
            return genai.Client(vertexai=True, project=project, location=location)
    
    async def _get_api_key(self, allowed_credentials: Optional[List[str]] = None) -> str:
        """从凭证管理器获取 API Key"""
        try:
            from app.services.token.manager_v2 import credential_manager, TokenType
            
            credential = await credential_manager.select_credential_round_robin(
                "vertex-gemini",
                allowed_list=allowed_credentials
            )
            
            if credential and credential.credential_type == TokenType.KEYS.value:
                logger.info(f"[VertexGemini] Using credential: {credential.credential_key[:10]}...")
                return credential.credential_key
            
            if allowed_credentials:
                raise Exception("No active Vertex AI API key found in allowed list")
            
            # Fallback: 尝试获取任何活跃的 key
            tokens = await credential_manager.get_tokens_by_provider("vertex-gemini")
            api_keys = tokens.get(TokenType.KEYS.value, {})
            for key, data in api_keys.items():
                if data.get("status") == "active":
                    logger.info(f"[VertexGemini] Using credential (fallback): {key[:10]}...")
                    return key
            
            raise Exception("No active Vertex AI API key found")
            
        except Exception as e:
            logger.error(f"[VertexGemini] Failed to get API key: {e}")
            raise ProviderException(
                message=f"No available Vertex AI API key: {str(e)}",
                error_code=ProviderErrorCode.AUTH_FAILED,
                provider="vertex-gemini"
            )
    
    async def _get_model_feature_config(self, model_id: str):
        """
        获取模型的功能配置
        
        优先从数据库加载，如果不存在则使用默认配置
        """
        from app.services.model_features import ModelFeatureConfig
        from app.core.model_storage import model_storage_manager
        
        try:
            # 尝试从数据库获取模型配置
            model = await model_storage_manager.get_model(model_id)
            if model and model.config and "features" in model.config:
                return ModelFeatureConfig.from_dict(model.config["features"])
        except Exception as e:
            logger.warning(f"[VertexGemini] 获取模型功能配置失败: {e}")
        
        # 使用默认配置（基于 provider config 向后兼容）
        return ModelFeatureConfig(
            google_search_enabled=self.config.google_search_grounding,
            safety_filter_level=self.config.block_threshold,
        )
    
    def supports_model(self, model_id: str) -> bool:
        """检查是否支持指定模型"""
        # 移除 provider 前缀
        if "/" in model_id:
            model_id = model_id.split("/", 1)[1]
        
        # 如果在已知模型列表中，直接返回 True
        if self.get_model_info(model_id) is not None:
            return True
        
        # 如果允许未知模型，检查是否是 Gemini 模型
        if self.ALLOW_UNKNOWN_MODELS:
            return model_id.lower().startswith('gemini')
        
        return False
    
    @property
    def supported_models(self) -> List[ModelInfo]:
        """返回支持的模型列表"""
        return self.MODELS
    
    @property
    def config_schema(self) -> Dict[str, Any]:
        """返回配置 JSON Schema"""
        return {
            "type": "object",
            "properties": {
                "enabled": {
                    "type": "boolean",
                    "title": "启用",
                    "default": False,
                    "description": "是否启用 Vertex AI Gemini Provider"
                },
                "api_key": {
                    "type": "string",
                    "title": "API Key",
                    "format": "password",
                    "description": "Google Cloud API Key (Express Mode)"
                },
                "project_id": {
                    "type": "string",
                    "title": "Project ID",
                    "description": "Google Cloud Project ID"
                },
                "location": {
                    "type": "string",
                    "title": "Location",
                    "default": "us-central1",
                    "enum": VERTEX_AI_LOCATIONS,
                    "description": "Vertex AI 区域"
                },
                "google_search_grounding": {
                    "type": "boolean",
                    "title": "启用 Google 搜索",
                    "default": True,
                    "description": "是否允许模型联网使用 Google Search 获取最新信息"
                },
                "code_execution_enabled": {
                    "type": "boolean",
                    "title": "启用代码执行",
                    "default": True,
                    "description": "是否允许模型执行 Python 代码（数学计算、数据分析等）"
                },
                "url_context_enabled": {
                    "type": "boolean",
                    "title": "启用 URL 上下文",
                    "default": False,
                    "description": "是否允许模型读取和分析网页内容"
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
                    "default": "OFF",
                    "enum": ["OFF", "LOW", "MEDIUM", "HIGH"],
                    "description": "内容安全屏蔽级别"
                },
                "timeout": {
                    "type": "integer",
                    "title": "超时(秒)",
                    "default": 120,
                    "description": "请求超时时间"
                },
            },
            "required": ["api_key"]
        }
    
    def _get_safety_settings(self, feature_config=None) -> List:
        """
        获取安全设置
        
        Args:
            feature_config: 可选的 ModelFeatureConfig，如果提供则使用其中的分类别安全设置
        
        Returns:
            SafetySetting 对象列表
        """
        from google.genai import types
        
        # 映射配置值到 SDK 阈值
        threshold_map = {
            "OFF": "OFF",
            "BLOCK_NONE": "BLOCK_NONE",
            "BLOCK_ONLY_HIGH": "BLOCK_ONLY_HIGH",
            "BLOCK_MEDIUM_AND_ABOVE": "BLOCK_MEDIUM_AND_ABOVE",
            "BLOCK_LOW_AND_ABOVE": "BLOCK_LOW_AND_ABOVE",
            # 兼容旧配置格式
            "LOW": "BLOCK_LOW_AND_ABOVE",
            "MEDIUM": "BLOCK_MEDIUM_AND_ABOVE",
            "HIGH": "BLOCK_ONLY_HIGH",
        }
        
        # 映射 method 配置值到 SDK HarmBlockMethod
        method_map = {
            "HARM_BLOCK_METHOD_UNSPECIFIED": "HARM_BLOCK_METHOD_UNSPECIFIED",
            "PROBABILITY": "PROBABILITY",
            "SEVERITY": "SEVERITY",
        }
        
        if feature_config:
            # 使用模型特定的分类别安全设置
            settings = []
            
            # 获取 safety_block_method 配置
            block_method_value = getattr(feature_config, "safety_block_method", "HARM_BLOCK_METHOD_UNSPECIFIED")
            sdk_method = method_map.get(block_method_value, "HARM_BLOCK_METHOD_UNSPECIFIED")
            
            # 类别映射
            category_field_map = {
                "HARM_CATEGORY_HATE_SPEECH": "safety_hate_speech",
                "HARM_CATEGORY_DANGEROUS_CONTENT": "safety_dangerous_content", 
                "HARM_CATEGORY_HARASSMENT": "safety_harassment",
                "HARM_CATEGORY_SEXUALLY_EXPLICIT": "safety_sexually_explicit",
            }
            
            for sdk_category, field_name in category_field_map.items():
                threshold_value = getattr(feature_config, field_name, "OFF")
                sdk_threshold = threshold_map.get(threshold_value, "OFF")
                
                settings.append(
                    types.SafetySetting(
                        category=sdk_category,
                        threshold=sdk_threshold,
                        method=sdk_method
                    )
                )
            
            logger.debug(f"[VertexGemini] Safety settings: threshold={sdk_threshold}, method={sdk_method}")
            return settings
        
        # 回退到 Provider 级别的全局设置
        if not self.config.safety_settings_enabled:
            threshold = "OFF"
        else:
            threshold = self.config.block_threshold
        
        sdk_threshold = threshold_map.get(threshold, "OFF")
        
        return [
            types.SafetySetting(
                category=cat,
                threshold=sdk_threshold
            )
            for cat in self.SAFETY_CATEGORIES
        ]
    
    def _transform_messages(self, messages: List[Dict]) -> tuple:
        """
        转换 OpenAI 格式消息为 Gemini SDK 格式
        
        Returns:
            (contents, system_instruction) 元组
        """
        from google.genai import types
        
        contents = []
        system_instruction = None
        
        for msg in messages:
            role = msg.get("role")
            content = msg.get("content")
            
            if role == "system":
                # 系统消息
                if isinstance(content, str):
                    system_instruction = content
                elif isinstance(content, list):
                    text_parts = [p.get("text", "") for p in content if p.get("type") == "text"]
                    system_instruction = "\n".join(text_parts)
            else:
                # 用户/助手消息
                gemini_role = "user" if role == "user" else "model"
                parts = self._transform_content(content)
                contents.append(types.Content(role=gemini_role, parts=parts))
        
        return contents, system_instruction
    
    def _transform_content(self, content: Any) -> List:
        """转换消息内容为 Gemini SDK parts"""
        from google.genai import types
        
        if isinstance(content, str):
            return [types.Part.from_text(text=content)]
        
        if isinstance(content, list):
            parts = []
            for part in content:
                part_type = part.get("type")
                
                if part_type == "text":
                    parts.append(types.Part.from_text(text=part.get("text", "")))
                elif part_type == "image_url":
                    image_url = part.get("image_url", {})
                    url = image_url.get("url", "")
                    
                    if url.startswith("data:"):
                        # Base64 编码的图片
                        media_type, base64_data = self._parse_data_url(url)
                        import base64
                        image_bytes = base64.b64decode(base64_data)
                        parts.append(types.Part.from_bytes(data=image_bytes, mime_type=media_type))
                    else:
                        # URL 格式 - 需要先下载
                        parts.append(types.Part.from_uri(file_uri=url, mime_type="image/jpeg"))
            
            return parts
        
        return [types.Part.from_text(text=str(content))]
    
    def _parse_data_url(self, data_url: str) -> tuple:
        """解析 data URL"""
        if not data_url.startswith("data:"):
            return "image/jpeg", data_url
        
        data_url = data_url[5:]
        
        if ";base64," in data_url:
            media_type, base64_data = data_url.split(";base64,", 1)
        else:
            media_type = "image/jpeg"
            base64_data = data_url
        
        return media_type, base64_data

    def _transform_tools(self, openai_tools: List[Dict]) -> List:
        """
        将 OpenAI 格式的 tools 转换为 Gemini FunctionDeclaration

        OpenAI 格式:
        {
            "type": "function",
            "function": {
                "name": "get_weather",
                "description": "Get weather for a city",
                "parameters": {
                    "type": "object",
                    "properties": {...},
                    "required": [...]
                }
            }
        }

        Gemini 格式:
        FunctionDeclaration(
            name="get_weather",
            description="Get weather for a city",
            parameters={...}
        )
        """
        from google.genai import types

        function_declarations = []

        for tool in openai_tools:
            if tool.get("type") != "function":
                continue

            func = tool.get("function", {})
            name = func.get("name", "")
            description = func.get("description", "")
            parameters = func.get("parameters", {})

            if not name:
                continue

            # 创建 FunctionDeclaration
            func_decl = types.FunctionDeclaration(
                name=name,
                description=description,
                parameters=parameters if parameters else None,
            )
            function_declarations.append(func_decl)

        if function_declarations:
            return [types.Tool(function_declarations=function_declarations)]
        return []

    def _transform_tool_choice(self, tool_choice: Any) -> Optional[Any]:
        """
        转换 OpenAI tool_choice 为 Gemini ToolConfig

        OpenAI:
        - "none": 不使用工具
        - "auto": 自动选择
        - "required": 必须调用工具
        - {"type": "function", "function": {"name": "xxx"}}: 指定函数

        Gemini:
        - ToolConfig with FunctionCallingConfig
        """
        from google.genai import types

        if tool_choice is None or tool_choice == "auto":
            return types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(mode="AUTO")
            )
        elif tool_choice == "none":
            return types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(mode="NONE")
            )
        elif tool_choice == "required":
            return types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(mode="ANY")
            )
        elif isinstance(tool_choice, dict) and tool_choice.get("type") == "function":
            func_name = tool_choice.get("function", {}).get("name")
            if func_name:
                return types.ToolConfig(
                    function_calling_config=types.FunctionCallingConfig(
                        mode="ANY",
                        allowed_function_names=[func_name]
                    )
                )
        return None

    def _transform_response(self, response, model: str) -> Dict:
        """将 Gemini SDK 响应转换为 OpenAI 格式"""
        # 提取文本内容、工具调用和代码执行结果
        text_content = ""
        tool_calls = []
        code_execution_results = []

        # 遍历 response parts 提取各类内容
        if response.candidates and len(response.candidates) > 0:
            candidate = response.candidates[0]
            if hasattr(candidate, 'content') and candidate.content:
                for part in candidate.content.parts:
                    # 文本部分
                    if hasattr(part, 'text') and part.text:
                        text_content += part.text

                    # 函数调用部分
                    if hasattr(part, 'function_call') and part.function_call:
                        fc = part.function_call
                        tool_call = {
                            "id": f"call_{uuid.uuid4().hex[:8]}",
                            "type": "function",
                            "function": {
                                "name": fc.name,
                                "arguments": json.dumps(dict(fc.args) if fc.args else {})
                            }
                        }
                        tool_calls.append(tool_call)

                    # 代码执行结果部分
                    if hasattr(part, 'executable_code') and part.executable_code:
                        code = part.executable_code
                        code_execution_results.append({
                            "type": "code",
                            "language": getattr(code, 'language', 'PYTHON'),
                            "code": getattr(code, 'code', '')
                        })

                    if hasattr(part, 'code_execution_result') and part.code_execution_result:
                        result = part.code_execution_result
                        code_execution_results.append({
                            "type": "result",
                            "outcome": str(getattr(result, 'outcome', 'SUCCESS')),
                            "output": getattr(result, 'output', '')
                        })

        # 如果没有从 parts 获取到文本，尝试从 response.text 获取
        if not text_content and response.text:
            text_content = response.text

        # 如果有代码执行结果，将其附加到文本内容中
        if code_execution_results:
            code_info = []
            for item in code_execution_results:
                if item["type"] == "code":
                    code_info.append(f"\n```{item['language'].lower()}\n{item['code']}\n```")
                elif item["type"] == "result":
                    code_info.append(f"\n**执行结果** ({item['outcome']}):\n```\n{item['output']}\n```")
            if code_info and text_content:
                text_content += "\n" + "".join(code_info)
            elif code_info:
                text_content = "".join(code_info)

        # 提取用量信息
        prompt_tokens = 0
        completion_tokens = 0
        if hasattr(response, 'usage_metadata') and response.usage_metadata:
            prompt_tokens = getattr(response.usage_metadata, 'prompt_token_count', 0) or 0
            completion_tokens = getattr(response.usage_metadata, 'candidates_token_count', 0) or 0

        # 确定结束原因
        finish_reason = "stop"
        if tool_calls:
            finish_reason = "tool_calls"
        elif response.candidates:
            candidate = response.candidates[0]
            if hasattr(candidate, 'finish_reason'):
                reason = str(candidate.finish_reason)
                if "MAX" in reason or "LENGTH" in reason:
                    finish_reason = "length"
                elif "SAFETY" in reason or "FILTER" in reason:
                    finish_reason = "content_filter"
                elif "TOOL" in reason:
                    finish_reason = "tool_calls"

        # 构建消息
        message = {
            "role": "assistant",
            "content": text_content if text_content else None
        }

        # 添加工具调用
        if tool_calls:
            message["tool_calls"] = tool_calls

        return {
            "id": f"chatcmpl-{str(uuid.uuid4())[:8]}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": f"vertex-gemini/{model}",
            "choices": [{
                "index": 0,
                "message": message,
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
    
    async def chat_completion(
        self, 
        request: Dict[str, Any],
        stream: bool = False,
        allowed_credentials: Optional[List[str]] = None
    ):
        """
        执行聊天补全请求
        
        Args:
            request: OpenAI 格式的请求体
            stream: 是否使用流式响应
            allowed_credentials: 允许使用的凭证列表
        """
        from google.genai import types
        
        model = request.get("model", "gemini-2.5-flash")
        # 移除 provider 前缀
        if "/" in model:
            model = model.split("/", 1)[1]
        
        # 获取 API Key
        api_key = await self._get_api_key(allowed_credentials)
        
        # 创建客户端
        client = self._get_client(api_key)
        
        # 转换消息
        messages = request.get("messages", [])
        contents, system_instruction = self._transform_messages(messages)
        
        # 获取模型功能配置
        feature_config = await self._get_model_feature_config(f"vertex-gemini/{model}")

        # 打印模型功能配置
        logger.info(f"[VertexGemini] Model Feature Config for {model}: {feature_config.to_dict()}")

        # 构建工具列表和生成配置
        tools = []
        tool_config = None

        # 使用策略模式应用功能配置
        from app.services.model_features import feature_registry, ModelFeatureConfig
        strategy = feature_registry.get_strategy("vertex-gemini", model)

        built_in_tools: List[types.Tool] = []

        # 如果策略支持的功能不为空，应用策略
        if strategy.get_supported_features():
            strategy.apply_to_request(feature_config, None, tools)
        else:
            # 1. Google Search 工具
            if self.config.google_search_enabled:
                built_in_tools.append(types.Tool(google_search=types.ToolGoogleSearch()))
                logger.info(f"[VertexGemini] Google Search tool enabled")

            # 2. Code Execution 代码执行
            if self.config.code_execution_enabled:
                built_in_tools.append(types.Tool(code_execution=types.ToolCodeExecution()))
                logger.info(f"[VertexGemini] Code Execution tool enabled")

            # 3. URL Context 读取网页
            if self.config.url_context_enabled:
                built_in_tools.append(types.Tool(url_context=types.UrlContext()))
                logger.info(f"[VertexGemini] URL Context tool enabled")

            if built_in_tools:
                tools.extend(built_in_tools)

        # 4. Function Calling - 处理用户提供的函数工具
        openai_tools = request.get("tools", [])
        function_tools: List[types.Tool] = []
        if openai_tools:
            function_tools = self._transform_tools(openai_tools)
            if function_tools:
                logger.info(
                    f"[VertexGemini] Function Calling enabled with {len(function_tools[0].function_declarations if function_tools else [])} functions"
                )

        # 处理 tool_choice 参数
        tool_choice = request.get("tool_choice")
        if tool_choice is not None:
            tool_config = self._transform_tool_choice(tool_choice)
            logger.info(f"[VertexGemini] Tool choice: {tool_choice} -> {tool_config}")
        if function_tools:
            if tools:
                logger.warning(
                    "[VertexGemini] Multiple tool types detected; keeping function tools only to avoid Vertex INVALID_ARGUMENT"
                )
            tools = list(function_tools)
        elif len(tools) > 1:
            selected = None
            for t in tools:
                if hasattr(t, "google_search") and t.google_search:
                    selected = t
                    break
            if selected is None:
                selected = tools[0]
            tools = [selected]
            logger.warning(
                "[VertexGemini] Multiple tools enabled; keeping only one to avoid Vertex INVALID_ARGUMENT"
            )

        # 获取安全设置并记录
        safety_settings = self._get_safety_settings(feature_config)
        logger.info(f"[VertexGemini] Safety settings being applied: {[(s.category, s.threshold, s.method) for s in safety_settings]}")

        # 记录最终工具配置
        tool_names = []
        for t in tools:
            if hasattr(t, 'google_search') and t.google_search:
                tool_names.append("GoogleSearch")
            if hasattr(t, 'code_execution') and t.code_execution:
                tool_names.append("CodeExecution")
            if hasattr(t, 'url_context') and t.url_context:
                tool_names.append("UrlContext")
            if hasattr(t, 'function_declarations') and t.function_declarations:
                tool_names.append(f"Functions({len(t.function_declarations)})")
        logger.info(f"[VertexGemini] Final tools: {tool_names if tool_names else 'None'}")

        # 5. Context Caching - 检查是否使用缓存
        cached_content = None
        cache_record = None
        cache_name = request.get("cache_name")  # 直接指定缓存名称
        use_cache = request.get("use_cache", False)  # 自动选择缓存

        # 检查是否允许使用缓存：
        # 1. 模型是否支持 context_caching_enabled
        # 2. 内部密钥 (API Key) 是否开启 cache_enabled
        # 3. 凭证 (Credential) 是否开启 cache_enabled
        from app.core.context import get_request_context
        ctx = get_request_context()
        internal_cache_enabled = ctx.cache_enabled if ctx else True

        allow_cache = feature_config.context_caching_enabled and internal_cache_enabled
        
        if not internal_cache_enabled and (cache_name or use_cache):
            logger.warning(f"[VertexGemini] Cache disabled by internal API Key policy")

        if allow_cache and (cache_name or use_cache):
            try:
                # 检查凭证是否启用缓存
                from app.core.credential_manager import credential_manager
                storage = credential_manager.get_storage()
                # Vertex AI 目前只使用 keys 类型
                cred_record = await storage.get_by_key("vertex-gemini", "keys", api_key)
                
                if not cred_record or not cred_record.cache_enabled:
                    allow_cache = False
                    logger.warning(f"[VertexGemini] Cache disabled for credential: {api_key[:10]}...")
            except Exception as e:
                logger.warning(f"[VertexGemini] Failed to check credential cache permission: {e}")
                # 出错时默认不允许缓存，为了安全
                allow_cache = False

        if allow_cache and (cache_name or use_cache):
            try:
                from app.services.cache import get_cache_service
                cache_service = get_cache_service()

                if cache_name:
                    # 使用指定的缓存
                    cache_record = await cache_service.storage.get(cache_name)
                elif use_cache:
                    # 自动选择可用缓存
                    cache_record = await cache_service.get_usable_cache(
                        model=model,
                        credential_key=api_key,
                    )

                if cache_record and cache_record.is_usable():
                    cached_content = cache_record.cache_name
                    logger.info(f"[VertexGemini] Using cached content: {cached_content}")
                elif cache_name:
                    logger.warning(f"[VertexGemini] Cache not usable: {cache_name}")
            except Exception as e:
                logger.warning(f"[VertexGemini] Failed to get cache: {e}")

        generation_config = types.GenerateContentConfig(
            max_output_tokens=request.get("max_tokens", 16384),
            temperature=request.get("temperature", 1.0),
            top_p=request.get("top_p"),
            stop_sequences=request.get("stop") if isinstance(request.get("stop"), list) else ([request.get("stop")] if request.get("stop") else None),
            safety_settings=safety_settings,
            system_instruction=system_instruction if not cached_content else None,  # 使用缓存时不需要 system_instruction
            tools=tools if tools else None,
            tool_config=tool_config,
            cached_content=cached_content,
        )
        
        try:
            if stream:
                return self._stream_response(client, model, contents, generation_config, cached_content)
            else:
                # 非流式请求 - 在线程池中运行同步调用
                loop = asyncio.get_event_loop()
                response = await loop.run_in_executor(
                    None,
                    lambda: client.models.generate_content(
                        model=model,
                        contents=contents,
                        config=generation_config,
                    )
                )
                result = self._transform_response(response, model)

                # 记录用量
                usage = result.get("usage", {})
                await self._record_usage(
                    model=model,
                    prompt_tokens=usage.get("prompt_tokens", 0),
                    completion_tokens=usage.get("completion_tokens", 0),
                    request_id=result.get("id"),
                )

                # 记录 AI 响应
                try:
                    content = result.get("choices", [{}])[0].get("message", {}).get("content", "")
                    if content:
                        logger.info(f"[AI Response] model=vertex-gemini/{model}\n{content}")
                except Exception as e:
                    logger.warning(f"[AI Response] 解析 Vertex Gemini 响应失败: {e}")

                # 记录缓存使用
                if cache_record and cached_content:
                    try:
                        from app.services.cache import get_cache_service
                        await get_cache_service().record_cache_usage(cached_content)
                    except Exception as e:
                        logger.warning(f"[VertexGemini] Failed to record cache usage: {e}")

                return result
                
        except Exception as e:
            logger.error(f"[VertexGemini] Request failed: {e}")
            error_text = str(e)
            if "INVALID_ARGUMENT" in error_text or "400" in error_text:
                error_code = ProviderErrorCode.INVALID_REQUEST
            else:
                error_code = ProviderErrorCode.PROVIDER_ERROR
            raise ProviderException(
                message=f"Vertex AI Gemini error: {str(e)}",
                error_code=error_code,
                provider="vertex-gemini"
            )
    
    async def _stream_response(
        self,
        client,
        model: str,
        contents: List,
        config,
        cached_content: Optional[str] = None
    ) -> AsyncGenerator[str, None]:
        """生成流式响应"""
        request_id = f"chatcmpl-{str(uuid.uuid4())[:8]}"
        created = int(time.time())
        
        try:
            loop = asyncio.get_event_loop()
            
            # 在线程池中创建流式响应迭代器
            def create_stream():
                return client.models.generate_content_stream(
                    model=model,
                    contents=contents,
                    config=config,
                )
            
            stream = await loop.run_in_executor(None, create_stream)

            # 迭代流式响应
            output_content_length = 0
            final_usage = None
            content_parts = []  # 收集 AI 响应内容
            tool_call_index = 0  # 工具调用索引
            finish_reason = "stop"

            for chunk in stream:
                # 尝试获取用量信息
                if hasattr(chunk, 'usage_metadata') and chunk.usage_metadata:
                    final_usage = chunk.usage_metadata

                # 处理 candidates 中的各种 parts
                if hasattr(chunk, 'candidates') and chunk.candidates:
                    candidate = chunk.candidates[0]
                    if hasattr(candidate, 'content') and candidate.content:
                        for part in candidate.content.parts:
                            # 文本部分
                            if hasattr(part, 'text') and part.text:
                                output_content_length += len(part.text)
                                content_parts.append(part.text)
                                sse_chunk = {
                                    "id": request_id,
                                    "object": "chat.completion.chunk",
                                    "created": created,
                                    "model": f"vertex-gemini/{model}",
                                    "choices": [{
                                        "index": 0,
                                        "delta": {"content": part.text},
                                        "finish_reason": None
                                    }]
                                }
                                yield f"data: {json.dumps(sse_chunk)}\n\n"

                            # 函数调用部分
                            if hasattr(part, 'function_call') and part.function_call:
                                fc = part.function_call
                                finish_reason = "tool_calls"
                                tool_call_chunk = {
                                    "id": request_id,
                                    "object": "chat.completion.chunk",
                                    "created": created,
                                    "model": f"vertex-gemini/{model}",
                                    "choices": [{
                                        "index": 0,
                                        "delta": {
                                            "tool_calls": [{
                                                "index": tool_call_index,
                                                "id": f"call_{uuid.uuid4().hex[:8]}",
                                                "type": "function",
                                                "function": {
                                                    "name": fc.name,
                                                    "arguments": json.dumps(dict(fc.args) if fc.args else {})
                                                }
                                            }]
                                        },
                                        "finish_reason": None
                                    }]
                                }
                                yield f"data: {json.dumps(tool_call_chunk)}\n\n"
                                tool_call_index += 1

                            # 代码执行结果部分（作为文本输出）
                            if hasattr(part, 'executable_code') and part.executable_code:
                                code = part.executable_code
                                code_text = f"\n```{getattr(code, 'language', 'python').lower()}\n{getattr(code, 'code', '')}\n```\n"
                                content_parts.append(code_text)
                                sse_chunk = {
                                    "id": request_id,
                                    "object": "chat.completion.chunk",
                                    "created": created,
                                    "model": f"vertex-gemini/{model}",
                                    "choices": [{
                                        "index": 0,
                                        "delta": {"content": code_text},
                                        "finish_reason": None
                                    }]
                                }
                                yield f"data: {json.dumps(sse_chunk)}\n\n"

                            if hasattr(part, 'code_execution_result') and part.code_execution_result:
                                result = part.code_execution_result
                                result_text = f"\n**执行结果** ({getattr(result, 'outcome', 'SUCCESS')}):\n```\n{getattr(result, 'output', '')}\n```\n"
                                content_parts.append(result_text)
                                sse_chunk = {
                                    "id": request_id,
                                    "object": "chat.completion.chunk",
                                    "created": created,
                                    "model": f"vertex-gemini/{model}",
                                    "choices": [{
                                        "index": 0,
                                        "delta": {"content": result_text},
                                        "finish_reason": None
                                    }]
                                }
                                yield f"data: {json.dumps(sse_chunk)}\n\n"
                elif chunk.text:
                    # 兼容旧的 chunk.text 访问方式
                    output_content_length += len(chunk.text)
                    content_parts.append(chunk.text)
                    sse_chunk = {
                        "id": request_id,
                        "object": "chat.completion.chunk",
                        "created": created,
                        "model": f"vertex-gemini/{model}",
                        "choices": [{
                            "index": 0,
                            "delta": {"content": chunk.text},
                            "finish_reason": None
                        }]
                    }
                    yield f"data: {json.dumps(sse_chunk)}\n\n"

            # 发送结束 chunk
            final_chunk = {
                "id": request_id,
                "object": "chat.completion.chunk",
                "created": created,
                "model": f"vertex-gemini/{model}",
                "choices": [{
                    "index": 0,
                    "delta": {},
                    "finish_reason": finish_reason
                }]
            }
            yield f"data: {json.dumps(final_chunk)}\n\n"
            yield "data: [DONE]\n\n"
            
            # 记录流式用量
            if final_usage:
                prompt_tokens = getattr(final_usage, 'prompt_token_count', 0) or 0
                completion_tokens = getattr(final_usage, 'candidates_token_count', 0) or 0
                logger.info(f"[VertexGemini] Streaming usage recorded from metadata: prompt={prompt_tokens}, completion={completion_tokens}")
            else:
                # 估算
                messages = contents  # 这已经是转换后的 Gemini 格式
                input_length = sum(len(str(c)) for c in messages)
                prompt_tokens = input_length // 3
                completion_tokens = output_content_length // 3
                logger.info(f"[VertexGemini] Streaming usage recorded from estimation: prompt={prompt_tokens}, completion={completion_tokens}")
            
            await self._record_usage(
                model=model,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                request_id=request_id
            )

            # 记录完整 AI 响应
            if content_parts:
                complete_response = "".join(content_parts)
                logger.info(f"[AI Response] model=vertex-gemini/{model}\n{complete_response}")

            # 记录缓存使用
            if cached_content:
                try:
                    from app.services.cache import get_cache_service
                    await get_cache_service().record_cache_usage(cached_content)
                except Exception as e:
                    logger.warning(f"[VertexGemini] Failed to record cache usage: {e}")

        except Exception as e:
            logger.error(f"[VertexGemini] Stream error: {e}")
            error_chunk = {
                "error": {
                    "message": str(e),
                    "type": "vertex_ai_error"
                }
            }
            yield f"data: {json.dumps(error_chunk)}\n\n"
            yield "data: [DONE]\n\n"
    async def validate_token(self, token: str) -> bool:
        """验证 Token 有效性"""
        # 尝试的模型列表，按优先级排序
        models_to_try = [
            "gemini-3-flash-preview",
            "gemini-3-pro-preview",
            "gemini-2.5-flash",  # 用户指定首选
            "gemini-2.0-flash-exp",
            "gemini-1.5-flash",
            "gemini-1.5-pro",
            "gemini-1.0-pro",
            "gemini-pro", 
        ]
        
        client = self._get_client(token)
        loop = asyncio.get_event_loop()
        
        last_error = None
        
        for model in models_to_try:
            try:
                logger.info(f"[VertexGemini] Validating with model: {model}")
                response = await loop.run_in_executor(
                    None,
                    lambda: client.models.generate_content(
                        model=model,
                        contents="Hi",
                    )
                )
                if response is not None and response.text is not None:
                    logger.info(f"[VertexGemini] Validation successful with model: {model}")
                    return True
            except Exception as e:
                # 记录错误但继续尝试
                error_msg = str(e)
                logger.warning(f"[VertexGemini] model {model} failed: {error_msg}")
                last_error = e
                
                # 如果是权限错误 (401/403)，通常换模型也没用，直接返回 False
                if "401" in error_msg or "403" in error_msg:
                    return False

        return False
    
    async def test_credential(self, credential: str, credential_type: str) -> Dict[str, Any]:
        """测试凭证可用性"""
        try:
            is_valid = await self.validate_token(credential)
            
            if is_valid:
                return {
                    "success": True,
                    "message": "Vertex AI 凭证验证成功",
                    "provider": "vertex-gemini",
                    "credential_type": credential_type,
                    "data": {
                        "valid": True,
                        "remaining_queries": -1  # Vertex AI API Key usually doesn't have a simple remaining count
                    }
                }
            else:
                return {
                    "success": False,
                    "message": "Vertex AI 凭证无效",
                    "provider": "vertex-gemini",
                    "error_code": "INVALID_KEY",
                    "data": {"valid": False}
                }
        except Exception as e:
            return {
                "success": False,
                "message": str(e),
                "provider": "vertex-gemini",
                "error_code": "TEST_FAILED",
                "data": {"valid": False}
            }

    async def generate_image(
        self,
        prompt: str,
        model: str = "gemini-2.5-flash-image",
        n: int = 1,
        size: str = "1024x1024",
        quality: str = "standard",
        response_format: str = "b64_json",
        allowed_credentials: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        使用 Gemini 模型生成图片
        
        Args:
            prompt: 图片描述提示词
            model: 模型名称 (gemini-2.5-flash-image 或 gemini-3-pro-image-preview)
            n: 生成图片数量 (Gemini 目前只支持 1)
            size: 图片尺寸 (用于确定 aspect_ratio)
            quality: 图片质量 (standard 或 hd)
            response_format: 返回格式 (b64_json 或 url)
            allowed_credentials: 允许使用的凭证列表
            
        Returns:
            OpenAI 格式的图片生成响应
        """
        from google.genai import types
        import base64
        import time
        import uuid
        
        # 移除 provider 前缀
        if "/" in model:
            model = model.split("/", 1)[1]
        
        # 验证模型
        if not model.endswith("-image") and "image" not in model.lower():
            # 默认使用图片生成模型
            model = "gemini-2.5-flash-image"
        
        # 获取 API Key
        api_key = await self._get_api_key(allowed_credentials)
        
        # 创建客户端
        client = self._get_client(api_key)
        
        # 解析尺寸到 aspect_ratio
        aspect_ratio = self._parse_size_to_aspect_ratio(size)
        
        # 确定 image_size (仅 gemini-3-pro-image-preview 支持)
        image_size = None
        if quality == "hd" and "gemini-3" in model:
            image_size = "2K"  # 支持 2K 或 4K
        
        # 构建配置
        config_kwargs = {
            "response_modalities": ["Image", "Text"],  # 同时返回图片和文本描述
        }
        
        # 添加 image_config
        image_config_kwargs = {}
        if aspect_ratio:
            image_config_kwargs["aspect_ratio"] = aspect_ratio
        if image_size:
            image_config_kwargs["image_size"] = image_size
        
        if image_config_kwargs:
            config_kwargs["image_config"] = types.ImageConfig(**image_config_kwargs)
        
        config = types.GenerateContentConfig(**config_kwargs)
        
        try:
            logger.info(f"[VertexGemini] Generating image with model={model}, prompt={prompt[:50]}...")
            
            # 调用 Gemini 生成图片
            import asyncio
            response = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: client.models.generate_content(
                    model=model,
                    contents=[prompt],
                    config=config,
                )
            )
            
            # 解析响应
            images_data = []
            revised_prompt = None
            
            if response.candidates and len(response.candidates) > 0:
                candidate = response.candidates[0]
                if hasattr(candidate, 'content') and candidate.content:
                    for part in candidate.content.parts:
                        # 图片数据
                        if hasattr(part, 'inline_data') and part.inline_data:
                            inline_data = part.inline_data
                            if hasattr(inline_data, 'data') and inline_data.data:
                                # 获取图片数据
                                image_bytes = inline_data.data
                                if isinstance(image_bytes, str):
                                    # 已经是 base64 字符串
                                    b64_data = image_bytes
                                else:
                                    # bytes 需要编码
                                    b64_data = base64.b64encode(image_bytes).decode('utf-8')
                                
                                images_data.append({
                                    "b64_json": b64_data,
                                    "revised_prompt": revised_prompt
                                })
                        # 文本描述（作为 revised_prompt）
                        elif hasattr(part, 'text') and part.text:
                            revised_prompt = part.text
            
            # 如果没有生成图片
            if not images_data:
                # 检查是否有文本响应（可能是安全过滤）
                if response.text:
                    logger.warning(f"[VertexGemini] Image generation returned text only: {response.text[:100]}")
                    raise Exception(f"图片生成失败: {response.text}")
                raise Exception("图片生成失败: 未返回图片数据")
            
            # 更新 revised_prompt
            for img in images_data:
                if img.get("revised_prompt") is None:
                    img["revised_prompt"] = revised_prompt
            
            # 记录用量
            if hasattr(response, 'usage_metadata') and response.usage_metadata:
                prompt_tokens = getattr(response.usage_metadata, 'prompt_token_count', 0) or 0
                completion_tokens = getattr(response.usage_metadata, 'candidates_token_count', 0) or 0
                await self._record_usage(model, prompt_tokens, completion_tokens)
            
            logger.info(f"[VertexGemini] Image generation successful: {len(images_data)} images")
            
            # 返回 OpenAI 格式响应
            return {
                "created": int(time.time()),
                "data": images_data
            }
            
        except Exception as e:
            logger.error(f"[VertexGemini] Image generation failed: {e}")
            raise

    def _parse_size_to_aspect_ratio(self, size: str) -> Optional[str]:
        """
        将 OpenAI 格式的 size 转换为 Gemini aspect_ratio
        
        Args:
            size: OpenAI 格式尺寸 (如 "1024x1024", "1792x1024")
            
        Returns:
            Gemini aspect_ratio (如 "1:1", "16:9")
        """
        size_to_ratio = {
            "256x256": "1:1",
            "512x512": "1:1",
            "1024x1024": "1:1",
            "1792x1024": "16:9",
            "1024x1792": "9:16",
            "1536x1024": "3:2",
            "1024x1536": "2:3",
            "1280x720": "16:9",
            "720x1280": "9:16",
            "1920x1080": "16:9",
            "1080x1920": "9:16",
        }
        return size_to_ratio.get(size, "1:1")

