<script setup lang="ts">
/**
 * TokensView - 凭证管理页面
 * Requirements: 3.1, 3.2, 3.4, 3.8, 3.9, 12.1, 12.2, 12.3 - 整合统计、筛选、表格、弹窗组件
 */
import { ref, onMounted } from 'vue'
import { storeToRefs } from 'pinia'
import { useTokensStore } from '@/stores/tokens'
import { useConfirm } from '@/composables/useConfirm'
import { toast } from '@/composables/useToast'
import AppHeader from '@/components/layout/AppHeader.vue'
import TokenStats from '@/components/tokens/TokenStats.vue'
import TokenFilters from '@/components/tokens/TokenFilters.vue'
import TokenTable from '@/components/tokens/TokenTable.vue'
import AddTokenModal from '@/components/tokens/AddTokenModal.vue'
import UiButton from '@/components/ui/Button.vue'
import type { TokenType, TokenFilters as TokenFiltersType, ProviderName } from '@/types'
import { Plus, RefreshCw, Trash2, Download } from 'lucide-vue-next'

const tokensStore = useTokensStore()
const { confirm } = useConfirm()

const {
  tokens,
  stats,
  loading,
  filters,
  selectedTokens,
  filteredTokens,
  allTags,
  availableProviders
} = storeToRefs(tokensStore)

const showAddModal = ref(false)
const refreshing = ref(false)
const deleting = ref(false)

// 初始化加载数据
onMounted(async () => {
  await Promise.all([
    tokensStore.fetchTokens(),
    tokensStore.fetchStats()
  ])
})

// 刷新数据
async function handleRefresh() {
  refreshing.value = true
  try {
    await Promise.all([
      tokensStore.fetchTokens(),
      tokensStore.fetchStats()
    ])
    toast.success('数据已刷新')
  } catch {
    toast.error('刷新失败')
  } finally {
    refreshing.value = false
  }
}

// 更新筛选条件
function handleUpdateFilters(newFilters: Partial<TokenFiltersType>) {
  tokensStore.setFilters(newFilters)
}

// 切换选择
function handleToggleSelection(token: string) {
  tokensStore.toggleSelection(token)
}

// 全选/取消全选
function handleSelectAll(selected: boolean) {
  tokensStore.selectAll(selected)
}

// 添加 Token
async function handleAddTokens(tokens: string[], tokenType: TokenType, provider: ProviderName) {
  try {
    const result = await tokensStore.addTokens({ tokens, token_type: tokenType, provider })
    if (result.success) {
      toast.success(`成功添加 ${result.count || tokens.length} 个 Token`)
    } else {
      toast.error(result.message || '添加失败')
    }
  } catch {
    toast.error('添加 Token 失败')
  }
}

// 删除选中的 Token
async function handleDeleteSelected() {
  if (selectedTokens.value.length === 0) {
    toast.warning('请先选择要删除的 Token')
    return
  }

  const confirmed = await confirm({
    title: '确认删除',
    message: `确定要删除选中的 ${selectedTokens.value.length} 个 Token 吗？此操作不可撤销。`,
    confirmText: '删除',
    confirmVariant: 'destructive'
  })

  if (!confirmed) return

  deleting.value = true
  try {
    // 按类型分组删除
    const ssoTokens = filteredTokens.value
      .filter(t => selectedTokens.value.includes(t.token) && t.token_type === 'sso')
      .map(t => t.token)
    const ssoSuperTokens = filteredTokens.value
      .filter(t => selectedTokens.value.includes(t.token) && t.token_type === 'ssoSuper')
      .map(t => t.token)

    let deletedCount = 0

    if (ssoTokens.length > 0) {
      const result = await tokensStore.deleteTokens({ tokens: ssoTokens, token_type: 'sso' })
      if (result.success) {
        deletedCount += result.count || ssoTokens.length
      }
    }

    if (ssoSuperTokens.length > 0) {
      const result = await tokensStore.deleteTokens({ tokens: ssoSuperTokens, token_type: 'ssoSuper' })
      if (result.success) {
        deletedCount += result.count || ssoSuperTokens.length
      }
    }

    toast.success(`成功删除 ${deletedCount} 个 Token`)
  } catch {
    toast.error('删除 Token 失败')
  } finally {
    deleting.value = false
  }
}

// 更新标签
async function handleUpdateTags(token: string, tokenType: string, tags: string[]) {
  try {
    const result = await tokensStore.updateTags({ token, token_type: tokenType, tags })
    if (result.success) {
      toast.success('标签已更新')
    } else {
      toast.error(result.message || '更新标签失败')
    }
  } catch {
    toast.error('更新标签失败')
  }
}

// 更新备注
async function handleUpdateNote(token: string, tokenType: string, note: string) {
  try {
    const result = await tokensStore.updateNote({ token, token_type: tokenType, note })
    if (result.success) {
      toast.success('备注已更新')
    } else {
      toast.error(result.message || '更新备注失败')
    }
  } catch {
    toast.error('更新备注失败')
  }
}

// 更新 Token 值
async function handleUpdateToken(oldToken: string, newToken: string, tokenType: string) {
  try {
    const result = await tokensStore.updateTokenValue({ old_token: oldToken, new_token: newToken, token_type: tokenType })
    if (result.success) {
      toast.success('Token 已更新')
    } else {
      toast.error(result.message || '更新 Token 失败')
    }
  } catch {
    toast.error('更新 Token 失败')
  }
}

// 测试 Token
async function handleTestToken(token: string, tokenType: string) {
  try {
    const result = await tokensStore.testToken({ token, token_type: tokenType })
    if (result.success && result.data?.valid) {
      toast.success(`Token 有效，剩余次数: ${result.data.remaining_queries || 0}`)
      // 刷新列表以更新状态
      await tokensStore.fetchTokens()
    } else {
      toast.warning(result.message || 'Token 无效或已失效')
      // 失败时也刷新，因为状态可能变成异常
      await tokensStore.fetchTokens()
    }
  } catch {
    toast.error('测试 Token 失败')
  }
}

// 删除单个 Token
async function handleDeleteToken(token: string, tokenType: string) {
  try {
    const result = await tokensStore.deleteTokens({ tokens: [token], token_type: tokenType as TokenType })
    if (result.success) {
      toast.success('Token 已删除')
    } else {
      toast.error(result.message || '删除失败')
    }
  } catch {
    toast.error('删除 Token 失败')
  }
}

// 导出选中的 Token
function handleExportSelected() {
  if (selectedTokens.value.length === 0) {
    toast.warning('请先选择要导出的 Token')
    return
  }

  const selectedData = tokens.value.filter(t => selectedTokens.value.includes(t.token))
  const csv = [
    ['Token', 'Provider', '类型', '状态', '普通调用剩余', '高级调用剩余', '创建时间'].join(','),
    ...selectedData.map(t => [
      `"${t.token}"`,
      t.provider || 'grok',
      t.token_type === 'sso' ? 'SSO' : t.token_type === 'ssoSuper' ? 'SuperSSO' : 'API Key',
      t.status,
      t.remaining_queries === -1 ? '未使用' : t.remaining_queries,
      t.heavy_remaining_queries === -1 ? '未使用' : t.heavy_remaining_queries,
      `"${t.created_time ? new Date(t.created_time * 1000).toLocaleString('zh-CN') : '-'}"`
    ].join(','))
  ].join('\n')

  const blob = new Blob(['\uFEFF' + csv], { type: 'text/csv;charset=utf-8;' })
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = `tokens_${new Date().toISOString().slice(0, 10)}.csv`
  link.style.display = 'none'
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(link.href)
  
  toast.success(`已导出 ${selectedTokens.value.length} 个 Token`)
}
</script>

<template>
  <div class="min-h-screen bg-background">
    <AppHeader />
    
    <main class="px-6 py-6">
      <div class="flex gap-6">
        <!-- 左侧筛选面板 -->
        <aside class="w-72 flex-shrink-0">
          <TokenFilters
            :filters="filters"
            :available-tags="allTags"
            :available-providers="availableProviders"
            @update:filters="handleUpdateFilters"
          />
        </aside>

        <!-- 右侧主内容区 -->
        <div class="flex-1 min-w-0 space-y-6">
          <!-- Stats Cards -->
          <TokenStats
            :normal-stats="stats.normal"
            :super-stats="stats.super"
            :total="stats.total"
            :tokens="tokens"
            :loading="loading"
            :by-provider="stats.by_provider"
          />

          <!-- Token List Card -->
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
              <template v-if="selectedTokens.length > 0">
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

            <!-- Token Table -->
            <TokenTable
              :tokens="filteredTokens"
              :selected-tokens="selectedTokens"
              :loading="loading"
              :all-tags="allTags"
              @toggle-selection="handleToggleSelection"
              @select-all="handleSelectAll"
              @update-tags="handleUpdateTags"
              @update-note="handleUpdateNote"
              @update-token="handleUpdateToken"
              @test-token="handleTestToken"
              @delete-token="handleDeleteToken"
            />
          </div>
        </div>
      </div>

      <!-- Add Token Modal -->
      <AddTokenModal
        v-model="showAddModal"
        @submit="handleAddTokens"
      />
    </main>
  </div>
</template>
