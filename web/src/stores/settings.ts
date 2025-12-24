/**
 * Settings Store - 配置管理状态
 * Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 4.6
 */

import { defineStore } from 'pinia'
import { ref } from 'vue'
import * as settingsApi from '@/api/settings'
import type {
  GlobalConfig,
  GrokConfig,
  CacheSize,
  SaveSettingsRequest
} from '@/types'

const defaultCacheSize: CacheSize = {
  image_size: '0 B',
  video_size: '0 B',
  total_size: '0 B'
}

export const useSettingsStore = defineStore('settings', () => {
  // State
  const global = ref<GlobalConfig | null>(null)
  const grok = ref<GrokConfig | null>(null)
  const cache = ref<CacheSize>({ ...defaultCacheSize })
  const loading = ref(false)

  // Actions
  /**
   * 获取系统配置
   * Requirements: 4.1, 4.2, 4.3
   */
  async function fetchSettings(): Promise<void> {
    loading.value = true
    try {
      const data = await settingsApi.getSettings()
      global.value = data.global
      grok.value = data.grok
    } finally {
      loading.value = false
    }
  }

  /**
   * 保存系统配置
   * Requirements: 4.4
   */
  async function saveSettings(data: SaveSettingsRequest): Promise<void> {
    loading.value = true
    try {
      await settingsApi.saveSettings(data)
      // 更新本地状态
      if (data.global_config && global.value) {
        global.value = { ...global.value, ...data.global_config }
      }
      if (data.grok_config && grok.value) {
        grok.value = { ...grok.value, ...data.grok_config }
      }
    } finally {
      loading.value = false
    }
  }

  /**
   * 获取缓存大小
   * Requirements: 4.5
   */
  async function fetchCacheSize(): Promise<void> {
    const data = await settingsApi.getCacheSize()
    if (data) {
      cache.value = data
    }
  }

  /**
   * 清理所有缓存
   * Requirements: 4.6
   */
  async function clearAllCache(): Promise<{ success: boolean; deleted_count?: number; message?: string }> {
    const response = await settingsApi.clearAllCache()
    if (response.success) {
      await fetchCacheSize()
    }
    return {
      success: response.success,
      deleted_count: response.data?.deleted_count,
      message: response.message
    }
  }

  /**
   * 清理图片缓存
   * Requirements: 4.6
   */
  async function clearImageCache(): Promise<{ success: boolean; deleted_count?: number; message?: string }> {
    const response = await settingsApi.clearImageCache()
    if (response.success) {
      await fetchCacheSize()
    }
    return {
      success: response.success,
      deleted_count: response.data?.deleted_count,
      message: response.message
    }
  }

  /**
   * 清理视频缓存
   * Requirements: 4.6
   */
  async function clearVideoCache(): Promise<{ success: boolean; deleted_count?: number; message?: string }> {
    const response = await settingsApi.clearVideoCache()
    if (response.success) {
      await fetchCacheSize()
    }
    return {
      success: response.success,
      deleted_count: response.data?.deleted_count,
      message: response.message
    }
  }

  return {
    // State
    global,
    grok,
    cache,
    loading,
    // Actions
    fetchSettings,
    saveSettings,
    fetchCacheSize,
    clearAllCache,
    clearImageCache,
    clearVideoCache
  }
})
