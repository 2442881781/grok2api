/**
 * Tokens Store - Token 管理状态
 * Requirements: 3.1, 3.2, 3.3, 3.4, 3.7, 12.1, 12.2, 12.3
 */

import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import * as tokensApi from '@/api/tokens'
import type {
  Token,
  TokenStats,
  TokenFilters,
  AddTokensRequest,
  DeleteTokensRequest,
  UpdateTagsRequest,
  UpdateNoteRequest,
  TestTokenRequest,
  TestTokenResponse,
  ProviderTokenStats,
  ProviderName
} from '@/types'

const defaultStats: TokenStats = {
  total: 0,
  active: 0,
  unused: 0,
  limited: 0,
  expired: 0
}

export const useTokensStore = defineStore('tokens', () => {
  // State
  const tokens = ref<Token[]>([])
  const stats = ref<{
    normal: TokenStats
    super: TokenStats
    total: number
    by_provider: ProviderTokenStats[]
  }>({
    normal: { ...defaultStats },
    super: { ...defaultStats },
    total: 0,
    by_provider: []
  })
  const loading = ref(false)
  const filters = ref<TokenFilters>({
    type: 'all',
    status: 'all',
    tag: '',
    provider: 'all'
  })
  const selectedTokens = ref<string[]>([])

  // Getters
  /**
   * 根据筛选条件过滤 Token 列表
   * Requirements: 3.7, 12.1
   */
  const filteredTokens = computed(() => {
    return tokens.value.filter((token) => {
      // Provider 筛选
      if (filters.value.provider !== 'all' && token.provider !== filters.value.provider) {
        return false
      }
      // 类型筛选
      if (filters.value.type !== 'all' && token.token_type !== filters.value.type) {
        return false
      }
      // 状态筛选
      if (filters.value.status !== 'all' && token.status !== filters.value.status) {
        return false
      }
      // 标签筛选
      if (filters.value.tag && !token.tags.includes(filters.value.tag)) {
        return false
      }
      return true
    })
  })

  /**
   * 获取所有唯一标签
   */
  const allTags = computed(() => {
    const tagSet = new Set<string>()
    tokens.value.forEach((token) => {
      token.tags.forEach((tag) => tagSet.add(tag))
    })
    return Array.from(tagSet).sort()
  })

  /**
   * 获取所有可用的 Provider 列表
   * Requirements: 12.1
   */
  const availableProviders = computed(() => {
    const providerSet = new Set<ProviderName>()
    tokens.value.forEach((token) => {
      if (token.provider) {
        providerSet.add(token.provider)
      }
    })
    return Array.from(providerSet).sort()
  })

  // Actions
  /**
   * 获取 Token 列表
   * Requirements: 3.2
   */
  async function fetchTokens(): Promise<void> {
    loading.value = true
    try {
      tokens.value = await tokensApi.getTokens()
    } finally {
      loading.value = false
    }
  }

  /**
   * 获取 Token 统计信息
   * Requirements: 3.1, 12.3
   */
  async function fetchStats(): Promise<void> {
    const data = await tokensApi.getTokenStats()
    if (data) {
      stats.value = {
        normal: data.normal,
        super: data.super,
        total: data.total,
        by_provider: data.by_provider || []
      }
    }
  }

  /**
   * 添加 Token
   * Requirements: 3.3
   */
  async function addTokens(data: AddTokensRequest): Promise<{ success: boolean; count?: number; message?: string }> {
    const response = await tokensApi.addTokens(data)
    if (response.success) {
      await fetchTokens()
      await fetchStats()
    }
    return {
      success: response.success,
      count: response.count,
      message: response.message
    }
  }

  /**
   * 删除 Token
   * Requirements: 3.4
   */
  async function deleteTokens(data: DeleteTokensRequest): Promise<{ success: boolean; count?: number; message?: string }> {
    const response = await tokensApi.deleteTokens(data)
    if (response.success) {
      // 清除已删除的选中项
      selectedTokens.value = selectedTokens.value.filter(
        (t) => !data.tokens.includes(t)
      )
      await fetchTokens()
      await fetchStats()
    }
    return {
      success: response.success,
      count: response.count,
      message: response.message
    }
  }

  /**
   * 更新 Token 标签
   */
  async function updateTags(data: UpdateTagsRequest): Promise<{ success: boolean; tags?: string[]; message?: string }> {
    const response = await tokensApi.updateTags(data)
    if (response.success) {
      // 更新本地状态
      const token = tokens.value.find((t) => t.token === data.token)
      if (token && response.tags) {
        token.tags = response.tags
      }
    }
    return {
      success: response.success,
      tags: response.tags,
      message: response.message
    }
  }

  /**
   * 更新 Token 备注
   */
  async function updateNote(data: UpdateNoteRequest): Promise<{ success: boolean; note?: string; message?: string }> {
    const response = await tokensApi.updateNote(data)
    if (response.success) {
      // 更新本地状态
      const token = tokens.value.find((t) => t.token === data.token)
      if (token && response.note !== undefined) {
        token.note = response.note
      }
    }
    return {
      success: response.success,
      note: response.note,
      message: response.message
    }
  }

  /**
   * 更新 Token 值
   */
  async function updateTokenValue(data: { old_token: string; new_token: string; token_type: string }): Promise<{ success: boolean; message?: string }> {
    const response = await tokensApi.updateTokenValue(data)
    if (response.success) {
      // 刷新列表以获取更新后的数据
      await fetchTokens()
    }
    return {
      success: response.success,
      message: response.message
    }
  }

  /**
   * 测试 Token 有效性
   */
  async function testToken(data: TestTokenRequest): Promise<TestTokenResponse> {
    return await tokensApi.testToken(data)
  }

  /**
   * 设置筛选条件
   * Requirements: 3.7
   */
  function setFilters(newFilters: Partial<TokenFilters>): void {
    filters.value = { ...filters.value, ...newFilters }
  }

  /**
   * 重置筛选条件
   */
  function resetFilters(): void {
    filters.value = {
      type: 'all',
      status: 'all',
      tag: '',
      provider: 'all'
    }
  }

  /**
   * 选择/取消选择 Token
   */
  function toggleSelection(tokenValue: string): void {
    const index = selectedTokens.value.indexOf(tokenValue)
    if (index === -1) {
      selectedTokens.value.push(tokenValue)
    } else {
      selectedTokens.value.splice(index, 1)
    }
  }

  /**
   * 全选/取消全选
   */
  function selectAll(select: boolean): void {
    if (select) {
      selectedTokens.value = filteredTokens.value.map((t) => t.token)
    } else {
      selectedTokens.value = []
    }
  }

  /**
   * 清除选择
   */
  function clearSelection(): void {
    selectedTokens.value = []
  }

  return {
    // State
    tokens,
    stats,
    loading,
    filters,
    selectedTokens,
    // Getters
    filteredTokens,
    allTags,
    availableProviders,
    // Actions
    fetchTokens,
    fetchStats,
    addTokens,
    deleteTokens,
    updateTags,
    updateNote,
    updateTokenValue,
    testToken,
    setFilters,
    resetFilters,
    toggleSelection,
    selectAll,
    clearSelection
  }
})
