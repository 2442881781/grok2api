/**
 * Models Store - 模型管理状态
 */

import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import * as modelsApi from '@/api/models'
import type { ModelInfo, ProviderInfo, ModelFilters, ModelCapability } from '@/types/model'

export const useModelsStore = defineStore('models', () => {
  // State
  const models = ref<ModelInfo[]>([])
  const providers = ref<ProviderInfo[]>([])
  const loading = ref(false)
  const filters = ref<ModelFilters>({
    provider: 'all',
    search: ''
  })

  // Getters
  /** 根据筛选条件过滤模型列表 */
  const filteredModels = computed(() => {
    return models.value.filter((model) => {
      // Provider 筛选
      if (filters.value.provider !== 'all' && model.provider !== filters.value.provider) {
        return false
      }
      // 搜索筛选
      if (filters.value.search) {
        const search = filters.value.search.toLowerCase()
        return model.id.toLowerCase().includes(search) || 
               model.name.toLowerCase().includes(search)
      }
      return true
    })
  })

  /** 按 Provider 分组的模型 */
  const modelsByProvider = computed(() => {
    const grouped: Record<string, ModelInfo[]> = {}
    for (const model of filteredModels.value) {
      if (!grouped[model.provider]) {
        grouped[model.provider] = []
      }
      grouped[model.provider]!.push(model)
    }
    return grouped
  })

  /** 所有可用的能力列表 */
  const availableCapabilities = computed((): ModelCapability[] => {
    const caps = new Set<ModelCapability>()
    models.value.forEach(m => m.capabilities.forEach(c => caps.add(c)))
    return Array.from(caps).sort()
  })

  /** 所有可用的 Provider 列表 */
  const availableProviders = computed(() => {
    const providerSet = new Set<string>()
    models.value.forEach(m => providerSet.add(m.provider))
    return Array.from(providerSet).sort()
  })

  /** 模型统计 */
  const stats = computed(() => ({
    total: models.value.length,
    byProvider: Object.fromEntries(
      availableProviders.value.map(p => [p, models.value.filter(m => m.provider === p).length])
    ),
    byCapability: Object.fromEntries(
      availableCapabilities.value.map(c => [c, models.value.filter(m => m.capabilities.includes(c)).length])
    )
  }))

  // Actions
  /** 获取模型列表 */
  async function fetchModels(): Promise<void> {
    loading.value = true
    try {
      models.value = await modelsApi.getModels()
    } finally {
      loading.value = false
    }
  }

  /** 获取 Provider 列表 */
  async function fetchProviders(): Promise<void> {
    try {
      providers.value = await modelsApi.getProviders()
    } catch {
      // Provider API 可能不存在，忽略错误
      providers.value = []
    }
  }

  /** 启用 Provider */
  async function enableProvider(name: string): Promise<boolean> {
    const result = await modelsApi.enableProvider(name)
    if (result.success) {
      await fetchModels()
      await fetchProviders()
    }
    return result.success
  }

  /** 禁用 Provider */
  async function disableProvider(name: string): Promise<boolean> {
    const result = await modelsApi.disableProvider(name)
    if (result.success) {
      await fetchModels()
      await fetchProviders()
    }
    return result.success
  }

  /** 设置筛选条件 */
  function setFilters(newFilters: Partial<ModelFilters>): void {
    filters.value = { ...filters.value, ...newFilters }
  }

  /** 重置筛选条件 */
  function resetFilters(): void {
    filters.value = { provider: 'all', search: '' }
  }

  return {
    // State
    models,
    providers,
    loading,
    filters,
    // Getters
    filteredModels,
    modelsByProvider,
    availableCapabilities,
    availableProviders,
    stats,
    // Actions
    fetchModels,
    fetchProviders,
    enableProvider,
    disableProvider,
    setFilters,
    resetFilters
  }
})
