/**
 * 配置管理 API
 * Requirements: 7.1
 */

import api from './index'
import type {
  SaveSettingsRequest,
  SettingsResponse,
  CacheSizeResponse,
  ClearCacheResponse,
  GlobalConfig,
  GrokConfig
} from '@/types'

/**
 * 获取系统配置
 */
export async function getSettings(): Promise<{ global: GlobalConfig; grok: GrokConfig }> {
  const response = await api.get<SettingsResponse>('/api/settings')
  return response.data.data!
}

/**
 * 保存系统配置
 */
export async function saveSettings(data: SaveSettingsRequest): Promise<void> {
  await api.post('/api/settings', data)
}

/**
 * 获取缓存大小
 */
export async function getCacheSize(): Promise<CacheSizeResponse['data']> {
  const response = await api.get<CacheSizeResponse>('/api/cache/size')
  return response.data.data!
}

/**
 * 清理所有缓存
 */
export async function clearAllCache(): Promise<ClearCacheResponse> {
  const response = await api.post<ClearCacheResponse>('/api/cache/clear')
  return response.data
}

/**
 * 清理图片缓存
 */
export async function clearImageCache(): Promise<ClearCacheResponse> {
  const response = await api.post<ClearCacheResponse>('/api/cache/clear/images')
  return response.data
}

/**
 * 清理视频缓存
 */
export async function clearVideoCache(): Promise<ClearCacheResponse> {
  const response = await api.post<ClearCacheResponse>('/api/cache/clear/videos')
  return response.data
}
