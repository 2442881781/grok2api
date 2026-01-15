<script setup lang="ts">
/**
 * CredentialsView - 凭证管理页面
 * Requirements: 3.1, 3.2, 3.4, 3.8, 3.9, 12.1, 12.2, 12.3 - 整合统计、筛选、表格、弹窗组件
 */
import { ref, onMounted } from 'vue'
import { storeToRefs } from 'pinia'
import { useCredentialsStore } from '@/stores/credentials'
import { useConfirm } from '@/composables/useConfirm'
import { toast } from '@/composables/useToast'
import AppHeader from '@/components/layout/AppHeader.vue'
import CredentialStats from '@/components/credentials/CredentialStats.vue'
import CredentialFilters from '@/components/credentials/CredentialFilters.vue'
import CredentialTable from '@/components/credentials/CredentialTable.vue'
import AddCredentialModal from '@/components/credentials/AddCredentialModal.vue'
import CacheManagement from '@/components/credentials/CacheManagement.vue'
import UiButton from '@/components/ui/Button.vue'
import type { CredentialType, CredentialFilters as CredentialFiltersType, ProviderName } from '@/types'
import { Plus, RefreshCw, Trash2, Download } from 'lucide-vue-next'

const credentialsStore = useCredentialsStore()
const { confirm } = useConfirm()

const {
  credentials,
  stats,
  loading,
  filters,
  selectedCredentials,
  filteredCredentials,
  allTags,
  availableProviders,
  kiroUsage,
  kiroUsageLoading
} = storeToRefs(credentialsStore)

const showAddModal = ref(false)
const refreshing = ref(false)
const deleting = ref(false)

// 初始化加载数据
onMounted(async () => {
  await Promise.all([
    credentialsStore.fetchCredentials(),
    credentialsStore.fetchStats(),
    credentialsStore.fetchKiroUsage()
  ])
})

// 刷新数据
async function handleRefresh() {
  refreshing.value = true
  try {
    await Promise.all([
      credentialsStore.fetchCredentials(),
      credentialsStore.fetchStats(),
      credentialsStore.fetchKiroUsage()
    ])
    toast.success('数据已刷新')
  } catch {
    toast.error('刷新失败')
  } finally {
    refreshing.value = false
  }
}

// 更新筛选条件
function handleUpdateFilters(newFilters: Partial<CredentialFiltersType>) {
  credentialsStore.setFilters(newFilters)
}

// 切换选择
function handleToggleSelection(credential: string) {
  credentialsStore.toggleSelection(credential)
}

// 全选/取消全选
function handleSelectAll(selected: boolean) {
  credentialsStore.selectAll(selected)
}

// 添加凭证
async function handleAddCredentials(credentialsList: string[], credentialType: CredentialType, provider: ProviderName, cacheEnabled?: boolean, cache_ttl_seconds?: number) {
  try {
    const result = await credentialsStore.addCredentials({ credentials: credentialsList, credential_type: credentialType, provider, cache_enabled: cacheEnabled, cache_ttl_seconds: cache_ttl_seconds })
    if (result.success) {
      toast.success(`成功添加 ${result.count || credentialsList.length} 个凭证`)
    } else {
      toast.error(result.message || '添加失败')
    }
  } catch {
    toast.error('添加凭证失败')
  }
}

// 处理 OAuth 成功
async function handleOAuthSuccess(credentialId: string, email?: string) {
  toast.success(`OAuth 授权成功${email ? `: ${email}` : ''}`)
  // 刷新凭证列表和统计
  await Promise.all([
    credentialsStore.fetchCredentials(),
    credentialsStore.fetchStats()
  ])
}

// 删除选中的凭证
async function handleDeleteSelected() {
  if (selectedCredentials.value.length === 0) {
    toast.warning('请先选择要删除的凭证')
    return
  }

  const confirmed = await confirm({
    title: '确认删除',
    message: `确定要删除选中的 ${selectedCredentials.value.length} 个凭证吗？此操作不可撤销。`,
    confirmText: '删除',
    confirmVariant: 'destructive'
  })

  if (!confirmed) return

  deleting.value = true
  try {
    // 按 provider 和类型分组删除
    const groupedCredentials = new Map<string, { credentials: string[], credential_type: CredentialType, provider: ProviderName }>()
    
    filteredCredentials.value
      .filter(c => selectedCredentials.value.includes(c.credential))
      .forEach(c => {
        const key = `${c.provider}:${c.credential_type}`
        if (!groupedCredentials.has(key)) {
          groupedCredentials.set(key, {
            credentials: [],
            credential_type: c.credential_type as CredentialType,
            provider: c.provider
          })
        }
        groupedCredentials.get(key)!.credentials.push(c.credential)
      })

    let deletedCount = 0

    for (const group of groupedCredentials.values()) {
      const result = await credentialsStore.deleteCredentials({
        credentials: group.credentials,
        credential_type: group.credential_type,
        provider: group.provider
      })
      if (result.success) {
        deletedCount += result.count || group.credentials.length
      }
    }

    toast.success(`成功删除 ${deletedCount} 个凭证`)
  } catch {
    toast.error('删除凭证失败')
  } finally {
    deleting.value = false
  }
}

// 统一编辑凭证
async function handleEditCredential(data: { 
  credential: string
  credentialType: string
  provider: string
  newCredential?: string
  tags?: string[]
  note?: string
  account?: string
}) {
  try {
    const result = await credentialsStore.editCredential({
      credential: data.credential,
      credential_type: data.credentialType,
      provider: data.provider,
      new_credential: data.newCredential,
      tags: data.tags,
      note: data.note,
      account: data.account
    })
    if (result.success) {
      toast.success(result.message || '凭证已更新')
    } else {
      toast.error(result.message || '更新凭证失败')
    }
  } catch {
    toast.error('更新凭证失败')
  }
}

// 切换凭证状态（禁用/启用）
async function handleToggleStatus(credential: string, credentialType: string, provider: ProviderName, currentStatus: string) {
  const newStatus = currentStatus === '已禁用' ? 'active' : 'disabled'
  const actionText = currentStatus === '已禁用' ? '启用' : '禁用'
  
  try {
    const result = await credentialsStore.editCredential({
      credential,
      credential_type: credentialType,
      provider,
      status: newStatus
    })
    
    if (result.success) {
      toast.success(`凭证已${actionText}`)
    } else {
      toast.error(result.message || `${actionText}失败`)
    }
  } catch {
    toast.error(`${actionText}失败`)
  }
}

// 切换缓存启用状态（仅 Vertex Gemini）
async function handleToggleCacheStatus(credential: string, credentialType: string, provider: ProviderName, cacheEnabled: boolean, cache_ttl_seconds?: number) {
  const actionText = cacheEnabled ? '启用缓存' : '禁用缓存'
  
  try {
    const result = await credentialsStore.editCredential({
      credential,
      credential_type: credentialType,
      provider,
      cache_enabled: cacheEnabled,
      cache_ttl_seconds: cache_ttl_seconds
    })
    
    if (result.success) {
      toast.success(`已${actionText}`)
    } else {
      toast.error(result.message || `${actionText}失败`)
    }
  } catch {
    toast.error(`${actionText}失败`)
  }
}

// 测试凭证
async function handleTestCredential(credential: string, credentialType: string, provider: ProviderName) {
  try {
    const result = await credentialsStore.testCredential({ credential, credential_type: credentialType, provider })
    if (result.success && result.data?.valid) {
      toast.success(`凭证有效，剩余次数: ${result.data.remaining_queries || 0}`)
      // 刷新列表以更新状态
      await credentialsStore.fetchCredentials()
    } else {
      toast.warning(result.message || '凭证无效或已失效')
      // 失败时也刷新，因为状态可能变成异常
      await credentialsStore.fetchCredentials()
    }
  } catch {
    toast.error('测试凭证失败')
  }
}

// 删除单个凭证
async function handleDeleteCredential(credential: string, credentialType: string) {
  // 找到凭证获取 provider
  const credentialData = credentials.value.find(c => c.credential === credential)
  const provider = credentialData?.provider || 'grok'
  
  try {
    const result = await credentialsStore.deleteCredentials({
      credentials: [credential],
      credential_type: credentialType as CredentialType,
      provider: provider
    })
    if (result.success) {
      toast.success('凭证已删除')
    } else {
      toast.error(result.message || '删除失败')
    }
  } catch {
    toast.error('删除凭证失败')
  }
}

// 刷新 OAuth Token 后刷新列表
async function handleRefreshToken(_credential: string) {
  // Token 刷新成功后，刷新凭证列表以更新状态
  await credentialsStore.fetchCredentials()
}

// 导出选中的凭证
function handleExportSelected() {
  if (selectedCredentials.value.length === 0) {
    toast.warning('请先选择要导出的凭证')
    return
  }

  const selectedData = credentials.value.filter(c => selectedCredentials.value.includes(c.credential))
  const csv = [
    ['凭证', 'Provider', '类型', '状态', '普通调用剩余', '高级调用剩余', '创建时间'].join(','),
    ...selectedData.map(c => [
      `"${c.credential}"`,
      c.provider || 'grok',
      c.credential_type === 'sso' ? 'SSO' : c.credential_type === 'ssoSuper' ? 'SuperSSO' : 'API Key',
      c.status,
      c.remaining_queries === -1 ? '未使用' : c.remaining_queries,
      c.heavy_remaining_queries === -1 ? '未使用' : c.heavy_remaining_queries,
      `"${c.created_time ? new Date(c.created_time * 1000).toLocaleString('zh-CN') : '-'}"`
    ].join(','))
  ].join('\n')

  const blob = new Blob(['\uFEFF' + csv], { type: 'text/csv;charset=utf-8;' })
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = `credentials_${new Date().toISOString().slice(0, 10)}.csv`
  link.style.display = 'none'
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(link.href)
  
  toast.success(`已导出 ${selectedCredentials.value.length} 个凭证`)
}
</script>

<template>
  <div class="min-h-screen bg-background">
    <AppHeader />
    
    <main class="px-6 py-6">
      <div class="flex gap-6">
        <!-- 左侧筛选面板 -->
        <aside class="w-72 flex-shrink-0">
          <CredentialFilters
            :filters="filters"
            :available-tags="allTags"
            :available-providers="availableProviders"
            @update:filters="handleUpdateFilters"
          />
        </aside>

        <!-- 右侧主内容区 -->
        <div class="flex-1 min-w-0 space-y-6">
          <!-- Stats Cards -->
          <CredentialStats
            :normal-stats="stats.normal"
            :super-stats="stats.super"
            :total="stats.total"
            :credentials="filteredCredentials"
            :loading="loading"
            :by-provider="stats.by_provider"
            :kiro-usage="kiroUsage"
            :kiro-usage-loading="kiroUsageLoading"
          />

          <!-- Credential List Card -->
          <div class="rounded-lg border border-border bg-background">
            <!-- Toolbar -->
            <div class="flex items-center justify-end gap-2 p-4 border-b border-border">
              <UiButton
                variant="ghost"
                size="icon"
                :loading="refreshing"
                @click="handleRefresh"
                title="刷新列表"
              >
                <RefreshCw class="h-4 w-4" />
              </UiButton>
              <template v-if="selectedCredentials.length > 0">
                <UiButton
                  variant="ghost"
                  size="icon"
                  @click="handleExportSelected"
                  title="导出选中项"
                >
                  <Download class="h-4 w-4" />
                </UiButton>
                <UiButton
                  variant="ghost"
                  size="icon"
                  :loading="deleting"
                  @click="handleDeleteSelected"
                  title="批量删除"
                  class="hover:bg-destructive/10 hover:text-destructive"
                >
                  <Trash2 class="h-4 w-4" />
                </UiButton>
              </template>
              <UiButton @click="showAddModal = true">
                <Plus class="h-4 w-4 mr-2" />
                新增
              </UiButton>
            </div>

            <!-- Credential Table -->
            <CredentialTable
              :credentials="filteredCredentials"
              :selected-credentials="selectedCredentials"
              :loading="loading"
              :all-tags="allTags"
              @toggle-selection="handleToggleSelection"
              @select-all="handleSelectAll"
              @edit-credential="handleEditCredential"
              @test-credential="handleTestCredential"
              @toggle-status="handleToggleStatus"
              @toggle-cache="handleToggleCacheStatus"
              @delete-credential="handleDeleteCredential"
              @refresh-token="handleRefreshToken"
            />
          </div>

          <!-- Gemini Context Cache Management -->
          <CacheManagement />
        </div>
      </div>

      <!-- Add Credential Modal -->
      <AddCredentialModal
        v-model="showAddModal"
        :initial-provider="filters.provider"
        @submit="handleAddCredentials"
        @oauth-success="handleOAuthSuccess"
      />
    </main>
  </div>
</template>
