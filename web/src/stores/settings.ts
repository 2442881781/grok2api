/**
 * Settings Store - 配置管理状态
 * Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 9.3, 9.4
 */

import { defineStore } from 'pinia'
import { ref } from 'vue'
import * as settingsApi from '@/api/settings'
import * as providersApi from '@/api/providers'
import type {
  GlobalConfig,
  GrokConfig,
  CacheSize,
  SaveSettingsRequest,
  ProviderInfo,
  ProviderConfigDetail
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
  
  // Provider state
  const providers = ref<ProviderInfo[]>([])
  const providerConfigs = ref<Record<string, ProviderConfigDetail>>({})
  const providersLoading = ref(false)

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

  /**
   * 获取所有 Provider 列表
   * Requirements: 9.3
   */
  async function fetchProviders(): Promise<ProviderInfo[]> {
    providersLoading.value = true
    try {
      const data = await providersApi.getProviders()
      providers.value = data
      return data
    } finally {
      providersLoading.value = false
    }
  }

  /**
   * 获取所有 Provider 配置详情
   * Requirements: 9.3
   */
  async function fetchProviderConfigs(): Promise<Record<string, ProviderConfigDetail>> {
    providersLoading.value = true
    try {
      const configs: Record<string, ProviderConfigDetail> = {}
      
      // Fetch config for each provider
      for (const provider of providers.value) {
        try {
          const config = await providersApi.getProviderConfig(provider.name)
          configs[provider.name] = config
        } catch (error) {
          console.error(`Failed to fetch config for ${provider.name}:`, error)
        }
      }
      
      providerConfigs.value = configs
      return configs
    } finally {
      providersLoading.value = false
    }
  }

  /**
   * 保存 Provider 配置
   * Requirements: 9.4
   */
  async function saveProviderConfig(name: string, config: Record<string, unknown>): Promise<void> {
    await providersApi.updateProviderConfig(name, config)
    
    // Refresh the provider config
    try {
      const updatedConfig = await providersApi.getProviderConfig(name)
      providerConfigs.value[name] = updatedConfig
      
      // Update provider list enabled status
      const providerIndex = providers.value.findIndex(p => p.name === name)
      if (providerIndex !== -1) {
        providers.value[providerIndex].enabled = updatedConfig.enabled
      }
    } catch (error) {
      console.error(`Failed to refresh config for ${name}:`, error)
    }
  }

  /**
   * 切换 Provider 启用状态
   * Requirements: 9.4
   */
  async function toggleProvider(name: string, enabled: boolean): Promise<void> {
    await providersApi.toggleProvider(name, enabled)
    
    // Update local state
    const providerIndex = providers.value.findIndex(p => p.name === name)
    if (providerIndex !== -1) {
      providers.value[providerIndex].enabled = enabled
    }
    
    if (providerConfigs.value[name]) {
      providerConfigs.value[name].enabled = enabled
    }
  }

  return {
    // State
    global,
    grok,
    cache,
    loading,
    providers,
    providerConfigs,
    providersLoading,
    // Actions
    fetchSettings,
    saveSettings,
    fetchCacheSize,
    clearAllCache,
    clearImageCache,
    clearVideoCache,
    fetchProviders,
    fetchProviderConfigs,
    saveProviderConfig,
    toggleProvider
  }
})
