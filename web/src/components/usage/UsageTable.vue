<script setup lang="ts">
/**
 * UsageTable - 用量记录表格组件
 * Requirements: 3.3 - 显示分页记录列表
 */
import { computed } from 'vue'
import type { UsageRecord } from '@/types'
import { ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight } from 'lucide-vue-next'

export interface UsageTableProps {
  /** 用量记录列表 */
  records: UsageRecord[]
  /** 是否加载中 */
  loading?: boolean
  /** 总记录数 */
  total: number
  /** 当前页码 */
  page: number
  /** 每页大小 */
  pageSize: number
}

const props = withDefaults(defineProps<UsageTableProps>(), {
  loading: false
})

const emit = defineEmits<{
  'update:page': [page: number]
  'update:pageSize': [pageSize: number]
}>()

/**
 * 总页数
 */
const totalPages = computed(() => {
  return Math.ceil(props.total / props.pageSize) || 1
})

/**
 * 是否可以上一页
 */
const canPrevPage = computed(() => props.page > 1)

/**
 * 是否可以下一页
 */
const canNextPage = computed(() => props.page < totalPages.value)

/**
 * 显示的页码范围
 */
const pageRange = computed(() => {
  const range: number[] = []
  const maxVisible = 5
  let start = Math.max(1, props.page - Math.floor(maxVisible / 2))
  const end = Math.min(totalPages.value, start + maxVisible - 1)
  
  if (end - start + 1 < maxVisible) {
    start = Math.max(1, end - maxVisible + 1)
  }
  
  for (let i = start; i <= end; i++) {
    range.push(i)
  }
  return range
})

/**
 * 格式化时间戳
 */
function formatTimestamp(timestamp: string): string {
  const date = new Date(timestamp)
  return date.toLocaleString('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit'
  })
}

/**
 * 格式化数字
 */
function formatNumber(value: number): string {
  return value.toLocaleString()
}

function goToPage(page: number) {
  if (page >= 1 && page <= totalPages.value) {
    emit('update:page', page)
  }
}

function goToFirstPage() {
  goToPage(1)
}

function goToLastPage() {
  goToPage(totalPages.value)
}

function goToPrevPage() {
  if (canPrevPage.value) {
    goToPage(props.page - 1)
  }
}

function goToNextPage() {
  if (canNextPage.value) {
    goToPage(props.page + 1)
  }
}

function changePageSize(event: Event) {
  const target = event.target as HTMLSelectElement
  emit('update:pageSize', parseInt(target.value, 10))
}
</script>

<template>
  <div class="space-y-4">
    <!-- 表格 -->
    <div class="rounded-lg border border-border overflow-hidden">
      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="bg-muted/50">
            <tr class="border-b border-border">
              <th class="h-10 px-4 text-left align-middle text-sm font-medium text-muted-foreground">时间</th>
              <th class="h-10 px-4 text-left align-middle text-sm font-medium text-muted-foreground">API Key</th>
              <th class="h-10 px-4 text-left align-middle text-sm font-medium text-muted-foreground">模型</th>
              <th class="h-10 px-4 text-right align-middle text-sm font-medium text-muted-foreground">Prompt Tokens</th>
              <th class="h-10 px-4 text-right align-middle text-sm font-medium text-muted-foreground">Completion Tokens</th>
              <th class="h-10 px-4 text-right align-middle text-sm font-medium text-muted-foreground">Total Tokens</th>
              <th class="h-10 px-4 text-left align-middle text-sm font-medium text-muted-foreground">Request ID</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <!-- Loading state -->
            <tr v-if="loading">
              <td colspan="7" class="px-4 py-8 text-center text-muted-foreground">
                <div class="flex items-center justify-center gap-2">
                  <div class="h-4 w-4 animate-spin rounded-full border-2 border-primary border-t-transparent" />
                  <span>加载中...</span>
                </div>
              </td>
            </tr>
            <!-- Empty state -->
            <tr v-else-if="records.length === 0">
              <td colspan="7" class="px-4 py-8 text-center text-muted-foreground">
                暂无用量记录
              </td>
            </tr>
            <!-- Record rows -->
            <tr
              v-else
              v-for="record in records"
              :key="record.id"
              class="transition-colors hover:bg-muted/30"
            >
              <td class="py-3 px-4 align-middle text-xs text-muted-foreground whitespace-nowrap">
                {{ formatTimestamp(record.timestamp) }}
              </td>
              <td class="py-3 px-4 align-middle">
                <span class="inline-flex items-center rounded px-2 py-0.5 text-xs font-medium bg-secondary text-secondary-foreground border border-border">
                  {{ record.api_key_name || '-' }}
                </span>
              </td>
              <td class="py-3 px-4 align-middle">
                <span class="inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium bg-blue-50 text-blue-700 border border-blue-200">
                  {{ record.model }}
                </span>
              </td>
              <td class="py-3 px-4 align-middle text-right tabular-nums text-blue-600 font-medium">
                {{ formatNumber(record.prompt_tokens) }}
              </td>
              <td class="py-3 px-4 align-middle text-right tabular-nums text-green-600 font-medium">
                {{ formatNumber(record.completion_tokens) }}
              </td>
              <td class="py-3 px-4 align-middle text-right tabular-nums text-purple-600 font-medium">
                {{ formatNumber(record.total_tokens) }}
              </td>
              <td class="py-3 px-4 align-middle">
                <span 
                  v-if="record.request_id" 
                  class="font-mono text-xs text-muted-foreground"
                  :title="record.request_id"
                >
                  {{ record.request_id.length > 16 ? record.request_id.slice(0, 16) + '...' : record.request_id }}
                </span>
                <span v-else class="text-xs text-muted-foreground">-</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- 分页控件 -->
    <div class="flex items-center justify-between">
      <div class="flex items-center gap-2 text-sm text-muted-foreground">
        <span>共 {{ total }} 条记录</span>
        <span>·</span>
        <span>每页</span>
        <select
          :value="pageSize"
          class="h-8 rounded-md border border-input bg-background px-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
          @change="changePageSize"
        >
          <option :value="10">10</option>
          <option :value="20">20</option>
          <option :value="50">50</option>
          <option :value="100">100</option>
        </select>
        <span>条</span>
      </div>

      <div class="flex items-center gap-1">
        <!-- 首页 -->
        <button
          :disabled="!canPrevPage"
          class="inline-flex items-center justify-center rounded-md h-8 w-8 text-sm transition-colors hover:bg-accent hover:text-accent-foreground disabled:pointer-events-none disabled:opacity-50"
          title="首页"
          @click="goToFirstPage"
        >
          <ChevronsLeft class="h-4 w-4" />
        </button>
        <!-- 上一页 -->
        <button
          :disabled="!canPrevPage"
          class="inline-flex items-center justify-center rounded-md h-8 w-8 text-sm transition-colors hover:bg-accent hover:text-accent-foreground disabled:pointer-events-none disabled:opacity-50"
          title="上一页"
          @click="goToPrevPage"
        >
          <ChevronLeft class="h-4 w-4" />
        </button>
        <!-- 页码 -->
        <button
          v-for="p in pageRange"
          :key="p"
          :class="[
            'inline-flex items-center justify-center rounded-md h-8 w-8 text-sm transition-colors',
            p === page
              ? 'bg-primary text-primary-foreground'
              : 'hover:bg-accent hover:text-accent-foreground'
          ]"
          @click="goToPage(p)"
        >
          {{ p }}
        </button>
        <!-- 下一页 -->
        <button
          :disabled="!canNextPage"
          class="inline-flex items-center justify-center rounded-md h-8 w-8 text-sm transition-colors hover:bg-accent hover:text-accent-foreground disabled:pointer-events-none disabled:opacity-50"
          title="下一页"
          @click="goToNextPage"
        >
          <ChevronRight class="h-4 w-4" />
        </button>
        <!-- 末页 -->
        <button
          :disabled="!canNextPage"
          class="inline-flex items-center justify-center rounded-md h-8 w-8 text-sm transition-colors hover:bg-accent hover:text-accent-foreground disabled:pointer-events-none disabled:opacity-50"
          title="末页"
          @click="goToLastPage"
        >
          <ChevronsRight class="h-4 w-4" />
        </button>
      </div>
    </div>
  </div>
</template>
