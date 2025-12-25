/**
 * Usage Store - 用量统计状态管理
 * Requirements: 3.6, 6.1
 */

import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import * as usageApi from '@/api/usage'
import type {
  UsageSummary,
  UsageRecord,
  UsageFilters,
  UsagePagination
} from '@/types'

export const useUsageStore = defineStore('usage', () => {
  // State
  const summary = ref<UsageSummary | null>(null)
  const records = ref<UsageRecord[]>([])
  const total = ref(0)
  const loading = ref(false)
  const lastRefresh = ref<Date | null>(null)
  const filters = ref<UsageFilters>({
    startDate: null,
    endDate: null,
    model: null,
    provider: null
  })
  const pagination = ref<UsagePagination>({
    page: 1,
    pageSize: 50
  })

  // Getters
  /**
   * 获取所有可用的模型列表（从汇总数据中提取）
   */
  const availableModels = computed(() => {
    if (!summary.value?.by_model) return []
    return Object.keys(summary.value.by_model).sort()
  })

  /**
   * 获取所有可用的供应商列表（从模型名称中提取）
   */
  const availableProviders = computed(() => {
    if (!summary.value?.by_model) return []
    const providers = new Set<string>()
    Object.keys(summary.value.by_model).forEach(model => {
      const provider = model.split('/')[0]
      if (provider) {
        providers.add(provider)
      }
    })
    return Array.from(providers).sort()
  })

  /**
   * 获取每日用量数据（用于图表）
   */
  const dailyUsageData = computed(() => {
    if (!summary.value?.by_date) return []
    return Object.entries(summary.value.by_date)
      .map(([date, stats]) => ({
        date,
        tokens: stats.total_tokens
      }))
      .sort((a, b) => a.date.localeCompare(b.date))
  })

  /**
   * 获取模型用量分布数据（用于饼图）
   */
  const modelUsageData = computed(() => {
    if (!summary.value?.by_model) return []
    return Object.entries(summary.value.by_model)
      .map(([model, stats]) => ({
        model,
        tokens: stats.total_tokens
      }))
      .sort((a, b) => b.tokens - a.tokens)
  })

  /**
   * 是否有数据
   */
  const hasData = computed(() => {
    return summary.value !== null && summary.value.total_requests > 0
  })

  /**
   * 总页数
   */
  const totalPages = computed(() => {
    return Math.ceil(total.value / pagination.value.pageSize)
  })

  // Actions
  /**
   * 获取用量汇总
   * Requirements: 3.6
   */
  async function fetchSummary(): Promise<void> {
    loading.value = true
    try {
      summary.value = await usageApi.getUsageSummary({
        startDate: filters.value.startDate,
        endDate: filters.value.endDate,
        model: filters.value.model,
        provider: filters.value.provider
      })
      lastRefresh.value = new Date()
    } finally {
      loading.value = false
    }
  }

  /**
   * 获取用量记录（分页）
   * Requirements: 3.6
   */
  async function fetchRecords(): Promise<void> {
    loading.value = true
    try {
      const result = await usageApi.getUsageRecords({
        startDate: filters.value.startDate,
        endDate: filters.value.endDate,
        model: filters.value.model,
        provider: filters.value.provider,
        page: pagination.value.page,
        pageSize: pagination.value.pageSize
      })
      records.value = result.records
      total.value = result.total
      lastRefresh.value = new Date()
    } finally {
      loading.value = false
    }
  }

  /**
   * 刷新所有数据（汇总和记录）
   * Requirements: 6.1
   */
  async function refresh(): Promise<void> {
    loading.value = true
    try {
      await Promise.all([fetchSummary(), fetchRecords()])
    } finally {
      loading.value = false
    }
  }

  /**
   * 清除用量记录
   * Requirements: 5.3, 5.4
   */
  async function clearRecords(beforeDate?: string): Promise<number> {
    loading.value = true
    try {
      const deletedCount = await usageApi.clearUsageRecords({ beforeDate })
      // 清除后刷新数据
      await refresh()
      return deletedCount
    } finally {
      loading.value = false
    }
  }

  /**
   * 设置筛选条件
   * Requirements: 3.6
   */
  function setFilters(newFilters: Partial<UsageFilters>): void {
    filters.value = { ...filters.value, ...newFilters }
    // 重置分页到第一页
    pagination.value.page = 1
  }

  /**
   * 重置筛选条件
   */
  function resetFilters(): void {
    filters.value = {
      startDate: null,
      endDate: null,
      model: null,
      provider: null
    }
    pagination.value.page = 1
  }

  /**
   * 设置分页
   */
  function setPage(page: number): void {
    pagination.value.page = page
  }

  /**
   * 设置每页大小
   */
  function setPageSize(pageSize: number): void {
    pagination.value.pageSize = pageSize
    pagination.value.page = 1
  }

  /**
   * 重置状态
   */
  function reset(): void {
    summary.value = null
    records.value = []
    total.value = 0
    loading.value = false
    lastRefresh.value = null
    filters.value = {
      startDate: null,
      endDate: null,
      model: null,
      provider: null
    }
    pagination.value = {
      page: 1,
      pageSize: 50
    }
  }

  return {
    // State
    summary,
    records,
    total,
    loading,
    lastRefresh,
    filters,
    pagination,
    // Getters
    availableModels,
    availableProviders,
    dailyUsageData,
    modelUsageData,
    hasData,
    totalPages,
    // Actions
    fetchSummary,
    fetchRecords,
    refresh,
    clearRecords,
    setFilters,
    resetFilters,
    setPage,
    setPageSize,
    reset
  }
})
