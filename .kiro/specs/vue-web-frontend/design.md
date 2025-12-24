# Design Document: Vue Web Frontend

## Overview

本设计文档描述 Grok2API Vue Web 前端的技术架构和实现方案。项目采用 Vue 3 + TypeScript + Vite 技术栈，实现一个现代化的单页应用管理界面。

## Architecture

### 整体架构

```
┌─────────────────────────────────────────────────────────┐
│                    Vue Web Frontend                      │
├─────────────────────────────────────────────────────────┤
│  Views Layer                                             │
│  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐       │
│  │ Login   │ │ Tokens  │ │Settings │ │  Chat   │       │
│  └────┬────┘ └────┬────┘ └────┬────┘ └────┬────┘       │
├───────┼──────────┼──────────┼──────────┼───────────────┤
│  Components Layer                                        │
│  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐       │
│  │ Layout  │ │ Table   │ │ Modal   │ │ Toast   │       │
│  └────┬────┘ └────┬────┘ └────┬────┘ └────┬────┘       │
├───────┼──────────┼──────────┼──────────┼───────────────┤
│  State Management (Pinia)                                │
│  ┌─────────┐ ┌─────────┐ ┌─────────┐                   │
│  │  Auth   │ │ Tokens  │ │Settings │                   │
│  └────┬────┘ └────┬────┘ └────┬────┘                   │
├───────┼──────────┼──────────┼─────────────────────────┤
│  API Layer (Axios)                                       │
│  ┌─────────────────────────────────────────────┐       │
│  │  HTTP Client + Interceptors + Type Defs     │       │
│  └─────────────────────┬───────────────────────┘       │
└────────────────────────┼────────────────────────────────┘
                         │
                         ▼
              ┌─────────────────────┐
              │   FastAPI Backend   │
              │   (REST API)        │
              └─────────────────────┘
```

### 技术栈选型

| 类别 | 技术 | 版本 | 说明 |
|------|------|------|------|
| 框架 | Vue | 3.4+ | Composition API + script setup |
| 语言 | TypeScript | 5.0+ | 类型安全 |
| 构建 | Vite | 5.0+ | 快速开发体验 |
| 路由 | Vue Router | 4.x | 客户端路由 |
| 状态 | Pinia | 2.x | 轻量级状态管理 |
| 样式 | Tailwind CSS | 3.x | 原子化 CSS |
| HTTP | Axios | 1.x | HTTP 客户端 |
| 图标 | Lucide Vue | - | 图标库 |
| 代码质量 | ESLint + Prettier | - | 代码规范 |

## Components and Interfaces

### 项目目录结构

```
web/
├── public/
│   └── favicon.png
├── src/
│   ├── api/                    # API 层
│   │   ├── index.ts           # Axios 实例和拦截器
│   │   ├── auth.ts            # 认证相关 API
│   │   ├── tokens.ts          # Token 管理 API
│   │   ├── settings.ts        # 配置管理 API
│   │   └── chat.ts            # Chat API
│   ├── components/            # 通用组件
│   │   ├── layout/
│   │   │   ├── AppHeader.vue
│   │   │   └── AppLayout.vue
│   │   ├── ui/
│   │   │   ├── Button.vue
│   │   │   ├── Input.vue
│   │   │   ├── Select.vue
│   │   │   ├── Modal.vue
│   │   │   ├── Toast.vue
│   │   │   ├── Table.vue
│   │   │   └── Card.vue
│   │   └── tokens/
│   │       ├── TokenTable.vue
│   │       ├── TokenStats.vue
│   │       ├── AddTokenModal.vue
│   │       └── TokenFilters.vue
│   ├── composables/           # 组合式函数
│   │   ├── useToast.ts
│   │   └── useConfirm.ts
│   ├── router/                # 路由配置
│   │   └── index.ts
│   ├── stores/                # Pinia stores
│   │   ├── auth.ts
│   │   ├── tokens.ts
│   │   └── settings.ts
│   ├── types/                 # TypeScript 类型定义
│   │   ├── api.ts
│   │   ├── token.ts
│   │   └── settings.ts
│   ├── views/                 # 页面组件
│   │   ├── LoginView.vue
│   │   ├── TokensView.vue
│   │   ├── SettingsView.vue
│   │   └── ChatView.vue
│   ├── App.vue
│   ├── main.ts
│   └── style.css
├── .env.development
├── .env.production
├── index.html
├── package.json
├── tailwind.config.js
├── tsconfig.json
└── vite.config.ts
```

### 核心接口定义

```typescript
// types/token.ts
export interface Token {
  token: string
  token_type: 'sso' | 'ssoSuper'
  created_time: number | null
  remaining_queries: number
  heavy_remaining_queries: number
  status: '未使用' | '正常' | '限流中' | '失效'
  tags: string[]
  note: string
}

export interface TokenStats {
  total: number
  active: number
  unused: number
  limited: number
  expired: number
}

// types/settings.ts
export interface GlobalConfig {
  admin_username: string
  admin_password?: string
  log_level: 'DEBUG' | 'INFO' | 'WARNING' | 'ERROR'
  image_mode: 'url' | 'base64'
  base_url: string
  image_cache_max_size: number
  video_cache_max_size: number
}

export interface GrokConfig {
  api_key: string
  x_statsig_id: string
  dynamic_statsig: boolean
  filtered_tags: string
  show_thinking: boolean
  temporary: boolean
  cf_clearance: string
  proxy_url: string
  proxy_pool_url: string
  proxy_pool_interval: number
  cache_proxy_url: string
  first_response_timeout: number
  normal_response_timeout: number
}

// types/api.ts
export interface ApiResponse<T = any> {
  success: boolean
  message?: string
  data?: T
}

export interface LoginResponse {
  success: boolean
  token?: string
  message: string
}
```

### API 层设计

```typescript
// api/index.ts
import axios from 'axios'
import { useAuthStore } from '@/stores/auth'
import router from '@/router'

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '',
  timeout: 30000,
})

// 请求拦截器
api.interceptors.request.use((config) => {
  const authStore = useAuthStore()
  if (authStore.token) {
    config.headers.Authorization = `Bearer ${authStore.token}`
  }
  return config
})

// 响应拦截器
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      const authStore = useAuthStore()
      authStore.logout()
      router.push('/login')
    }
    return Promise.reject(error)
  }
)

export default api
```

### 状态管理设计

```typescript
// stores/auth.ts
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import * as authApi from '@/api/auth'

export const useAuthStore = defineStore('auth', () => {
  const token = ref<string | null>(localStorage.getItem('adminToken'))
  
  const isAuthenticated = computed(() => !!token.value)
  
  async function login(username: string, password: string) {
    const response = await authApi.login(username, password)
    if (response.success && response.token) {
      token.value = response.token
      localStorage.setItem('adminToken', response.token)
    }
    return response
  }
  
  function logout() {
    token.value = null
    localStorage.removeItem('adminToken')
  }
  
  return { token, isAuthenticated, login, logout }
})
```

### 路由配置

```typescript
// router/index.ts
import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const routes = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/LoginView.vue'),
    meta: { requiresAuth: false }
  },
  {
    path: '/',
    redirect: '/tokens'
  },
  {
    path: '/tokens',
    name: 'tokens',
    component: () => import('@/views/TokensView.vue'),
    meta: { requiresAuth: true }
  },
  {
    path: '/settings',
    name: 'settings',
    component: () => import('@/views/SettingsView.vue'),
    meta: { requiresAuth: true }
  },
  {
    path: '/chat',
    name: 'chat',
    component: () => import('@/views/ChatView.vue'),
    meta: { requiresAuth: true }
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

router.beforeEach((to, from, next) => {
  const authStore = useAuthStore()
  
  if (to.meta.requiresAuth && !authStore.isAuthenticated) {
    next('/login')
  } else if (to.path === '/login' && authStore.isAuthenticated) {
    next('/tokens')
  } else {
    next()
  }
})

export default router
```

## Data Models

### 前端状态模型

```typescript
// Token Store State
interface TokensState {
  tokens: Token[]
  stats: {
    normal: TokenStats
    super: TokenStats
    total: number
  }
  loading: boolean
  filters: {
    type: 'all' | 'sso' | 'ssoSuper'
    status: 'all' | '未使用' | '正常' | '限流中' | '失效'
    tag: string
  }
  selectedTokens: string[]
}

// Settings Store State
interface SettingsState {
  global: GlobalConfig | null
  grok: GrokConfig | null
  cache: {
    image_size: string
    video_size: string
    total_size: string
  }
  loading: boolean
}

// Chat Store State
interface ChatState {
  messages: ChatMessage[]
  model: string
  loading: boolean
}

interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
  timestamp: number
}
```

### API 请求/响应模型

```typescript
// 登录
POST /api/login
Request: { username: string, password: string }
Response: { success: boolean, token?: string, message: string }

// Token 列表
GET /api/tokens
Response: { success: boolean, data: Token[], total: number }

// 添加 Token
POST /api/tokens/add
Request: { tokens: string[], token_type: 'sso' | 'ssoSuper' }
Response: { success: boolean, message: string, count: number }

// 删除 Token
POST /api/tokens/delete
Request: { tokens: string[], token_type: 'sso' | 'ssoSuper' }
Response: { success: boolean, message: string, count: number }

// 更新标签
POST /api/tokens/tags
Request: { token: string, token_type: string, tags: string[] }
Response: { success: boolean, message: string, tags: string[] }

// 更新备注
POST /api/tokens/note
Request: { token: string, token_type: string, note: string }
Response: { success: boolean, message: string, note: string }

// 测试 Token
POST /api/tokens/test
Request: { token: string, token_type: string }
Response: { success: boolean, message: string, data: { valid: boolean, ... } }

// 获取配置
GET /api/settings
Response: { success: boolean, data: { global: GlobalConfig, grok: GrokConfig } }

// 更新配置
POST /api/settings
Request: { global_config?: GlobalConfig, grok_config?: GrokConfig }
Response: { success: boolean, message: string }

// 缓存大小
GET /api/cache/size
Response: { success: boolean, data: { image_size: string, video_size: string, total_size: string } }

// 清理缓存
POST /api/cache/clear
POST /api/cache/clear/images
POST /api/cache/clear/videos
Response: { success: boolean, message: string, data: { deleted_count: number } }

// 统计信息
GET /api/stats
Response: { success: boolean, data: { normal: TokenStats, super: TokenStats, total: number } }

// Chat 补全
POST /v1/chat/completions
Request: OpenAI ChatCompletion 格式
Response: OpenAI ChatCompletion 格式 (支持 SSE 流式)
```



## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system—essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Authentication Guard Routing

*For any* protected route and any unauthenticated state (no token in store), navigating to that route SHALL result in a redirect to the login page.

**Validates: Requirements 2.1**

### Property 2: Session Persistence Round Trip

*For any* valid session token, storing it via the auth store and then reloading the page SHALL recover the same token from localStorage and maintain the authenticated state.

**Validates: Requirements 2.6**

### Property 3: Request Authorization Header Injection

*For any* authenticated API request (when token exists in auth store), the request interceptor SHALL add an Authorization header with the format `Bearer {token}`.

**Validates: Requirements 1.6, 7.2**

### Property 4: Unauthorized Response Handling

*For any* API response with status code 401, the response interceptor SHALL clear the auth store token and trigger navigation to the login page.

**Validates: Requirements 2.5, 7.3**

### Property 5: Token Filtering Consistency

*For any* combination of filter settings (type, status, tag), the displayed token list SHALL contain only tokens that match ALL active filter criteria.

**Validates: Requirements 3.7**

### Property 6: Chat History Accumulation

*For any* sequence of sent messages in a chat session, the conversation history SHALL contain all messages in chronological order until explicitly cleared.

**Validates: Requirements 5.4**

## Error Handling

### API Error Handling Strategy

```typescript
// 错误类型定义
interface ApiError {
  status: number
  code: string
  message: string
}

// 错误处理映射
const errorHandlers: Record<number, (error: ApiError) => void> = {
  401: () => {
    // 清除认证状态，跳转登录
    authStore.logout()
    router.push('/login')
    toast.error('会话已过期，请重新登录')
  },
  403: () => {
    toast.error('没有权限执行此操作')
  },
  404: () => {
    toast.error('请求的资源不存在')
  },
  500: () => {
    toast.error('服务器内部错误，请稍后重试')
  }
}

// 网络错误处理
const handleNetworkError = () => {
  toast.error('网络连接失败，请检查网络设置')
}
```

### 表单验证错误

- 登录表单：用户名和密码不能为空
- Token 添加：至少输入一个有效的 Token
- 配置保存：数值字段必须为有效数字

### 边界情况处理

- Token 列表为空时显示空状态提示
- 网络请求超时显示重试选项
- 流式响应中断时显示部分内容并提示

## Testing Strategy

### 测试框架选择

- **单元测试**: Vitest (与 Vite 深度集成)
- **组件测试**: Vue Test Utils + Vitest
- **属性测试**: fast-check (JavaScript 属性测试库)
- **E2E 测试**: Playwright (可选)

### 测试配置

```typescript
// vitest.config.ts
import { defineConfig } from 'vitest/config'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  test: {
    environment: 'jsdom',
    globals: true,
    coverage: {
      provider: 'v8',
      reporter: ['text', 'json', 'html']
    }
  }
})
```

### 属性测试示例

```typescript
// tests/properties/auth.property.test.ts
import { describe, it, expect } from 'vitest'
import fc from 'fast-check'
import { useAuthStore } from '@/stores/auth'
import { createPinia, setActivePinia } from 'pinia'

describe('Auth Store Properties', () => {
  // Feature: vue-web-frontend, Property 2: Session Persistence Round Trip
  // Validates: Requirements 2.6
  it('should persist and recover session token', () => {
    fc.assert(
      fc.property(fc.string({ minLength: 1 }), (token) => {
        setActivePinia(createPinia())
        const store = useAuthStore()
        
        // Store token
        store.token = token
        localStorage.setItem('adminToken', token)
        
        // Simulate page reload by creating new store
        setActivePinia(createPinia())
        const newStore = useAuthStore()
        
        // Token should be recovered
        return newStore.token === token
      }),
      { numRuns: 100 }
    )
  })
})
```

### 单元测试示例

```typescript
// tests/unit/stores/auth.test.ts
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { setActivePinia, createPinia } from 'pinia'
import { useAuthStore } from '@/stores/auth'

describe('Auth Store', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
  })

  it('should login successfully with valid credentials', async () => {
    const store = useAuthStore()
    vi.mock('@/api/auth', () => ({
      login: vi.fn().mockResolvedValue({ success: true, token: 'test-token' })
    }))
    
    const result = await store.login('admin', 'password')
    
    expect(result.success).toBe(true)
    expect(store.token).toBe('test-token')
    expect(localStorage.getItem('adminToken')).toBe('test-token')
  })

  it('should clear token on logout', () => {
    const store = useAuthStore()
    store.token = 'test-token'
    localStorage.setItem('adminToken', 'test-token')
    
    store.logout()
    
    expect(store.token).toBeNull()
    expect(localStorage.getItem('adminToken')).toBeNull()
  })
})
```

### 组件测试示例

```typescript
// tests/components/TokenTable.test.ts
import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import TokenTable from '@/components/tokens/TokenTable.vue'

describe('TokenTable', () => {
  it('should render all token columns', () => {
    const wrapper = mount(TokenTable, {
      props: {
        tokens: [
          {
            token: 'test-token',
            token_type: 'sso',
            status: '正常',
            remaining_queries: 100,
            heavy_remaining_queries: 50,
            tags: ['tag1'],
            note: 'test note',
            created_time: Date.now()
          }
        ]
      }
    })
    
    expect(wrapper.text()).toContain('test-token')
    expect(wrapper.text()).toContain('sso')
    expect(wrapper.text()).toContain('正常')
  })
})
```

### 测试覆盖目标

| 类型 | 覆盖率目标 | 说明 |
|------|-----------|------|
| 单元测试 | 80%+ | Stores, Composables, Utils |
| 组件测试 | 70%+ | 关键交互组件 |
| 属性测试 | 100 次迭代 | 6 个核心属性 |
| E2E 测试 | 关键流程 | 登录、Token 管理、配置保存 |
