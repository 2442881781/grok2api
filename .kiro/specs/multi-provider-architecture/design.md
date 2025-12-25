# Design Document: Multi-Provider Architecture

## Overview

本设计文档描述了将现有 Grok 单一提供商架构重构为支持多 AI 提供商的可扩展架构。采用策略模式（Strategy Pattern）和工厂模式（Factory Pattern）实现 Provider 抽象层，通过注册中心管理 Provider 生命周期，使用 `provider/model` 命名规范解决模型路由问题。

## Architecture

### 整体架构图

```mermaid
graph TB
    subgraph "Frontend (Vue.js)"
        UI[Settings Page]
        Chat[Chat Page]
        Models[Model Selector]
    end
    
    subgraph "API Layer"
        API["/v1/chat/completions"]
        ModelsAPI["/v1/models"]
        AdminAPI["/admin/settings"]
    end
    
    subgraph "Core Layer"
        Router[Model Router]
        Registry[Provider Registry]
        Config[Config Manager]
    end
    
    subgraph "Provider Layer"
        BP[Base Provider]
        GP[Grok Provider]
        OP[OpenAI Provider]
        CP[Claude Provider]
        GMP[Gemini Provider]
    end
    
    subgraph "Storage Layer"
        Storage[Storage Abstraction]
        File[File Storage]
        MySQL[MySQL Storage]
        Redis[Redis Storage]
    end
    
    Chat --> API
    Models --> ModelsAPI
    UI --> AdminAPI
    
    API --> Router
    ModelsAPI --> Registry
    AdminAPI --> Config
    
    Router --> Registry
    Registry --> BP
    BP --> GP
    BP --> OP
    BP --> CP
    BP --> GMP
    
    Config --> Storage
    Storage --> File
    Storage --> MySQL
    Storage --> Redis
```


## Components and Interfaces

### 1. Base Provider (抽象基类)

```python
# app/services/providers/base.py
from abc import ABC, abstractmethod
from typing import Dict, List, Any, Optional, AsyncGenerator
from dataclasses import dataclass
from enum import Enum

class ProviderCapability(Enum):
    """Provider 能力枚举"""
    CHAT = "chat"
    VISION = "vision"
    IMAGE_GEN = "image_generation"
    VIDEO_GEN = "video_generation"
    REASONING = "reasoning"
    STREAMING = "streaming"

@dataclass
class ModelInfo:
    """模型信息"""
    id: str                          # 模型ID (不含provider前缀)
    name: str                        # 显示名称
    capabilities: List[ProviderCapability]
    max_tokens: int
    context_window: int
    is_default: bool = False

@dataclass
class ProviderConfig:
    """Provider 配置基类"""
    enabled: bool = True
    api_key: str = ""
    base_url: str = ""
    proxy_url: str = ""
    timeout: int = 120
    max_retries: int = 3

class BaseProvider(ABC):
    """Provider 抽象基类 - 所有 Provider 必须实现此接口"""
    
    # 类属性 - 子类必须定义
    name: str = ""                   # 唯一标识符 (如 "grok", "openai")
    display_name: str = ""           # 显示名称 (如 "Grok", "OpenAI")
    
    def __init__(self, config: ProviderConfig):
        self.config = config
        self._enabled = config.enabled
    
    @property
    @abstractmethod
    def supported_models(self) -> List[ModelInfo]:
        """返回支持的模型列表"""
        pass
    
    @property
    @abstractmethod
    def config_schema(self) -> Dict[str, Any]:
        """返回配置 JSON Schema，用于前端动态渲染表单"""
        pass
    
    @abstractmethod
    async def chat_completion(
        self, 
        request: Dict[str, Any],
        stream: bool = False
    ) -> AsyncGenerator[Dict, None] | Dict:
        """执行聊天补全请求"""
        pass
    
    @abstractmethod
    async def validate_token(self, token: str) -> bool:
        """验证 Token 有效性"""
        pass
    
    def get_full_model_id(self, model: str) -> str:
        """获取完整模型ID (provider/model)"""
        return f"{self.name}/{model}"
    
    def is_enabled(self) -> bool:
        """检查 Provider 是否启用"""
        return self._enabled and bool(self.config.api_key or self.name == "grok")
```

### 2. Provider Registry (注册中心)

```python
# app/services/providers/registry.py
from typing import Dict, Optional, List, Type
from app.services.providers.base import BaseProvider, ModelInfo

class ProviderRegistry:
    """Provider 注册中心 - 单例模式"""
    
    _instance: Optional['ProviderRegistry'] = None
    _providers: Dict[str, BaseProvider] = {}
    _model_mapping: Dict[str, str] = {}  # model_id -> provider_name
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def register(self, provider: BaseProvider) -> None:
        """注册 Provider"""
        self._providers[provider.name] = provider
        # 更新模型映射
        for model in provider.supported_models:
            full_id = provider.get_full_model_id(model.id)
            self._model_mapping[full_id] = provider.name
    
    def unregister(self, name: str) -> None:
        """注销 Provider"""
        if name in self._providers:
            del self._providers[name]
    
    def get_provider(self, name: str) -> Optional[BaseProvider]:
        """获取 Provider 实例"""
        return self._providers.get(name)
    
    def get_provider_for_model(self, model_id: str) -> Optional[BaseProvider]:
        """根据模型ID获取 Provider"""
        # 解析 provider/model 格式
        if "/" in model_id:
            provider_name, _ = model_id.split("/", 1)
            return self.get_provider(provider_name)
        # 无前缀时查找默认映射
        return self._find_default_provider(model_id)
    
    def list_providers(self) -> List[BaseProvider]:
        """列出所有 Provider"""
        return list(self._providers.values())
    
    def list_enabled_providers(self) -> List[BaseProvider]:
        """列出所有启用的 Provider"""
        return [p for p in self._providers.values() if p.is_enabled()]
    
    def list_all_models(self) -> List[Dict]:
        """列出所有可用模型"""
        models = []
        for provider in self.list_enabled_providers():
            for model in provider.supported_models:
                models.append({
                    "id": provider.get_full_model_id(model.id),
                    "provider": provider.name,
                    "provider_display": provider.display_name,
                    "name": model.name,
                    "capabilities": [c.value for c in model.capabilities],
                    "max_tokens": model.max_tokens
                })
        return models

# 全局实例
provider_registry = ProviderRegistry()
```


### 3. Model Router (模型路由器)

```python
# app/services/providers/router.py
from typing import Dict, Any, AsyncGenerator, Optional
from app.services.providers.registry import provider_registry
from app.core.exception import ProviderException

class ModelRouter:
    """模型路由器 - 根据模型名称路由请求到对应 Provider"""
    
    # 默认 Provider 映射 (无前缀时使用)
    DEFAULT_MAPPINGS: Dict[str, str] = {
        "gpt-4": "openai",
        "gpt-4-turbo": "openai",
        "gpt-4o": "openai",
        "gpt-3.5-turbo": "openai",
        "claude-3-opus": "claude",
        "claude-3-sonnet": "claude",
        "claude-3.5-sonnet": "claude",
        "gemini-pro": "gemini",
        "gemini-1.5-pro": "gemini",
        "grok-3": "grok",
        "grok-4.1": "grok",
    }
    
    @classmethod
    def parse_model_id(cls, model_id: str) -> tuple[str, str]:
        """解析模型ID，返回 (provider_name, model_name)"""
        if "/" in model_id:
            provider, model = model_id.split("/", 1)
            return provider, model
        # 无前缀，使用默认映射
        provider = cls.DEFAULT_MAPPINGS.get(model_id)
        if not provider:
            raise ProviderException(
                f"Unknown model: {model_id}. Use provider/model format or configure default mapping.",
                "MODEL_NOT_FOUND"
            )
        return provider, model_id
    
    @classmethod
    async def route_chat_completion(
        cls,
        request: Dict[str, Any]
    ) -> AsyncGenerator[Dict, None] | Dict:
        """路由聊天补全请求"""
        model_id = request.get("model", "")
        provider_name, model_name = cls.parse_model_id(model_id)
        
        provider = provider_registry.get_provider(provider_name)
        if not provider:
            raise ProviderException(
                f"Provider not found: {provider_name}",
                "PROVIDER_NOT_FOUND"
            )
        
        if not provider.is_enabled():
            raise ProviderException(
                f"Provider disabled: {provider_name}",
                "PROVIDER_DISABLED"
            )
        
        # 更新请求中的模型名称（去掉 provider 前缀）
        request["model"] = model_name
        request["_provider"] = provider_name
        
        stream = request.get("stream", False)
        return await provider.chat_completion(request, stream=stream)

model_router = ModelRouter()
```

### 4. Grok Provider 实现

```python
# app/services/providers/grok/provider.py
from typing import Dict, List, Any, AsyncGenerator
from app.services.providers.base import (
    BaseProvider, ProviderConfig, ModelInfo, ProviderCapability
)
from app.services.grok.client import GrokClient
from app.services.grok.token import token_manager

class GrokConfig(ProviderConfig):
    """Grok 特有配置"""
    cf_clearance: str = ""
    x_statsig_id: str = ""
    dynamic_statsig: bool = True
    filtered_tags: str = "xaiartifact,xai:tool_usage_card"
    show_thinking: bool = True
    temporary: bool = False
    proxy_pool_url: str = ""
    proxy_pool_interval: int = 300

class GrokProvider(BaseProvider):
    """Grok Provider 实现"""
    
    name = "grok"
    display_name = "Grok (xAI)"
    
    MODELS = [
        ModelInfo("grok-3", "Grok 3", [ProviderCapability.CHAT, ProviderCapability.STREAMING], 8192, 131072),
        ModelInfo("grok-3-vision", "Grok 3 Vision", [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING], 8192, 131072),
        ModelInfo("grok-4.1", "Grok 4.1", [ProviderCapability.CHAT, ProviderCapability.STREAMING], 8192, 131072, is_default=True),
        ModelInfo("grok-4.1-vision", "Grok 4.1 Vision", [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING], 8192, 131072),
        ModelInfo("grok-3-reasoning", "Grok 3 Reasoning", [ProviderCapability.CHAT, ProviderCapability.REASONING, ProviderCapability.STREAMING], 16384, 131072),
        ModelInfo("grok-imagine-0.9", "Grok Imagine", [ProviderCapability.IMAGE_GEN, ProviderCapability.VIDEO_GEN], 1024, 4096),
    ]
    
    def __init__(self, config: GrokConfig):
        super().__init__(config)
        self.config: GrokConfig = config
    
    @property
    def supported_models(self) -> List[ModelInfo]:
        return self.MODELS
    
    @property
    def config_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "enabled": {"type": "boolean", "title": "启用", "default": True},
                "cf_clearance": {"type": "string", "title": "CF Clearance"},
                "x_statsig_id": {"type": "string", "title": "X Statsig ID"},
                "dynamic_statsig": {"type": "boolean", "title": "动态 Statsig", "default": True},
                "proxy_url": {"type": "string", "title": "服务代理"},
                "proxy_pool_url": {"type": "string", "title": "代理池 URL"},
                "proxy_pool_interval": {"type": "integer", "title": "代理池刷新间隔(秒)", "default": 300},
                "filtered_tags": {"type": "string", "title": "过滤标签"},
                "show_thinking": {"type": "boolean", "title": "显示思考", "default": True},
                "temporary": {"type": "boolean", "title": "临时会话", "default": False},
                "timeout": {"type": "integer", "title": "超时(秒)", "default": 120},
            }
        }
    
    async def chat_completion(self, request: Dict[str, Any], stream: bool = False) -> AsyncGenerator[Dict, None] | Dict:
        """调用 Grok API"""
        request["stream"] = stream
        return await GrokClient.openai_to_grok(request)
    
    async def validate_token(self, token: str) -> bool:
        """验证 Grok Token"""
        return await token_manager.validate_token(token)
    
    def is_enabled(self) -> bool:
        """Grok 使用 token pool，不需要 api_key"""
        return self._enabled
```


### 5. OpenAI Provider 实现

```python
# app/services/providers/openai/provider.py
from typing import Dict, List, Any, AsyncGenerator
import httpx
from app.services.providers.base import (
    BaseProvider, ProviderConfig, ModelInfo, ProviderCapability
)

class OpenAIConfig(ProviderConfig):
    """OpenAI 特有配置"""
    organization_id: str = ""
    base_url: str = "https://api.openai.com/v1"

class OpenAIProvider(BaseProvider):
    """OpenAI Provider 实现"""
    
    name = "openai"
    display_name = "OpenAI"
    
    MODELS = [
        ModelInfo("gpt-4", "GPT-4", [ProviderCapability.CHAT, ProviderCapability.STREAMING], 8192, 8192),
        ModelInfo("gpt-4-turbo", "GPT-4 Turbo", [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING], 4096, 128000),
        ModelInfo("gpt-4o", "GPT-4o", [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING], 4096, 128000, is_default=True),
        ModelInfo("gpt-4o-mini", "GPT-4o Mini", [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING], 16384, 128000),
        ModelInfo("gpt-3.5-turbo", "GPT-3.5 Turbo", [ProviderCapability.CHAT, ProviderCapability.STREAMING], 4096, 16385),
        ModelInfo("o1", "O1", [ProviderCapability.CHAT, ProviderCapability.REASONING, ProviderCapability.STREAMING], 100000, 200000),
        ModelInfo("o1-mini", "O1 Mini", [ProviderCapability.CHAT, ProviderCapability.REASONING, ProviderCapability.STREAMING], 65536, 128000),
    ]
    
    def __init__(self, config: OpenAIConfig):
        super().__init__(config)
        self.config: OpenAIConfig = config
        self._client = None
    
    @property
    def supported_models(self) -> List[ModelInfo]:
        return self.MODELS
    
    @property
    def config_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "enabled": {"type": "boolean", "title": "启用", "default": False},
                "api_key": {"type": "string", "title": "API Key", "format": "password"},
                "base_url": {"type": "string", "title": "Base URL", "default": "https://api.openai.com/v1"},
                "organization_id": {"type": "string", "title": "Organization ID"},
                "proxy_url": {"type": "string", "title": "代理"},
                "timeout": {"type": "integer", "title": "超时(秒)", "default": 120},
                "max_retries": {"type": "integer", "title": "最大重试", "default": 3},
            },
            "required": ["api_key"]
        }
    
    async def chat_completion(self, request: Dict[str, Any], stream: bool = False) -> AsyncGenerator[Dict, None] | Dict:
        """调用 OpenAI API - 直接透传"""
        async with httpx.AsyncClient(
            base_url=self.config.base_url,
            timeout=self.config.timeout,
            proxies=self.config.proxy_url or None
        ) as client:
            headers = {
                "Authorization": f"Bearer {self.config.api_key}",
                "Content-Type": "application/json"
            }
            if self.config.organization_id:
                headers["OpenAI-Organization"] = self.config.organization_id
            
            request["stream"] = stream
            
            if stream:
                async with client.stream("POST", "/chat/completions", json=request, headers=headers) as response:
                    async for line in response.aiter_lines():
                        if line.startswith("data: "):
                            yield line
            else:
                response = await client.post("/chat/completions", json=request, headers=headers)
                return response.json()
    
    async def validate_token(self, token: str) -> bool:
        """验证 OpenAI API Key"""
        try:
            async with httpx.AsyncClient(base_url=self.config.base_url, timeout=10) as client:
                response = await client.get("/models", headers={"Authorization": f"Bearer {token}"})
                return response.status_code == 200
        except:
            return False
```

### 6. Claude Provider 实现

```python
# app/services/providers/claude/provider.py
from typing import Dict, List, Any, AsyncGenerator
import httpx
from app.services.providers.base import (
    BaseProvider, ProviderConfig, ModelInfo, ProviderCapability
)

class ClaudeConfig(ProviderConfig):
    """Claude 特有配置"""
    base_url: str = "https://api.anthropic.com"
    anthropic_version: str = "2023-06-01"
    max_tokens: int = 4096

class ClaudeProvider(BaseProvider):
    """Claude Provider 实现"""
    
    name = "claude"
    display_name = "Claude (Anthropic)"
    
    MODELS = [
        ModelInfo("claude-3-opus-20240229", "Claude 3 Opus", [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING], 4096, 200000),
        ModelInfo("claude-3-sonnet-20240229", "Claude 3 Sonnet", [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING], 4096, 200000),
        ModelInfo("claude-3-haiku-20240307", "Claude 3 Haiku", [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING], 4096, 200000),
        ModelInfo("claude-3-5-sonnet-20241022", "Claude 3.5 Sonnet", [ProviderCapability.CHAT, ProviderCapability.VISION, ProviderCapability.STREAMING], 8192, 200000, is_default=True),
    ]
    
    @property
    def supported_models(self) -> List[ModelInfo]:
        return self.MODELS
    
    @property
    def config_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "enabled": {"type": "boolean", "title": "启用", "default": False},
                "api_key": {"type": "string", "title": "API Key", "format": "password"},
                "base_url": {"type": "string", "title": "Base URL", "default": "https://api.anthropic.com"},
                "max_tokens": {"type": "integer", "title": "默认 Max Tokens", "default": 4096},
                "proxy_url": {"type": "string", "title": "代理"},
                "timeout": {"type": "integer", "title": "超时(秒)", "default": 120},
            },
            "required": ["api_key"]
        }
    
    def _transform_request(self, request: Dict[str, Any]) -> Dict[str, Any]:
        """将 OpenAI 格式转换为 Anthropic 格式"""
        messages = request.get("messages", [])
        system_prompt = ""
        anthropic_messages = []
        
        for msg in messages:
            role = msg.get("role")
            content = msg.get("content")
            
            if role == "system":
                system_prompt = content
            else:
                anthropic_messages.append({
                    "role": "user" if role == "user" else "assistant",
                    "content": content
                })
        
        return {
            "model": request.get("model"),
            "max_tokens": request.get("max_tokens", self.config.max_tokens),
            "system": system_prompt,
            "messages": anthropic_messages,
            "stream": request.get("stream", False)
        }
    
    def _transform_response(self, response: Dict) -> Dict:
        """将 Anthropic 响应转换为 OpenAI 格式"""
        return {
            "id": response.get("id"),
            "object": "chat.completion",
            "model": response.get("model"),
            "choices": [{
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": response.get("content", [{}])[0].get("text", "")
                },
                "finish_reason": response.get("stop_reason", "stop")
            }],
            "usage": {
                "prompt_tokens": response.get("usage", {}).get("input_tokens", 0),
                "completion_tokens": response.get("usage", {}).get("output_tokens", 0),
                "total_tokens": response.get("usage", {}).get("input_tokens", 0) + response.get("usage", {}).get("output_tokens", 0)
            }
        }
    
    async def chat_completion(self, request: Dict[str, Any], stream: bool = False) -> AsyncGenerator[Dict, None] | Dict:
        """调用 Claude API"""
        anthropic_request = self._transform_request(request)
        anthropic_request["stream"] = stream
        
        async with httpx.AsyncClient(
            base_url=self.config.base_url,
            timeout=self.config.timeout,
            proxies=self.config.proxy_url or None
        ) as client:
            headers = {
                "x-api-key": self.config.api_key,
                "anthropic-version": self.config.anthropic_version,
                "Content-Type": "application/json"
            }
            
            if stream:
                # 流式响应需要转换格式
                async with client.stream("POST", "/v1/messages", json=anthropic_request, headers=headers) as response:
                    async for line in response.aiter_lines():
                        # 转换为 OpenAI SSE 格式
                        yield self._transform_stream_chunk(line)
            else:
                response = await client.post("/v1/messages", json=anthropic_request, headers=headers)
                return self._transform_response(response.json())
    
    async def validate_token(self, token: str) -> bool:
        """验证 Claude API Key"""
        # Anthropic 没有专门的验证端点，尝试发送最小请求
        return True  # 简化处理
```


## Data Models

### 配置文件结构 (setting.toml)

```toml
[global]
base_url = "http://localhost:8000"
log_level = "INFO"
image_mode = "url"
admin_username = "admin"
admin_password = "admin"

# Provider 配置
[providers]
# 默认 Provider 映射 (无前缀时使用)
default_mappings = { "gpt-4" = "openai", "claude-3" = "claude" }

[providers.grok]
enabled = true
cf_clearance = ""
x_statsig_id = ""
dynamic_statsig = true
proxy_url = ""
proxy_pool_url = ""
proxy_pool_interval = 300
filtered_tags = "xaiartifact,xai:tool_usage_card"
show_thinking = true
temporary = false
timeout = 120

[providers.openai]
enabled = false
api_key = ""
base_url = "https://api.openai.com/v1"
organization_id = ""
proxy_url = ""
timeout = 120
max_retries = 3

[providers.claude]
enabled = false
api_key = ""
base_url = "https://api.anthropic.com"
max_tokens = 4096
proxy_url = ""
timeout = 120

[providers.gemini]
enabled = false
api_key = ""
project_id = ""
location = "us-central1"
proxy_url = ""
timeout = 120
```

### Token 数据结构扩展

```json
{
  "grok": {
    "sso": {
      "token_hash_1": {
        "token": "sso=xxx",
        "type": "sso",
        "status": "active",
        "tags": [],
        "note": "",
        "created_at": 1703001234567
      }
    },
    "ssoSuper": {}
  },
  "openai": {
    "keys": {
      "key_hash_1": {
        "token": "sk-xxx",
        "status": "active",
        "tags": [],
        "note": "",
        "created_at": 1703001234567
      }
    }
  },
  "claude": {
    "keys": {}
  },
  "gemini": {
    "keys": {}
  }
}
```

### API 响应格式

```typescript
// /v1/models 响应
interface ModelsResponse {
  object: "list";
  data: Array<{
    id: string;              // "grok/grok-3" 或 "openai/gpt-4"
    object: "model";
    provider: string;        // "grok"
    provider_display: string; // "Grok (xAI)"
    capabilities: string[];  // ["chat", "vision", "streaming"]
    max_tokens: number;
    context_window: number;
  }>;
}

// Provider 配置 API 响应
interface ProviderConfigResponse {
  name: string;
  display_name: string;
  enabled: boolean;
  config_schema: JSONSchema;
  current_config: Record<string, any>;
}
```

## Frontend Design

### Settings Page 动态表单

```vue
<!-- web/src/views/SettingsView.vue 扩展 -->
<template>
  <div class="space-y-8">
    <!-- 全局配置 (保持不变) -->
    <GlobalSettingsSection />
    
    <!-- Provider 配置 - 动态渲染 -->
    <div v-for="provider in providers" :key="provider.name">
      <ProviderSettingsCard
        :provider="provider"
        :config="providerConfigs[provider.name]"
        @save="handleSaveProvider"
        @toggle="handleToggleProvider"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useSettingsStore } from '@/stores/settings'
import ProviderSettingsCard from '@/components/settings/ProviderSettingsCard.vue'

const settingsStore = useSettingsStore()
const providers = ref([])
const providerConfigs = ref({})

onMounted(async () => {
  // 获取所有 Provider 及其配置 schema
  providers.value = await settingsStore.fetchProviders()
  providerConfigs.value = await settingsStore.fetchProviderConfigs()
})
</script>
```

### Provider Settings Card 组件

```vue
<!-- web/src/components/settings/ProviderSettingsCard.vue -->
<template>
  <div class="rounded-lg border border-border bg-background">
    <!-- Header with toggle -->
    <div class="flex items-center justify-between p-4 border-b">
      <div class="flex items-center gap-3">
        <component :is="providerIcon" class="h-6 w-6" />
        <h3 class="font-semibold">{{ provider.display_name }}</h3>
        <span 
          :class="[
            'px-2 py-0.5 text-xs rounded-full',
            config.enabled ? 'bg-green-100 text-green-700' : 'bg-gray-100 text-gray-500'
          ]"
        >
          {{ config.enabled ? '已启用' : '已禁用' }}
        </span>
      </div>
      <div class="flex items-center gap-2">
        <Switch v-model="config.enabled" @change="$emit('toggle', provider.name, $event)" />
        <UiButton variant="secondary" :loading="saving" @click="handleSave">
          保存
        </UiButton>
      </div>
    </div>
    
    <!-- Dynamic form based on config_schema -->
    <div class="p-4 grid gap-4 lg:grid-cols-2">
      <template v-for="(field, key) in provider.config_schema.properties" :key="key">
        <div v-if="key !== 'enabled'">
          <label class="text-sm font-medium text-muted-foreground mb-2 block">
            {{ field.title }}
          </label>
          
          <!-- String input -->
          <UiInput 
            v-if="field.type === 'string'"
            v-model="formData[key]"
            :type="field.format === 'password' ? 'password' : 'text'"
            :placeholder="field.default || ''"
          />
          
          <!-- Number input -->
          <UiInput 
            v-else-if="field.type === 'integer' || field.type === 'number'"
            v-model.number="formData[key]"
            type="number"
            :placeholder="String(field.default || '')"
          />
          
          <!-- Boolean toggle -->
          <Switch 
            v-else-if="field.type === 'boolean'"
            v-model="formData[key]"
          />
        </div>
      </template>
    </div>
  </div>
</template>
```

### Model Selector 组件

```vue
<!-- web/src/components/chat/ModelSelector.vue -->
<template>
  <div class="relative">
    <button 
      @click="isOpen = !isOpen"
      class="flex items-center gap-2 px-3 py-2 rounded-lg border hover:bg-muted"
    >
      <component :is="currentProviderIcon" class="h-4 w-4" />
      <span>{{ selectedModel?.name || '选择模型' }}</span>
      <ChevronDown class="h-4 w-4" />
    </button>
    
    <div v-if="isOpen" class="absolute top-full mt-1 w-72 bg-background border rounded-lg shadow-lg z-50">
      <!-- Search -->
      <div class="p-2 border-b">
        <UiInput v-model="search" placeholder="搜索模型..." size="sm" />
      </div>
      
      <!-- Grouped models -->
      <div class="max-h-80 overflow-y-auto">
        <div v-for="group in filteredGroups" :key="group.provider" class="py-1">
          <!-- Provider header -->
          <div class="px-3 py-1.5 text-xs font-semibold text-muted-foreground flex items-center gap-2">
            <component :is="getProviderIcon(group.provider)" class="h-3 w-3" />
            {{ group.provider_display }}
          </div>
          
          <!-- Models -->
          <button
            v-for="model in group.models"
            :key="model.id"
            @click="selectModel(model)"
            class="w-full px-3 py-2 text-left hover:bg-muted flex items-center justify-between"
          >
            <span>{{ model.name }}</span>
            <div class="flex gap-1">
              <span v-if="model.capabilities.includes('vision')" class="text-xs bg-blue-100 text-blue-700 px-1 rounded">视觉</span>
              <span v-if="model.capabilities.includes('reasoning')" class="text-xs bg-purple-100 text-purple-700 px-1 rounded">推理</span>
            </div>
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
```


## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system—essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Provider Interface Compliance

*For any* registered Provider instance, it SHALL be an instance of BaseProvider and SHALL have non-empty `name`, `display_name`, `supported_models`, and `config_schema` properties.

**Validates: Requirements 1.1, 1.2, 1.3**

### Property 2: Provider Registry Operations

*For any* Provider that is registered with the Registry, calling `get_provider(name)` SHALL return that Provider, and `list_providers()` SHALL include it in the result.

**Validates: Requirements 2.1, 2.6**

### Property 3: Model Routing with Provider Prefix

*For any* model ID in `provider/model` format, the Model_Router SHALL correctly parse it and route to the specified Provider. The parsed provider name SHALL match the prefix, and the model name SHALL match the suffix.

**Validates: Requirements 3.1, 3.2**

### Property 4: Model Routing Default Fallback

*For any* model ID without a provider prefix that exists in the default mappings, the Model_Router SHALL route to the configured default Provider for that model.

**Validates: Requirements 3.3, 3.5**

### Property 5: Unknown Model Error Handling

*For any* model ID that does not exist in any enabled Provider and has no default mapping, the Model_Router SHALL raise a ProviderException with error code "MODEL_NOT_FOUND".

**Validates: Requirements 3.4**

### Property 6: Disabled Provider Error Handling

*For any* Provider that is disabled, routing a request to it SHALL raise a ProviderException with error code "PROVIDER_DISABLED".

**Validates: Requirements 2.5, 11.6**

### Property 7: Configuration Round-Trip

*For any* valid provider configuration, saving it to storage and loading it back SHALL produce an equivalent configuration object.

**Validates: Requirements 8.1, 8.3, 8.6**

### Property 8: Environment Variable Substitution

*For any* configuration value containing `${ENV_VAR}` syntax, loading the configuration SHALL substitute the environment variable value.

**Validates: Requirements 8.5**

### Property 9: Error Response Standardization

*For any* Provider error, the system SHALL wrap it in a ProviderException containing: provider name, error code, and error context.

**Validates: Requirements 1.5, 11.1**

### Property 10: Streaming and Non-Streaming Support

*For any* Provider and valid chat request, calling `chat_completion` with `stream=True` SHALL return an AsyncGenerator, and calling with `stream=False` SHALL return a Dict.

**Validates: Requirements 1.6**

### Property 11: Models List Format

*For any* call to `/v1/models`, all returned model IDs SHALL be in `provider/model` format, and each model SHALL include provider, capabilities, and max_tokens fields.

**Validates: Requirements 3.6, 3.7**

### Property 12: Token Pool Provider Isolation

*For any* token added to a specific Provider's pool, it SHALL only be returned when querying that Provider's tokens, not when querying other Providers.

**Validates: Requirements 12.1, 12.2, 12.4**

## Error Handling

### Error Codes

| Code | Description | HTTP Status |
|------|-------------|-------------|
| PROVIDER_NOT_FOUND | Provider does not exist | 404 |
| PROVIDER_DISABLED | Provider is disabled | 503 |
| MODEL_NOT_FOUND | Model does not exist | 404 |
| INVALID_CONFIG | Provider configuration invalid | 400 |
| AUTH_FAILED | Authentication failed | 401 |
| RATE_LIMITED | Rate limit exceeded | 429 |
| PROVIDER_ERROR | Provider-specific error | 502 |
| NETWORK_ERROR | Network connection failed | 503 |

### Error Response Format

```json
{
  "error": {
    "code": "PROVIDER_ERROR",
    "message": "Request failed: 429 - Rate limit exceeded",
    "provider": "openai",
    "details": {
      "status": 429,
      "retry_after": 60
    }
  }
}
```

## Testing Strategy

### Unit Tests

- Test each Provider's request/response transformation
- Test Model_Router parsing logic
- Test Provider_Registry operations
- Test configuration loading and validation

### Property-Based Tests

Using `hypothesis` library for Python:

1. **Provider Interface Test**: Generate random provider names and verify interface compliance
2. **Model Routing Test**: Generate random `provider/model` strings and verify correct parsing
3. **Config Round-Trip Test**: Generate random valid configs and verify save/load equivalence
4. **Error Handling Test**: Generate various error scenarios and verify standardized responses

### Integration Tests

- Test end-to-end request flow through Model_Router to Provider
- Test hot-reload of provider configurations
- Test multi-provider model listing

### Frontend Tests

- Test dynamic form rendering based on config_schema
- Test model selector grouping and filtering
- Test provider enable/disable toggle
