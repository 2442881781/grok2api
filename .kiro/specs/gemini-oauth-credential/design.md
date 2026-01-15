# Design Document: Gemini OAuth Credential

## Overview

本设计文档描述了 Gemini OAuth 凭证功能的技术实现方案。该功能允许用户通过 Google OAuth 2.0 授权流程添加 Gemini 凭证，系统自动管理 Token 的刷新和生命周期。

### 设计目标

1. **无缝集成**: 与现有凭证管理系统无缝集成，复用现有的存储和 UI 组件
2. **自动化**: Token 自动刷新，用户无需手动干预
3. **可靠性**: 健康检查和故障恢复机制
4. **安全性**: PKCE 流程、CSRF 防护

## Architecture

### 系统架构图

```mermaid
graph TB
    subgraph Frontend["前端 (Vue)"]
        UI[CredentialsView]
        Modal[AddCredentialModal]
        OAuthForm[GeminiOAuthForm]
    end
    
    subgraph Backend["后端 (FastAPI)"]
        OAuthAPI[OAuth API Router]
        OAuthService[GeminiOAuthService]
        TokenCache[TokenCacheService]
        CredAPI[Credentials API]
    end
    
    subgraph Storage["存储层"]
        CredStorage[CredentialStorage]
        FileDB[(File/MySQL)]
    end
    
    subgraph External["外部服务"]
        Google[Google OAuth Server]
        GeminiAPI[Gemini API]
    end
    
    UI --> Modal
    Modal --> OAuthForm
    OAuthForm -->|1. Start OAuth| OAuthAPI
    OAuthAPI -->|2. Generate URL| OAuthService
    OAuthService -->|3. Redirect| Google
    Google -->|4. Callback| OAuthAPI
    OAuthAPI -->|5. Exchange Token| OAuthService
    OAuthService -->|6. Store| CredStorage
    CredStorage --> FileDB
    
    TokenCache -->|Auto Refresh| OAuthService
    TokenCache -->|Get Token| CredStorage
    
    GeminiAPI -->|Use Token| TokenCache
```

### OAuth 授权流程

```mermaid
sequenceDiagram
    participant User
    participant Frontend
    participant Backend
    participant Google
    
    User->>Frontend: 点击 OAuth 登录
    Frontend->>Backend: POST /api/oauth/gemini/start
    Backend->>Backend: 生成 state, code_verifier, code_challenge
    Backend-->>Frontend: {auth_url, state}
    Frontend->>Google: 打开授权页面
    User->>Google: 授权同意
    Google->>Backend: GET /api/oauth/gemini/callback?code=xxx&state=xxx
    Backend->>Backend: 验证 state
    Backend->>Google: POST /oauth2/v4/token (exchange code)
    Google-->>Backend: {access_token, refresh_token, expires_in}
    Backend->>Backend: 存储凭证
    Backend-->>Frontend: {success: true, credential_id}
    Frontend->>User: 显示成功
```

## Components and Interfaces

### 1. GeminiOAuthService (后端)

```python
# app/services/oauth/gemini.py

@dataclass
class OAuthConfig:
    """OAuth 配置"""
    client_id: str
    client_secret: str
    redirect_uri: str
    scopes: List[str] = field(default_factory=lambda: [
        "https://www.googleapis.com/auth/generative-language.retriever",
        "https://www.googleapis.com/auth/cloud-platform",
        "openid",
        "email"
    ])

@dataclass
class OAuthState:
    """OAuth 状态（存储在内存中）"""
    state: str
    code_verifier: str
    created_at: float
    
@dataclass
class TokenInfo:
    """Token 信息"""
    access_token: str
    refresh_token: str
    expires_at: float
    email: Optional[str] = None

class GeminiOAuthService:
    """Gemini OAuth 服务"""
    
    async def start_oauth(self) -> Tuple[str, str]:
        """
        启动 OAuth 流程
        
        Returns:
            (auth_url, state) 元组
        """
        pass
    
    async def handle_callback(self, code: str, state: str) -> TokenInfo:
        """
        处理 OAuth 回调
        
        Args:
            code: 授权码
            state: 状态参数
            
        Returns:
            TokenInfo 对象
            
        Raises:
            OAuthException: 授权失败
        """
        pass
    
    async def refresh_token(self, refresh_token: str) -> TokenInfo:
        """
        刷新 Token
        
        Args:
            refresh_token: 刷新令牌
            
        Returns:
            新的 TokenInfo
        """
        pass
```

### 2. TokenCacheService (后端)

```python
# app/services/oauth/token_cache.py

class TokenCacheService:
    """Token 缓存服务（单例）"""
    
    def __init__(self):
        self._cache: Dict[str, TokenInfo] = {}  # credential_key -> TokenInfo
        self._refresh_task: Optional[asyncio.Task] = None
    
    async def start(self) -> None:
        """启动后台刷新任务"""
        pass
    
    async def stop(self) -> None:
        """停止后台刷新任务"""
        pass
    
    async def get_token(self, credential_key: str) -> Optional[str]:
        """
        获取有效的 access_token
        
        如果 Token 不在缓存中或已过期，自动刷新
        
        Args:
            credential_key: 凭证 key
            
        Returns:
            有效的 access_token，或 None 如果刷新失败
        """
        pass
    
    async def set_token(self, credential_key: str, token_info: TokenInfo) -> None:
        """设置 Token 缓存"""
        pass
    
    async def remove_token(self, credential_key: str) -> None:
        """移除 Token 缓存"""
        pass
    
    async def _refresh_loop(self) -> None:
        """后台刷新循环"""
        pass
```

### 3. OAuth API Router (后端)

```python
# app/api/oauth.py

router = APIRouter(prefix="/api/oauth", tags=["oauth"])

@router.post("/gemini/start")
async def start_gemini_oauth() -> Dict[str, str]:
    """
    启动 Gemini OAuth 流程
    
    Returns:
        {"auth_url": "...", "state": "..."}
    """
    pass

@router.get("/gemini/callback")
async def gemini_oauth_callback(code: str, state: str) -> HTMLResponse:
    """
    处理 OAuth 回调
    
    成功后返回 HTML 页面，通知前端关闭窗口
    """
    pass

@router.post("/gemini/refresh/{credential_key}")
async def refresh_gemini_token(credential_key: str) -> Dict[str, Any]:
    """
    手动刷新 Token
    
    Returns:
        {"success": true, "expires_at": ...}
    """
    pass
```

### 4. 前端组件

#### GeminiOAuthForm.vue

```typescript
// 组件 Props
interface Props {
  // 无需 props，内部管理状态
}

// 组件 Emits
interface Emits {
  (e: 'success', credentialId: string): void
  (e: 'error', message: string): void
  (e: 'cancel'): void
}

// 组件状态
interface State {
  loading: boolean
  error: string | null
  step: number  // 0: 初始, 1: 等待授权, 2: 处理中, 3: 完成
}
```

#### AddCredentialModal 扩展

```typescript
// 新增 Gemini 凭证类型选项
const geminiTypeOptions = computed(() => [
  { value: 'keys', label: 'API Key' },
  { value: 'oauth', label: 'OAuth 登录' }
])

// 根据选择显示不同表单
// - keys: 显示 API Key 输入框
// - oauth: 显示 GeminiOAuthForm 组件
```

### 5. 类型定义扩展

```typescript
// web/src/types/credential.ts

/** 凭证类型 - 扩展支持 oauth */
export type CredentialType = 'sso' | 'ssoSuper' | 'keys' | 'oauth'

/** OAuth 凭证额外信息 */
export interface OAuthCredentialInfo {
  email?: string
  expires_at?: number
  token_status?: 'valid' | 'expiring' | 'expired' | 'unknown'
}

/** 凭证实体 - 扩展 */
export interface Credential {
  // ... 现有字段
  oauth_info?: OAuthCredentialInfo
}
```

## Data Models

### 凭证存储扩展

OAuth 凭证使用现有的 `CredentialRecord` 结构，通过以下方式存储：

| 字段 | OAuth 凭证值 |
|------|-------------|
| provider | "gemini" |
| credential_type | "oauth" |
| credential_key | refresh_token |
| account | Google 邮箱 |
| status | "active" / "限流中" / "失效" |
| note | 可选备注 |

### Token 缓存结构

Token 缓存支持两种模式：
1. **内存模式**（默认）: 适合单实例部署，性能最优
2. **数据库模式**: 适合多实例部署，服务重启后无需重新刷新

```python
@dataclass
class CachedToken:
    credential_key: str       # 关联的凭证 key
    access_token: str
    expires_at: float         # Unix timestamp
    last_refresh_attempt: Optional[float]
    refresh_failure_count: int = 0
```

**设计说明：**
- `access_token` 有效期通常为 1 小时，频繁访问
- `refresh_token` 已存储在 CredentialStorage 中（credential_key 字段）
- 内存模式下服务重启会丢失缓存，但可以用 refresh_token 重新获取
- 数据库模式下可以持久化，支持多实例共享

### OAuth 状态存储（临时，内存）

```python
# 存储 pending OAuth 请求，用于验证回调
_pending_states: Dict[str, OAuthState] = {}
# 状态有效期：10 分钟
STATE_EXPIRY = 600
```

**设计说明：**
- OAuth state 仅在授权流程中使用（用户点击登录到完成授权，通常几分钟）
- 用完即删，减少攻击面
- 不需要持久化，因为授权流程是同步的
- 如果服务重启，用户只需重新点击登录按钮



## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system—essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: OAuth URL Generation Contains Required Parameters

*For any* valid OAuth configuration (client_id, redirect_uri, scopes), the generated authorization URL SHALL contain all required OAuth 2.0 + PKCE parameters: client_id, redirect_uri, response_type, scope, state, code_challenge, and code_challenge_method.

**Validates: Requirements 1.1, 7.2**

### Property 2: OAuth Credential Storage Round-Trip

*For any* OAuth credential with valid refresh_token and email, storing it and then retrieving it SHALL return a credential with provider="gemini", credential_type="oauth", and the original refresh_token as credential_key.

**Validates: Requirements 1.4, 1.6, 3.1**

### Property 3: Token Expiration Triggers Refresh

*For any* cached token with expiration time within 5 minutes of current time, the Token_Cache SHALL mark it as needing refresh and trigger the refresh process.

**Validates: Requirements 2.2**

### Property 4: Token Cache Update After Refresh

*For any* successful token refresh operation, the Token_Cache SHALL contain the new access_token with an expiration time greater than the previous expiration time.

**Validates: Requirements 2.3**

### Property 5: Credential Status After Refresh Failures

*For any* OAuth credential that fails token refresh 3 consecutive times, the credential status SHALL be updated to "失效".

**Validates: Requirements 2.5**

### Property 6: API Call Uses Cached Token

*For any* OAuth credential with a valid cached access_token, API calls through Gemini_Provider SHALL use the cached token without triggering a refresh.

**Validates: Requirements 3.4**

### Property 7: Missing Cache Triggers Refresh

*For any* OAuth credential without a cached access_token, attempting to get a token SHALL trigger a refresh operation using the stored refresh_token.

**Validates: Requirements 3.5**

### Property 8: Token Status Computation

*For any* OAuth credential with known expiration time, the computed token_status SHALL be:
- "valid" if expiration > current_time + 5 minutes
- "expiring" if current_time < expiration <= current_time + 5 minutes
- "expired" if expiration <= current_time

**Validates: Requirements 4.2**

### Property 9: Credential Deletion Removes Cache

*For any* OAuth credential that is deleted, both the credential record in storage AND the cached token SHALL be removed.

**Validates: Requirements 4.4**

### Property 10: Credential Type Filtering

*For any* set of credentials with mixed types (keys, oauth), filtering by credential_type SHALL return only credentials matching that type, and filtering by "all" SHALL return all credentials.

**Validates: Requirements 4.5**

### Property 11: Consecutive Failure Tracking

*For any* OAuth credential, consecutive API call failures SHALL increment the failure count, and the count SHALL reset to 0 after a successful call.

**Validates: Requirements 5.1, 5.2**

### Property 12: Stats Count By Type

*For any* set of credentials, the CredentialStats SHALL correctly count the number of OAuth credentials and API Key credentials separately.

**Validates: Requirements 5.4**

### Property 13: Missing Config Hides OAuth Option

*For any* system state where OAuth client_id or client_secret is not configured, the OAuth login option SHALL not be available in the UI.

**Validates: Requirements 6.3**

### Property 14: State Parameter Validation

*For any* OAuth callback with a state parameter that does not match a pending OAuth request, the callback SHALL be rejected with an error.

**Validates: Requirements 7.3**

### Property 15: Token Masking in Logs

*For any* log message containing token values, the token SHALL be masked (e.g., showing only first/last few characters or replaced with asterisks).

**Validates: Requirements 7.4**

## Error Handling

### OAuth 错误处理

| 错误场景 | 错误码 | 处理方式 |
|---------|--------|---------|
| 用户取消授权 | OAUTH_CANCELLED | 返回友好提示，关闭弹窗 |
| State 验证失败 | OAUTH_STATE_INVALID | 拒绝请求，记录安全日志 |
| Token 交换失败 | OAUTH_TOKEN_EXCHANGE_FAILED | 返回 Google 错误信息 |
| Refresh Token 无效 | OAUTH_REFRESH_FAILED | 标记凭证失效，提示重新授权 |
| 配置缺失 | OAUTH_NOT_CONFIGURED | 隐藏 OAuth 选项 |

### Token 刷新错误处理

```python
class TokenRefreshError(Exception):
    """Token 刷新错误"""
    def __init__(self, message: str, is_permanent: bool = False):
        self.message = message
        self.is_permanent = is_permanent  # 是否永久失败（需要重新授权）

# 重试策略
RETRY_DELAYS = [1, 2, 4]  # 秒，指数退避
MAX_RETRIES = 3

async def refresh_with_retry(credential_key: str) -> Optional[TokenInfo]:
    for attempt, delay in enumerate(RETRY_DELAYS):
        try:
            return await oauth_service.refresh_token(refresh_token)
        except TokenRefreshError as e:
            if e.is_permanent:
                # 永久失败，标记凭证失效
                await mark_credential_invalid(credential_key)
                return None
            if attempt < MAX_RETRIES - 1:
                await asyncio.sleep(delay)
    # 所有重试失败
    await mark_credential_invalid(credential_key)
    return None
```

## Testing Strategy

### 测试框架

- **后端**: pytest + pytest-asyncio + hypothesis (属性测试)
- **前端**: Vitest + Vue Test Utils

### 单元测试

1. **GeminiOAuthService**
   - 测试 URL 生成包含所有必需参数
   - 测试 state 验证逻辑
   - 测试 PKCE code_verifier/code_challenge 生成

2. **TokenCacheService**
   - 测试 Token 过期检测
   - 测试缓存 get/set/remove 操作
   - 测试刷新触发条件

3. **CredentialStorage 扩展**
   - 测试 OAuth 凭证存储和检索
   - 测试按类型筛选

### 属性测试

使用 Hypothesis 库进行属性测试，每个属性测试至少运行 100 次迭代。

```python
# 示例：Property 1 - OAuth URL Generation
from hypothesis import given, strategies as st

@given(
    client_id=st.text(min_size=1, max_size=100),
    redirect_uri=st.text(min_size=1, max_size=200).filter(lambda x: x.startswith("http")),
    scopes=st.lists(st.text(min_size=1), min_size=1, max_size=5)
)
def test_oauth_url_contains_required_params(client_id, redirect_uri, scopes):
    """
    Feature: gemini-oauth-credential, Property 1: OAuth URL Generation Contains Required Parameters
    """
    config = OAuthConfig(client_id=client_id, redirect_uri=redirect_uri, scopes=scopes)
    service = GeminiOAuthService(config)
    auth_url, state = service.generate_auth_url()
    
    parsed = urlparse(auth_url)
    params = parse_qs(parsed.query)
    
    assert "client_id" in params
    assert "redirect_uri" in params
    assert "response_type" in params
    assert "scope" in params
    assert "state" in params
    assert "code_challenge" in params
    assert "code_challenge_method" in params
    assert params["code_challenge_method"][0] == "S256"
```

### 集成测试

1. **OAuth 流程端到端测试** (使用 mock Google 服务)
2. **Token 自动刷新测试** (使用时间模拟)
3. **前端组件交互测试**

### 测试覆盖目标

- 单元测试覆盖率: >= 80%
- 属性测试: 所有 15 个属性
- 集成测试: 核心流程

