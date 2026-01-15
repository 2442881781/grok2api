<script setup lang="ts">
/**
 * UsageView - 用量统计主视图
 * Requirements: 3.1, 5.3, 5.4, 6.1, 6.2 - 组合汇总卡片、筛选器、图表、表格，实现刷新和清除功能
 */
import { ref, onMounted, computed } from 'vue'
import { useUsageStore } from '@/stores/usage'
import { useConfirm } from '@/composables/useConfirm'
import { toast } from '@/composables/useToast'
import UsageSummaryCard from '@/components/usage/UsageSummaryCard.vue'
import UsageFilters from '@/components/usage/UsageFilters.vue'
import UsageTable from '@/components/usage/UsageTable.vue'
import UsageChart from '@/components/usage/UsageChart.vue'
import AppHeader from '@/components/layout/AppHeader.vue'
import { RefreshCw, Trash2, Clock } from 'lucide-vue-next'

const usageStore = useUsageStore()
const { confirm } = useConfirm()

// 清除数据的日期选择
const clearBeforeDate = ref<string>('')
const showClearModal = ref(false)

/**
 * 格式化最后刷新时间
 */
const lastRefreshText = computed(() => {
  if (!usageStore.lastRefresh) return '从未刷新'
  return usageStore.lastRefresh.toLocaleString('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit'
  })
})

/**
 * 刷新数据
 * Requirements: 6.1
 */
async function handleRefresh() {
  try {
    await usageStore.refresh()
    toast.success('数据已刷新')
  } catch (error) {
    toast.error('刷新失败，请重试')
  }
}

/**
 * 应用筛选
 */
async function handleApplyFilters() {
  try {
    await usageStore.refresh()
  } catch (error) {
    toast.error('筛选失败，请重试')
  }
}

/**
 * 重置筛选
 */
async function handleResetFilters() {
  usageStore.resetFilters()
  try {
    await usageStore.refresh()
  } catch (error) {
    toast.error('重置失败，请重试')
  }
}

/**
 * 打开清除数据对话框
 * Requirements: 5.3
 */
function openClearModal() {
  clearBeforeDate.value = ''
  showClearModal.value = true
}

/**
 * 关闭清除数据对话框
 */
function closeClearModal() {
  showClearModal.value = false
  clearBeforeDate.value = ''
}

/**
 * 确认清除数据
 * Requirements: 5.3, 5.4
 */
async function handleClearData() {
  const confirmed = await confirm({
    title: '确认清除数据',
    message: clearBeforeDate.value
      ? `确定要清除 ${clearBeforeDate.value} 之前的所有用量记录吗？此操作不可撤销。`
      : '确定要清除所有用量记录吗？此操作不可撤销。',
    confirmText: '清除',
    cancelText: '取消',
    confirmVariant: 'destructive'
  })

  if (!confirmed) return

  try {
    const deletedCount = await usageStore.clearRecords(clearBeforeDate.value || undefined)
    toast.success(`已清除 ${deletedCount} 条记录`)
    closeClearModal()
  } catch (error) {
    toast.error('清除失败，请重试')
  }
}

/**
 * 页码变化
 */
async function handlePageChange(page: number) {
  usageStore.setPage(page)
  try {
    await usageStore.fetchRecords()
  } catch (error) {
    toast.error('加载失败，请重试')
  }
}

/**
 * 每页大小变化
 */
async function handlePageSizeChange(pageSize: number) {
  usageStore.setPageSize(pageSize)
  try {
    await usageStore.fetchRecords()
  } catch (error) {
    toast.error('加载失败，请重试')
  }
}

/**
 * 初始化加载数据
 */
onMounted(async () => {
  if (!usageStore.summary) {
    try {
      await usageStore.refresh()
    } catch (error) {
      toast.error('加载用量数据失败')
    }
  }
})
</script>

<template>
  <div class="min-h-screen bg-background">
    <AppHeader />
    
    <main class="mx-auto max-w-7xl px-6 py-6">
      <div class="space-y-6">
        <!-- 页面标题和操作按钮 -->
        <div class="flex items-center justify-between">
          <div>
            <h2 class="text-xl font-semibold">用量统计</h2>
            <p class="text-sm text-muted-foreground mt-1 flex items-center gap-1">
              <Clock class="h-3.5 w-3.5" />
              最后刷新: {{ lastRefreshText }}
            </p>
          </div>
          <div class="flex items-center gap-2">
            <button
              :disabled="usageStore.loading"
              class="inline-flex items-center justify-center gap-1.5 rounded-md border border-input bg-background px-4 h-9 text-sm font-medium ring-offset-background transition-colors hover:bg-accent hover:text-accent-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50"
              @click="handleRefresh"
            >
              <RefreshCw :class="['h-4 w-4', usageStore.loading && 'animate-spin']" />
              刷新
            </button>
            <button
              :disabled="usageStore.loading"
              class="inline-flex items-center justify-center gap-1.5 rounded-md bg-destructive px-4 h-9 text-sm font-medium text-destructive-foreground ring-offset-background transition-colors hover:bg-destructive/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50"
              @click="openClearModal"
            >
              <Trash2 class="h-4 w-4" />
              清除数据
            </button>
          </div>
        </div>

        <!-- 汇总卡片 -->
        <UsageSummaryCard
          :summary="usageStore.summary"
          :loading="usageStore.loading"
        />

        <!-- 筛选器 -->
        <div class="rounded-lg border border-border bg-background p-4">
          <UsageFilters
            v-model="usageStore.filters"
            :models="usageStore.availableModels"
            :providers="usageStore.availableProviders"
            :disabled="usageStore.loading"
            @apply="handleApplyFilters"
            @reset="handleResetFilters"
          />
        </div>

        <!-- 图表 -->
        <UsageChart
          :daily-data="usageStore.dailyUsageData"
          :hourly-data="usageStore.hourlyUsageData"
          :model-data="usageStore.modelUsageData"
          :loading="usageStore.loading"
        />

        <!-- 记录表格 -->
        <div>
          <h3 class="text-lg font-medium mb-4">用量记录</h3>
          <UsageTable
            :records="usageStore.records"
            :loading="usageStore.loading"
            :total="usageStore.total"
            :page="usageStore.pagination.page"
            :page-size="usageStore.pagination.pageSize"
            @update:page="handlePageChange"
            @update:page-size="handlePageSizeChange"
          />
        </div>
      </div>
    </main>

    <!-- 清除数据模态框 -->
    <Teleport to="body">
      <div
        v-if="showClearModal"
        class="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4"
        @click.self="closeClearModal"
      >
        <div class="bg-background rounded-lg border border-border w-full max-w-md shadow-xl">
          <div class="flex items-center justify-between p-5 border-b border-border">
            <h3 class="text-lg font-semibold">清除用量数据</h3>
            <button 
              @click="closeClearModal" 
              class="text-muted-foreground hover:text-foreground transition-colors"
            >
              <svg class="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
              </svg>
            </button>
          </div>
          <div class="p-5 space-y-4">
            <p class="text-sm text-muted-foreground">
              选择一个日期来清除该日期之前的所有记录，或留空以清除所有记录。
            </p>
            <div class="space-y-2">
              <label class="text-sm font-medium">清除此日期之前的记录（可选）</label>
              <input
                v-model="clearBeforeDate"
                type="date"
                :max="new Date().toISOString().split('T')[0]"
                class="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
              />
            </div>
          </div>
          <div class="flex justify-end gap-2 p-5 border-t border-border">
            <button
              class="inline-flex items-center justify-center rounded-md border border-input bg-background px-4 h-9 text-sm font-medium ring-offset-background transition-colors hover:bg-accent hover:text-accent-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
              @click="closeClearModal"
            >
              取消
            </button>
            <button
              class="inline-flex items-center justify-center rounded-md bg-destructive px-4 h-9 text-sm font-medium text-destructive-foreground ring-offset-background transition-colors hover:bg-destructive/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
              @click="handleClearData"
            >
              确认清除
            </button>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>
