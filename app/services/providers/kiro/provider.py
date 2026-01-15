# app/services/providers/kiro/provider.py
"""
Kiro Provider 实现 - AWS CodeWhisperer API

Kiro 是 AWS 的 AI 编程助手，使用 CodeWhisperer API。
支持两种认证方式：
- Social: 使用 Kiro IDE 的社交登录凭证
- IdC: 使用 AWS IAM Identity Center 凭证

凭证存储格式：
- credential_type: "kiro"
- credential_key: refresh_token
- account: 用户邮箱或 profile_arn
"""

from typing import Dict, List, Any, AsyncGenerator, Union, Optional
from dataclasses import dataclass, field
import httpx
import json
import time
import uuid
import hashlib
import platform
import subprocess

from app.services.providers.base import (
    BaseProvider,
    ProviderConfig,
    ModelInfo,
    ProviderCapability,
)
from app.core.exception import ProviderException, ProviderErrorCode
from app.core.logger import logger
from app.services.usage import get_usage_service
from app.core.credential_storage import (
    CREDENTIAL_STATUS_ACTIVE,
)


# Kiro 凭证类型常量
CREDENTIAL_TYPE_KIRO = "kiro"

# Kiro 版本号
KIRO_VERSION = "0.1.25"


def get_machine_id() -> str:
    """
    获取系统 Machine ID
    
    - macOS: 使用 IOPlatformUUID
    - Linux: 使用 /etc/machine-id
    - Windows: 使用 WMI
    """
    try:
        if platform.system() == "Darwin":
            # macOS
            result = subprocess.run(
                ["ioreg", "-rd1", "-c", "IOPlatformExpertDevice"],
                capture_output=True,
                text=True
            )
            for line in result.stdout.split("\n"):
                if "IOPlatformUUID" in line:
                    uuid_str = line.split("=")[1].strip().strip('"').lower()
                    return uuid_str
        elif platform.system() == "Linux":
            # Linux
            try:
                with open("/etc/machine-id", "r") as f:
                    return f.read().strip().lower()
            except FileNotFoundError:
                with open("/var/lib/dbus/machine-id", "r") as f:
                    return f.read().strip().lower()
        elif platform.system() == "Windows":
            # Windows
            result = subprocess.run(
                ["wmic", "csproduct", "get", "UUID"],
                capture_output=True,
                text=True,
                creationflags=0x08000000  # CREATE_NO_WINDOW
            )
            lines = result.stdout.strip().split("\n")
            if len(lines) > 1:
                return lines[1].strip().lower()
    except Exception as e:
        logger.warning(f"[KiroProvider] 获取 Machine ID 失败: {e}")
    
    return "00000000-0000-0000-0000-000000000000"


def generate_machine_id_from_credentials(
    profile_arn: Optional[str] = None,
    client_id: Optional[str] = None
) -> str:
    """
    根据凭证信息生成唯一的 Machine ID
    
    每个凭证生成独立的 Machine ID，避免多账号共用同一指纹被检测。
    优先级：profileArn > clientId > 系统硬件 ID
    """
    unique_key = None
    
    if profile_arn and profile_arn.strip():
        unique_key = profile_arn
    elif client_id and client_id.strip():
        unique_key = client_id
    else:
        unique_key = get_machine_id()
    
    # SHA256 哈希
    return hashlib.sha256(unique_key.encode()).hexdigest()


def get_system_runtime_info() -> tuple:
    """
    获取系统运行时信息
    
    Returns:
        (os_name, node_version) 元组
    """
    system = platform.system()
    
    if system == "Darwin":
        try:
            result = subprocess.run(
                ["sw_vers", "-productVersion"],
                capture_output=True,
                text=True
            )
            version = result.stdout.strip() or "14.0"
            os_name = f"macos#{version}"
        except Exception:
            os_name = "macos#14.0"
    elif system == "Linux":
        try:
            result = subprocess.run(
                ["uname", "-r"],
                capture_output=True,
                text=True
            )
            version = result.stdout.strip() or "5.15.0"
            os_name = f"linux#{version}"
        except Exception:
            os_name = "linux#5.15.0"
    elif system == "Windows":
        os_name = "windows#10.0"
    else:
        os_name = "other#1.0"
    
    # Node.js 版本（Kiro IDE 使用 Electron）
    node_version = "20.18.0"
    
    return os_name, node_version


@dataclass
class KiroCredentials:
    """Kiro 凭证数据"""
    access_token: Optional[str] = None
    refresh_token: Optional[str] = None
    client_id: Optional[str] = None
    client_secret: Optional[str] = None
    profile_arn: Optional[str] = None
    expires_at: Optional[str] = None
    expire: Optional[str] = None
    region: str = "us-east-1"
    auth_method: str = "social"  # "social" 或 "idc"
    client_id_hash: Optional[str] = None
    last_refresh: Optional[str] = None
    
    def is_token_expired(self) -> bool:
        """检查 Token 是否已过期"""
        import datetime
        
        # 优先检查 RFC3339 格式
        if self.expire:
            try:
                expires = datetime.datetime.fromisoformat(self.expire.replace("Z", "+00:00"))
                now = datetime.datetime.now(datetime.timezone.utc)
                # 提前 5 分钟判断为过期
                return expires <= now + datetime.timedelta(minutes=5)
            except Exception:
                pass
        
        # 兼容时间戳格式
        if self.expires_at:
            try:
                expires_timestamp = int(self.expires_at)
                now = int(time.time())
                return now >= (expires_timestamp - 300)
            except Exception:
                pass
        
        # 没有过期时间，保守地认为需要刷新
        return True
    
    def is_idc_config_complete(self) -> bool:
        """检查 IdC 认证配置是否完整"""
        return bool(self.client_id) and bool(self.client_secret)


@dataclass
class KiroConfig(ProviderConfig):
    """
    Kiro 特有配置
    """
    region: str = "us-east-1"
    timeout: int = 120
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        base = super().to_dict()
        base.update({
            "region": self.region,
        })
        return base


class KiroProvider(BaseProvider):
    """
    Kiro Provider 实现
    
    使用 AWS CodeWhisperer API，支持 Social 和 IdC 两种认证方式。
    提供 Claude 模型的访问能力。
    """
    
    name = "kiro"
    display_name = "Kiro (AWS)"
    
    # 支持的模型列表（Kiro 提供 Claude 模型）
    MODELS = [
        ModelInfo(
            "claude-sonnet-4-5",
            "Claude Sonnet 4.5",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            64000,
            200000,
            is_default=True
        ),
        ModelInfo(
            "claude-sonnet-4",
            "Claude Sonnet 4",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            64000,
            200000
        ),
        ModelInfo(
            "claude-haiku-4-5",
            "Claude Haiku 4.5",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            64000,
            200000
        ),
        ModelInfo(
            "claude-opus-4-5",
            "Claude Opus 4.5",
            [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING],
            64000,
            200000
        ),
    ]
    
    def __init__(self, config: KiroConfig = None):
        """初始化 KiroProvider"""
        if config is None:
            config = KiroConfig(enabled=False)
        
        super().__init__(config)
        self.config: KiroConfig = config
        self._current_credential = None
        self._current_credentials: Optional[KiroCredentials] = None
        logger.info(f"[KiroProvider] 初始化完成，启用状态: {self._enabled}")
    
    def _get_base_url(self, region: str = "us-east-1") -> str:
        """获取 API 基础 URL"""
        return f"https://codewhisperer.{region}.amazonaws.com/generateAssistantResponse"
    
    def _get_refresh_url(self, region: str = "us-east-1", auth_method: str = "social") -> str:
        """获取 Token 刷新 URL"""
        if auth_method.lower() == "idc":
            return f"https://oidc.{region}.amazonaws.com/token"
        else:
            return f"https://prod.{region}.auth.desktop.kiro.dev/refreshToken"
    
    async def _get_next_credential(self) -> Optional[KiroCredentials]:
        """
        获取下一个可用凭证（使用 Round Robin）
        
        Returns:
            KiroCredentials 或 None
        """
        from app.services.token.manager_v2 import credential_manager
        
        # 使用 Round Robin 选择凭证
        credential = await credential_manager.select_credential_round_robin("kiro")
        
        if not credential:
            logger.warning("[KiroProvider] 没有可用的 Kiro 凭证")
            return None
        
        # 解析凭证数据
        try:
            # credential_key 存储的是 JSON 格式的凭证数据
            creds_data = json.loads(credential.credential_key)
            
            kiro_creds = KiroCredentials(
                access_token=creds_data.get("accessToken"),
                refresh_token=creds_data.get("refreshToken"),
                client_id=creds_data.get("clientId"),
                client_secret=creds_data.get("clientSecret"),
                profile_arn=creds_data.get("profileArn"),
                expires_at=creds_data.get("expiresAt"),
                expire=creds_data.get("expire"),
                region=creds_data.get("region", "us-east-1"),
                auth_method=creds_data.get("authMethod", "social"),
                client_id_hash=creds_data.get("clientIdHash"),
                last_refresh=creds_data.get("lastRefresh"),
            )
            
            self._current_credential = credential.credential_key
            return kiro_creds
            
        except json.JSONDecodeError as e:
            logger.error(f"[KiroProvider] 解析凭证失败: {e}")
            return None
    
    async def _refresh_token(self, creds: KiroCredentials) -> Optional[str]:
        """
        刷新 Token
        
        Args:
            creds: Kiro 凭证
            
        Returns:
            新的 access_token 或 None
        """
        if not creds.refresh_token:
            logger.error("[KiroProvider] 缺少 refresh_token")
            return None
        
        auth_method = creds.auth_method.lower()
        refresh_url = self._get_refresh_url(creds.region, auth_method)
        
        # 生成 Machine ID
        machine_id = generate_machine_id_from_credentials(
            creds.profile_arn,
            creds.client_id
        )
        
        logger.info(f"[KiroProvider] 刷新 Token，认证方式: {auth_method}")
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                if auth_method == "idc":
                    # IdC 认证
                    if not creds.is_idc_config_complete():
                        logger.error("[KiroProvider] IdC 认证配置不完整")
                        return None
                    
                    body = {
                        "refreshToken": creds.refresh_token,
                        "clientId": creds.client_id,
                        "clientSecret": creds.client_secret,
                        "grantType": "refresh_token"
                    }
                    
                    headers = {
                        "Content-Type": "application/json",
                        "Host": f"oidc.{creds.region}.amazonaws.com",
                        "x-amz-user-agent": f"aws-sdk-js/3.738.0 ua/2.1 os/other lang/js api/sso-oidc#3.738.0 m/E KiroIDE-{KIRO_VERSION}-{machine_id}",
                        "User-Agent": "node",
                        "Accept": "*/*",
                    }
                else:
                    # Social 认证
                    body = {"refreshToken": creds.refresh_token}
                    
                    headers = {
                        "User-Agent": f"KiroIDE-{KIRO_VERSION}-{machine_id}",
                        "Accept": "application/json, text/plain, */*",
                        "Content-Type": "application/json",
                    }
                
                response = await client.post(
                    refresh_url,
                    json=body,
                    headers=headers
                )
                
                if response.status_code != 200:
                    logger.error(f"[KiroProvider] Token 刷新失败: {response.status_code} - {response.text}")
                    return None
                
                data = response.json()
                
                # 提取新 token
                new_token = data.get("accessToken") or data.get("access_token")
                
                if new_token:
                    # 更新凭证
                    creds.access_token = new_token
                    
                    if data.get("refreshToken") or data.get("refresh_token"):
                        creds.refresh_token = data.get("refreshToken") or data.get("refresh_token")
                    
                    if data.get("profileArn"):
                        creds.profile_arn = data.get("profileArn")
                    
                    # 更新过期时间
                    expires_in = data.get("expiresIn") or data.get("expires_in")
                    if expires_in:
                        import datetime
                        expires_at = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=expires_in)
                        creds.expire = expires_at.isoformat()
                        creds.expires_at = str(int(expires_at.timestamp()))
                    
                    creds.last_refresh = datetime.datetime.now(datetime.timezone.utc).isoformat()
                    
                    logger.info("[KiroProvider] Token 刷新成功")
                    return new_token
                
                return None
                
        except Exception as e:
            logger.error(f"[KiroProvider] Token 刷新异常: {e}")
            return None
    
    async def _ensure_valid_token(self, creds: KiroCredentials) -> Optional[str]:
        """
        确保有有效的 access_token
        
        如果 token 过期，自动刷新。
        
        Args:
            creds: Kiro 凭证
            
        Returns:
            有效的 access_token 或 None
        """
        if creds.access_token and not creds.is_token_expired():
            return creds.access_token
        
        # Token 过期或不存在，尝试刷新
        return await self._refresh_token(creds)
    
    async def _record_credential_success(self, credential_key: str) -> None:
        """记录凭证调用成功"""
        from app.services.token.manager_v2 import credential_manager
        await credential_manager.reset_failure("kiro", credential_key)
    
    async def _record_credential_failure(self, credential_key: str, status: int, message: str) -> None:
        """记录凭证调用失败"""
        from app.services.token.manager_v2 import credential_manager
        await credential_manager.record_failure("kiro", credential_key, status, message)
    
    async def _get_credential_by_key(self, credential_key: str) -> Optional[KiroCredentials]:
        """
        根据凭证 key 获取凭证信息
        
        Args:
            credential_key: 凭证 key (JSON 格式的凭证数据)
            
        Returns:
            KiroCredentials 或 None
        """
        try:
            from app.core.credential_manager import credential_manager as storage_manager
            
            storage = storage_manager.get_storage()
            
            # Kiro 只支持 keys 类型
            record = await storage.get_by_key("kiro", "keys", credential_key)
            if record:
                # 解析凭证数据
                creds_data = json.loads(credential_key)
                
                kiro_creds = KiroCredentials(
                    access_token=creds_data.get("accessToken"),
                    refresh_token=creds_data.get("refreshToken"),
                    client_id=creds_data.get("clientId"),
                    client_secret=creds_data.get("clientSecret"),
                    profile_arn=creds_data.get("profileArn"),
                    expires_at=creds_data.get("expiresAt"),
                    expire=creds_data.get("expire"),
                    region=creds_data.get("region", "us-east-1"),
                    auth_method=creds_data.get("authMethod", "social"),
                    client_id_hash=creds_data.get("clientIdHash"),
                    last_refresh=creds_data.get("lastRefresh"),
                )
                
                self._current_credential = credential_key
                return kiro_creds
            
            return None
            
        except json.JSONDecodeError as e:
            logger.error(f"[KiroProvider] 解析凭证失败: {e}")
            return None
        except Exception as e:
            logger.error(f"[KiroProvider] 根据 key 获取凭证失败: {e}")
            return None
    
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
                model=f"kiro/{model}",
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                request_id=request_id,
            )
        except Exception as e:
            logger.warning(f"[KiroProvider] 记录用量失败: {e}")
    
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
                    "description": "是否启用 Kiro Provider"
                },
                "region": {
                    "type": "string",
                    "title": "Region",
                    "default": "us-east-1",
                    "description": "AWS Region"
                },
                "timeout": {
                    "type": "integer",
                    "title": "超时(秒)",
                    "default": 120,
                    "description": "请求超时时间"
                },
            }
        }
    
    def is_enabled(self) -> bool:
        """检查 Provider 是否启用"""
        return self._enabled
    
    async def validate_token(self, token: str) -> bool:
        """验证 Token 有效性"""
        # Kiro 凭证是 JSON 格式，尝试解析
        try:
            creds_data = json.loads(token)
            return bool(creds_data.get("refreshToken"))
        except Exception:
            return False

    def _transform_request(self, request: Dict[str, Any], profile_arn: Optional[str] = None) -> Dict[str, Any]:
        """
        将 OpenAI 格式请求转换为 CodeWhisperer 格式
        
        Args:
            request: OpenAI 格式的请求体
            profile_arn: AWS Profile ARN（Social 认证需要）
            
        Returns:
            CodeWhisperer 格式的请求体
        """
        messages = request.get("messages", [])
        
        # 提取系统消息
        system_prompt = ""
        user_messages = []
        
        for msg in messages:
            role = msg.get("role")
            content = msg.get("content", "")
            
            if isinstance(content, list):
                # 多部分内容，提取文本
                text_parts = [p.get("text", "") for p in content if p.get("type") == "text"]
                content = "\n".join(text_parts)
            
            if role == "system":
                system_prompt = content
            else:
                user_messages.append({
                    "role": role,
                    "content": content
                })
        
        # 构建当前消息
        current_content = ""
        if user_messages:
            last_msg = user_messages[-1]
            if last_msg["role"] == "user":
                current_content = last_msg["content"]
                user_messages = user_messages[:-1]
        
        # 构建历史消息
        history = []
        for msg in user_messages:
            if msg["role"] == "user":
                history.append({
                    "userInputMessage": {
                        "content": msg["content"]
                    }
                })
            elif msg["role"] == "assistant":
                history.append({
                    "assistantResponseMessage": {
                        "content": msg["content"]
                    }
                })
        
        # 构建 CodeWhisperer 请求
        cw_request = {
            "conversationState": {
                "currentMessage": {
                    "userInputMessage": {
                        "content": current_content,
                        "userInputMessageContext": {}
                    }
                },
                "chatTriggerType": "MANUAL",
            }
        }
        
        # 添加历史消息
        if history:
            cw_request["conversationState"]["history"] = history
        
        # 添加系统提示
        if system_prompt:
            cw_request["conversationState"]["currentMessage"]["userInputMessage"]["userInputMessageContext"]["customizationArn"] = None
        
        # 添加 Profile ARN（Social 认证需要）
        if profile_arn:
            cw_request["profileArn"] = profile_arn
        
        return cw_request
    
    def _transform_response(self, response_text: str) -> Dict:
        """
        将 CodeWhisperer 响应转换为 OpenAI 格式
        
        CodeWhisperer 返回的是 SSE 格式的流式响应，需要解析。
        
        Args:
            response_text: 响应文本
            
        Returns:
            OpenAI 格式的响应
        """
        content = ""
        
        # 解析 SSE 响应
        for line in response_text.split("\n"):
            if line.startswith("data:"):
                try:
                    data = json.loads(line[5:].strip())
                    if "assistantResponseEvent" in data:
                        event = data["assistantResponseEvent"]
                        if "content" in event:
                            content += event["content"]
                except json.JSONDecodeError:
                    continue
        
        return {
            "id": f"chatcmpl-{str(uuid.uuid4())[:8]}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": "kiro",
            "choices": [{
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": content
                },
                "finish_reason": "stop"
            }],
            "usage": {
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0
            }
        }
    
    async def _stream_response(
        self,
        client: httpx.AsyncClient,
        url: str,
        request_body: Dict,
        headers: Dict,
        credential_key: Optional[str]
    ) -> AsyncGenerator[str, None]:
        """
        处理流式响应
        
        Args:
            client: HTTP 客户端
            url: API URL
            request_body: 请求体
            headers: 请求头
            credential_key: 凭证 key
            
        Yields:
            SSE 格式的响应行
        """
        try:
            async with client.stream(
                "POST",
                url,
                json=request_body,
                headers=headers,
            ) as response:
                if response.status_code != 200:
                    error_text = await response.aread()
                    if credential_key:
                        await self._record_credential_failure(
                            credential_key,
                            response.status_code,
                            error_text.decode()[:200]
                        )
                    raise ProviderException(
                        message=f"API error: {response.status_code}",
                        error_code=ProviderErrorCode.PROVIDER_ERROR,
                        provider=self.name,
                    )
                
                # 记录成功
                if credential_key:
                    await self._record_credential_success(credential_key)
                
                # 发送开始消息
                start_chunk = {
                    "id": f"chatcmpl-{str(uuid.uuid4())[:8]}",
                    "object": "chat.completion.chunk",
                    "created": int(time.time()),
                    "model": "kiro",
                    "choices": [{
                        "index": 0,
                        "delta": {"role": "assistant", "content": ""},
                        "finish_reason": None
                    }]
                }
                yield f"data: {json.dumps(start_chunk)}\n\n"
                
                # 追踪内容长度以进行估算
                content_length = 0
                
                # 处理流式响应
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    
                    if line.startswith("data:"):
                        try:
                            data = json.loads(line[5:].strip())
                            
                            if "assistantResponseEvent" in data:
                                event = data["assistantResponseEvent"]
                                content = event.get("content", "")
                                
                                if content:
                                    content_length += len(content)
                                    chunk = {
                                        "id": f"chatcmpl-{str(uuid.uuid4())[:8]}",
                                        "object": "chat.completion.chunk",
                                        "created": int(time.time()),
                                        "model": "kiro",
                                        "choices": [{
                                            "index": 0,
                                            "delta": {"content": content},
                                            "finish_reason": None
                                        }]
                                    }
                                    yield f"data: {json.dumps(chunk)}\n\n"
                            
                            elif "messageMetadataEvent" in data:
                                # 消息结束
                                end_chunk = {
                                    "id": f"chatcmpl-{str(uuid.uuid4())[:8]}",
                                    "object": "chat.completion.chunk",
                                    "created": int(time.time()),
                                    "model": "kiro",
                                    "choices": [{
                                        "index": 0,
                                        "delta": {},
                                        "finish_reason": "stop"
                                    }]
                                }
                                yield f"data: {json.dumps(end_chunk)}\n\n"
                                
                        except json.JSONDecodeError:
                            continue
                
                yield "data: [DONE]\n\n"
                
                # 记录用量统计 (估算)
                estimated_prompt_tokens = 0
                messages = request_body.get("conversationState", {}).get("history", [])
                curr_msg = request_body.get("conversationState", {}).get("currentMessage", {}).get("userInputMessage", {}).get("content", "")
                input_len = len(curr_msg) + sum(len(str(m)) for m in messages)
                estimated_prompt_tokens = input_len // 3
                estimated_completion_tokens = content_length // 3
                
                await self._record_usage(
                    model="kiro",
                    prompt_tokens=estimated_prompt_tokens,
                    completion_tokens=estimated_completion_tokens,
                    request_id=f"kiro-stream-{str(uuid.uuid4())[:8]}"
                )
                
        except ProviderException:
            raise
        except Exception as e:
            logger.error(f"[KiroProvider] 流式响应错误: {e}")
            raise ProviderException(
                message=f"Stream error: {e}",
                error_code=ProviderErrorCode.PROVIDER_ERROR,
                provider=self.name,
            )
    
    async def chat_completion(
        self,
        request: Dict[str, Any],
        stream: bool = False
    ) -> Union[AsyncGenerator[str, None], Dict]:
        """
        执行聊天补全请求
        
        Args:
            request: OpenAI 格式的请求体
            stream: 是否使用流式响应
            
        Returns:
            流式: AsyncGenerator 产生 SSE 格式的响应行
            非流式: Dict 格式的完整响应
        """
        if not self.is_enabled():
            raise ProviderException(
                message="Kiro Provider is not enabled",
                error_code=ProviderErrorCode.PROVIDER_DISABLED,
                provider=self.name,
            )
        
        # 移除内部使用的字段
        request.pop("_provider", None)
        specified_credential = request.pop("_credential", None)
        
        # 获取凭证
        creds = None
        if specified_credential:
            creds = await self._get_credential_by_key(specified_credential)
            if creds:
                logger.debug(f"[KiroProvider] 使用指定凭证: {specified_credential[:10]}...")
            else:
                logger.warning(f"[KiroProvider] 指定凭证不存在: {specified_credential[:10]}..., 回退到自动选择")
        
        if not creds:
            creds = await self._get_next_credential()
        
        if not creds:
            raise ProviderException(
                message="No available Kiro credentials",
                error_code=ProviderErrorCode.AUTH_FAILED,
                provider=self.name,
            )
        
        self._current_credentials = creds
        
        # 确保有有效的 access_token
        access_token = await self._ensure_valid_token(creds)
        
        if not access_token:
            raise ProviderException(
                message="Failed to get valid access token",
                error_code=ProviderErrorCode.AUTH_FAILED,
                provider=self.name,
            )
        
        # 转换请求格式
        profile_arn = creds.profile_arn if creds.auth_method.lower() == "social" else None
        cw_request = self._transform_request(request, profile_arn)
        
        # 构建请求 URL 和头
        url = self._get_base_url(creds.region)
        
        # 生成 Machine ID
        machine_id = generate_machine_id_from_credentials(
            creds.profile_arn,
            creds.client_id
        )
        os_name, node_version = get_system_runtime_info()
        
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "x-amz-user-agent": f"aws-sdk-js/3.738.0 ua/2.1 os/{os_name} lang/js md/nodejs#{node_version} api/codewhispererruntime#3.738.0 m/E KiroIDE-{KIRO_VERSION}-{machine_id}",
            "User-Agent": f"KiroIDE-{KIRO_VERSION}-{machine_id}",
        }
        
        logger.debug(f"[KiroProvider] 处理请求，模型: {request.get('model')}, 流式: {stream}")
        
        try:
            async with httpx.AsyncClient(timeout=self.config.timeout) as client:
                if stream:
                    return self._stream_response(
                        client, url, cw_request, headers, self._current_credential
                    )
                else:
                    response = await client.post(
                        url,
                        json=cw_request,
                        headers=headers,
                    )
                    
                    if response.status_code != 200:
                        if self._current_credential:
                            await self._record_credential_failure(
                                self._current_credential,
                                response.status_code,
                                response.text[:200]
                            )
                        raise ProviderException(
                            message=f"API error: {response.status_code} - {response.text}",
                            error_code=ProviderErrorCode.PROVIDER_ERROR,
                            provider=self.name,
                        )
                    
                    # 记录成功
                    if self._current_credential:
                        await self._record_credential_success(self._current_credential)
                    
                    # 转换响应格式
                    result = self._transform_response(response.text)
                    
                    # 记录用量 (估算)
                    usage = result.get("usage", {})
                    prompt_tokens = usage.get("prompt_tokens", 0)
                    completion_tokens = usage.get("completion_tokens", 0)
                    
                    if prompt_tokens == 0 or completion_tokens == 0:
                        # 从请求中估算
                        messages = request.get("messages", [])
                        input_len = sum(len(str(m.get("content", ""))) for m in messages)
                        prompt_tokens = input_len // 3
                        
                        # 从响应中估算
                        content = result.get("choices", [{}])[0].get("message", {}).get("content", "")
                        completion_tokens = len(content) // 3
                    
                    request_id = f"kiro-{result.get('id', str(uuid.uuid4())[:8])}"
                    await self._record_usage(
                        model=request.get("model", "kiro"),
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        request_id=request_id,
                    )
                    
                    return result
                    
        except ProviderException:
            raise
        except httpx.TimeoutException as e:
            logger.error(f"[KiroProvider] 请求超时: {e}")
            if self._current_credential:
                await self._record_credential_failure(self._current_credential, 408, str(e))
            raise ProviderException(
                message=f"Request timeout: {e}",
                error_code=ProviderErrorCode.TIMEOUT_ERROR,
                provider=self.name,
            )
        except httpx.RequestError as e:
            logger.error(f"[KiroProvider] 网络错误: {e}")
            raise ProviderException(
                message=f"Network error: {e}",
                error_code=ProviderErrorCode.NETWORK_ERROR,
                provider=self.name,
            )
        except Exception as e:
            logger.error(f"[KiroProvider] 未知错误: {e}")
            raise ProviderException(
                message=f"Unexpected error: {e}",
                error_code=ProviderErrorCode.PROVIDER_ERROR,
                provider=self.name,
            )
