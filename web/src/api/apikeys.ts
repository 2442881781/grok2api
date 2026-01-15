import api from './index'
import type { ProviderName } from '@/types'

export interface ApiKey {
    key: string
    name: string
    created_at: string
    status: 'active' | 'disabled'
    /** 允许的供应商列表（供应商级别绑定） */
    allowed_providers: ProviderName[]
    /** 允许的具体凭证列表（凭证级别绑定） */
    allowed_credentials: string[]
    /** 是否启用缓存 (Context Caching) */
    cache_enabled: boolean
    /** 缓存时长(秒), 如 300(5分钟) 或 3600(1小时) */
    cache_ttl_seconds?: number
}

export interface CreateApiKeyRequest {
    name: string
    /** 允许的供应商列表 */
    allowed_providers?: ProviderName[]
    /** 允许的具体凭证列表 */
    allowed_credentials?: string[]
    /** 是否启用缓存 */
    cache_enabled?: boolean
    /** 缓存时长(秒) */
    cache_ttl_seconds?: number
}

export interface UpdateApiKeyRequest {
    name?: string
    status?: string
    allowed_providers?: ProviderName[]
    allowed_credentials?: string[]
    cache_enabled?: boolean
    cache_ttl_seconds?: number
}

export const apikeysApi = {
    // 获取所有 Key
    getAll: () => api.get<ApiKey[]>('/api/admin/apikeys/').then(res => res.data),

    // 创建 Key
    create: (data: CreateApiKeyRequest) => api.post<ApiKey>('/api/admin/apikeys/', data).then(res => res.data),

    // 更新 Key
    update: (key: string, data: UpdateApiKeyRequest) => api.put<ApiKey>(`/api/admin/apikeys/${key}`, data).then(res => res.data),

    // 删除 Key
    delete: (key: string) => api.delete<{ success: boolean }>(`/api/admin/apikeys/${key}`).then(res => res.data),

    // Toggle status helper
    toggleStatus: (key: string, currentStatus: string) => {
        const newStatus = currentStatus === 'active' ? 'disabled' : 'active'
        return api.put<ApiKey>(`/api/admin/apikeys/${key}`, { status: newStatus }).then(res => res.data)
    },

    // Toggle cache helper
    toggleCache: (key: string, currentEnabled: boolean) => {
        return api.put<ApiKey>(`/api/admin/apikeys/${key}`, { cache_enabled: !currentEnabled }).then(res => res.data)
    },

    // Update cache settings
    updateCache: (key: string, enabled: boolean, ttlSeconds?: number) => {
        return api.put<ApiKey>(`/api/admin/apikeys/${key}`, {
            cache_enabled: enabled,
            cache_ttl_seconds: ttlSeconds
        }).then(res => res.data)
    }
}
