/**
 * Credentials Store - 凭证管理状态
 * Requirements: 3.1, 3.2, 3.3, 3.4, 3.7, 12.1, 12.2, 12.3
 */

import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import * as credentialsApi from '@/api/credentials'
import type { EditCredentialRequest, KiroUsageItem } from '@/api/credentials'
import type {
  Credential,
  CredentialStats,
  CredentialFilters,
  AddCredentialsRequest,
  DeleteCredentialsRequest,
  UpdateTagsRequest,
  UpdateNoteRequest,
  UpdateAccountRequest,
  TestCredentialRequest,
  TestCredentialResponse,
  ProviderCredentialStats,
  ProviderName
} from '@/types'
import { getActiveProviderKeys, loadProviders } from '@/utils/providerConfig'

const defaultStats: CredentialStats = {
  total: 0,
  active: 0,
  unused: 0,
  limited: 0,
  expired: 0
}

export const useCredentialsStore = defineStore('credentials', () => {
  // State
  const credentials = ref<Credential[]>([])
  const stats = ref<{
    normal: CredentialStats
    super: CredentialStats
    total: number
    by_provider: ProviderCredentialStats[]
  }>({
    normal: { ...defaultStats },
    super: { ...defaultStats },
    total: 0,
    by_provider: []
  })
  const loading = ref(false)
  const filters = ref<CredentialFilters>({
    type: 'all',
    status: 'all',
    tag: '',
    provider: 'all'
  })
  const selectedCredentials = ref<string[]>([])

  // Kiro 用量状态
  const kiroUsage = ref<{
    credentials: KiroUsageItem[]
    total_usage_limit: number
    total_current_usage: number
    total_balance: number
  }>({
    credentials: [],
    total_usage_limit: 0,
    total_current_usage: 0,
    total_balance: 0
  })
  const kiroUsageLoading = ref(false)
  // Getters
  /**
   * 根据筛选条件过滤凭证列表
   * Requirements: 3.7, 12.1
   */
  const filteredCredentials = computed(() => {
    return credentials.value.filter((credential) => {
      // Provider 筛选
      if (filters.value.provider !== 'all' && credential.provider !== filters.value.provider) {
        return false
      }
      // 类型筛选
      if (filters.value.type !== 'all' && credential.credential_type !== filters.value.type) {
        return false
      }
      // 状态筛选
      if (filters.value.status !== 'all' && credential.status !== filters.value.status) {
        return false
      }
      // 标签筛选
      if (filters.value.tag && !credential.tags.includes(filters.value.tag)) {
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
    credentials.value.forEach((credential) => {
      credential.tags.forEach((tag) => tagSet.add(tag))
    })
    return Array.from(tagSet).sort()
  })

  /**
   * 获取所有可用的 Provider 列表
   * Requirements: 12.1
   * 从共享配置中获取，确保筛选器显示完整选项
   */
  const availableProviders = computed((): ProviderName[] => {
    return getActiveProviderKeys()
  })

  // Actions
  /**
   * 获取凭证列表
   * Requirements: 3.2
   */
  async function fetchCredentials(): Promise<void> {
    loading.value = true
    try {
      // 确保供应商配置已加载
      await loadProviders()
      credentials.value = await credentialsApi.getCredentials()
    } finally {
      loading.value = false
    }
  }

  /**
   * 获取凭证统计信息
   * Requirements: 3.1, 12.3
   */
  async function fetchStats(): Promise<void> {
    const data = await credentialsApi.getCredentialStats()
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
   * 添加凭证
   * Requirements: 3.3
   */
  async function addCredentials(data: AddCredentialsRequest): Promise<{ success: boolean; count?: number; message?: string }> {
    const response = await credentialsApi.addCredentials(data)
    if (response.success) {
      await fetchCredentials()
      await fetchStats()
    }
    return {
      success: response.success,
      count: response.count,
      message: response.message
    }
  }

  /**
   * 删除凭证
   * Requirements: 3.4
   */
  async function deleteCredentials(data: DeleteCredentialsRequest): Promise<{ success: boolean; count?: number; message?: string }> {
    const response = await credentialsApi.deleteCredentials(data)
    if (response.success) {
      // 清除已删除的选中项
      selectedCredentials.value = selectedCredentials.value.filter(
        (c) => !data.credentials.includes(c)
      )
      await fetchCredentials()
      await fetchStats()
    }
    return {
      success: response.success,
      count: response.count,
      message: response.message
    }
  }

  /**
   * 更新凭证标签
   */
  async function updateTags(data: UpdateTagsRequest): Promise<{ success: boolean; tags?: string[]; message?: string }> {
    const response = await credentialsApi.updateTags(data)
    if (response.success) {
      // 更新本地状态
      const credential = credentials.value.find((c) => c.credential === data.credential)
      if (credential && response.tags) {
        credential.tags = response.tags
      }
    }
    return {
      success: response.success,
      tags: response.tags,
      message: response.message
    }
  }

  /**
   * 更新凭证备注
   */
  async function updateNote(data: UpdateNoteRequest): Promise<{ success: boolean; note?: string; message?: string }> {
    const response = await credentialsApi.updateNote(data)
    if (response.success) {
      // 更新本地状态
      const credential = credentials.value.find((c) => c.credential === data.credential)
      if (credential && response.note !== undefined) {
        credential.note = response.note
      }
    }
    return {
      success: response.success,
      note: response.note,
      message: response.message
    }
  }

  /**
   * 更新凭证账号
   */
  async function updateAccount(data: UpdateAccountRequest): Promise<{ success: boolean; account?: string; message?: string }> {
    const response = await credentialsApi.updateAccount(data)
    if (response.success) {
      // 更新本地状态
      const credential = credentials.value.find((c) => c.credential === data.credential)
      if (credential && response.account !== undefined) {
        credential.account = response.account
      }
    }
    return {
      success: response.success,
      account: response.account,
      message: response.message
    }
  }

  /**
   * 更新凭证值
   */
  async function updateCredentialValue(data: { old_credential: string; new_credential: string; credential_type: string; provider?: string }): Promise<{ success: boolean; message?: string }> {
    const response = await credentialsApi.updateCredentialValue(data)
    if (response.success) {
      // 刷新列表以获取更新后的数据
      await fetchCredentials()
    }
    return {
      success: response.success,
      message: response.message
    }
  }

  /**
   * 统一编辑凭证 - 一次性更新多个字段
   */
  async function editCredential(data: EditCredentialRequest): Promise<{ success: boolean; message?: string; updated_fields?: string[] }> {
    const response = await credentialsApi.editCredential(data)
    if (response.success) {
      // 刷新列表以获取更新后的数据
      await fetchCredentials()
    }
    return {
      success: response.success,
      message: response.message,
      updated_fields: response.updated_fields
    }
  }

  /**
   * 测试凭证有效性
   */
  async function testCredential(data: TestCredentialRequest): Promise<TestCredentialResponse> {
    return await credentialsApi.testCredential(data)
  }

  /**
   * 获取 Kiro 用量信息
   */
  async function fetchKiroUsage(): Promise<void> {
    kiroUsageLoading.value = true
    try {
      const data = await credentialsApi.getKiroUsage()
      if (data) {
        kiroUsage.value = data
      }
    } catch (error) {
      console.error('获取 Kiro 用量失败:', error)
    } finally {
      kiroUsageLoading.value = false
    }
  }

  /**
   * 添加 Kiro 凭证
   */
  async function addKiroCredential(data: { file_path: string; account?: string }): Promise<{ success: boolean; message?: string }> {
    const response = await credentialsApi.addKiroCredential(data)
    if (response.success) {
      await fetchCredentials()
      await fetchStats()
    }
    return {
      success: response.success,
      message: response.message
    }
  }

  /**
   * 设置筛选条件
   * Requirements: 3.7
   */
  function setFilters(newFilters: Partial<CredentialFilters>): void {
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
   * 选择/取消选择凭证
   */
  function toggleSelection(credentialValue: string): void {
    const index = selectedCredentials.value.indexOf(credentialValue)
    if (index === -1) {
      selectedCredentials.value.push(credentialValue)
    } else {
      selectedCredentials.value.splice(index, 1)
    }
  }

  /**
   * 全选/取消全选
   */
  function selectAll(select: boolean): void {
    if (select) {
      selectedCredentials.value = filteredCredentials.value.map((c) => c.credential)
    } else {
      selectedCredentials.value = []
    }
  }

  /**
   * 清除选择
   */
  function clearSelection(): void {
    selectedCredentials.value = []
  }

  return {
    // State
    credentials,
    stats,
    loading,
    filters,
    selectedCredentials,
    kiroUsage,
    kiroUsageLoading,
    // Getters
    filteredCredentials,
    allTags,
    availableProviders,
    // Actions
    fetchCredentials,
    fetchStats,
    addCredentials,
    deleteCredentials,
    updateTags,
    updateNote,
    updateAccount,
    updateCredentialValue,
    editCredential,
    testCredential,
    fetchKiroUsage,
    addKiroCredential,
    setFilters,
    resetFilters,
    toggleSelection,
    selectAll,
    clearSelection
  }
})
