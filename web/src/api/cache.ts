/**
 * Gemini Context Cache API
 * 提供缓存的创建、列表、删除、开关等管理功能
 */

import api from './index'

// ============ Types ============

export interface CacheRecord {
  id: number
  cache_name: string
  display_name: string
  model: string
  provider: string
  credential_key: string
  credential_key_masked: string
  content_summary: string
  token_count: number
  ttl_seconds: number
  expires_at: number
  enabled: boolean
  usage_count: number
  last_used_at: number | null
  created_at: number
  updated_at: number
  is_expired: boolean
  is_usable: boolean
}

export interface CacheStats {
  total: number
  enabled: number
  expired: number
  usable: number
  total_tokens: number
  total_usage: number
}

export interface CreateCacheRequest {
  api_key: string
  model: string
  display_name: string
  contents: Array<{ role: string; content: string }>
  system_instruction?: string
  ttl_seconds?: number
}

export interface ToggleCacheRequest {
  cache_name: string
  enabled: boolean
}

export interface DeleteCacheRequest {
  cache_name: string
  api_key?: string
  delete_remote?: boolean
}

export interface RefreshCacheRequest {
  cache_name: string
  api_key: string
  ttl_seconds?: number
}

export interface SyncCacheRequest {
  api_key: string
}

interface CacheResponse<T = unknown> {
  success: boolean
  message: string
  data?: T
}

// ============ API Functions ============

/**
 * 创建缓存
 */
export async function createCache(request: CreateCacheRequest): Promise<CacheResponse<{ cache_name: string }>> {
  const response = await api.post<CacheResponse<{ cache_name: string }>>('/api/admin/cache/create', request)
  return response.data
}

/**
 * 获取缓存列表
 */
export async function listCaches(params?: {
  credential_key?: string
  model?: string
  include_expired?: boolean
}): Promise<CacheRecord[]> {
  const response = await api.get<CacheResponse<{ caches: CacheRecord[] }>>('/api/admin/cache/list', { params })
  return response.data.data?.caches || []
}

/**
 * 获取缓存统计
 */
export async function getCacheStats(): Promise<CacheStats> {
  const response = await api.get<CacheResponse<CacheStats>>('/api/admin/cache/stats')
  return response.data.data || {
    total: 0,
    enabled: 0,
    expired: 0,
    usable: 0,
    total_tokens: 0,
    total_usage: 0,
  }
}

/**
 * 获取缓存详情
 */
export async function getCache(cacheName: string): Promise<CacheRecord | null> {
  const response = await api.get<CacheResponse<CacheRecord>>(`/api/admin/cache/${encodeURIComponent(cacheName)}`)
  return response.data.success ? response.data.data || null : null
}

/**
 * 开关缓存
 */
export async function toggleCache(request: ToggleCacheRequest): Promise<CacheResponse> {
  const response = await api.post<CacheResponse>('/api/admin/cache/toggle', request)
  return response.data
}

/**
 * 删除缓存
 */
export async function deleteCache(request: DeleteCacheRequest): Promise<CacheResponse> {
  const response = await api.post<CacheResponse>('/api/admin/cache/delete', request)
  return response.data
}

/**
 * 刷新缓存 TTL
 */
export async function refreshCache(request: RefreshCacheRequest): Promise<CacheResponse> {
  const response = await api.post<CacheResponse>('/api/admin/cache/refresh', request)
  return response.data
}

/**
 * 从远程同步缓存
 */
export async function syncCaches(request: SyncCacheRequest): Promise<CacheResponse<{ synced: number }>> {
  const response = await api.post<CacheResponse<{ synced: number }>>('/api/admin/cache/sync', request)
  return response.data
}

/**
 * 清理过期缓存
 */
export async function cleanupExpiredCaches(): Promise<CacheResponse<{ deleted_count: number }>> {
  const response = await api.post<CacheResponse<{ deleted_count: number }>>('/api/admin/cache/cleanup')
  return response.data
}

/**
 * 格式化过期时间
 */
export function formatExpireTime(expiresAt: number): string {
  const now = Date.now()
  const diff = expiresAt - now

  if (diff <= 0) {
    return '已过期'
  }

  const hours = Math.floor(diff / (1000 * 60 * 60))
  const minutes = Math.floor((diff % (1000 * 60 * 60)) / (1000 * 60))

  if (hours > 24) {
    const days = Math.floor(hours / 24)
    return `${days}天后过期`
  } else if (hours > 0) {
    return `${hours}小时${minutes}分钟后过期`
  } else {
    return `${minutes}分钟后过期`
  }
}

/**
 * 格式化 Token 数量
 */
export function formatTokenCount(count: number): string {
  if (count >= 1000000) {
    return `${(count / 1000000).toFixed(1)}M`
  } else if (count >= 1000) {
    return `${(count / 1000).toFixed(1)}K`
  }
  return count.toString()
}
