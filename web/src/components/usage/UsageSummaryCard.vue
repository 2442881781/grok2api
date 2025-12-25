<script setup lang="ts">
/**
 * UsageSummaryCard - 用量汇总卡片组件
 * Requirements: 3.2 - 显示总 prompt_tokens, completion_tokens, total_tokens
 */
import { computed } from 'vue'
import type { UsageSummary } from '@/types'
import { MessageSquareText, MessageSquareReply, Hash, Activity } from 'lucide-vue-next'

export interface UsageSummaryCardProps {
  /** 用量汇总数据 */
  summary: UsageSummary | null
  /** 是否加载中 */
  loading?: boolean
}

const props = withDefaults(defineProps<UsageSummaryCardProps>(), {
  loading: false
})

interface StatItem {
  label: string
  value: number
  icon: typeof MessageSquareText
  colorClass: string
  description: string
}

const statItems = computed<StatItem[]>(() => [
  {
    label: 'Prompt Tokens',
    value: props.summary?.total_prompt_tokens ?? 0,
    icon: MessageSquareText,
    colorClass: 'text-blue-600',
    description: '输入 Token 总数'
  },
  {
    label: 'Completion Tokens',
    value: props.summary?.total_completion_tokens ?? 0,
    icon: MessageSquareReply,
    colorClass: 'text-green-600',
    description: '输出 Token 总数'
  },
  {
    label: 'Total Tokens',
    value: props.summary?.total_tokens ?? 0,
    icon: Hash,
    colorClass: 'text-purple-600',
    description: 'Token 总计'
  },
  {
    label: '请求次数',
    value: props.summary?.total_requests ?? 0,
    icon: Activity,
    colorClass: 'text-orange-600',
    description: 'API 调用总次数'
  }
])

/**
 * 格式化数字显示
 */
function formatNumber(value: number): string {
  if (value >= 1000000) {
    return (value / 1000000).toFixed(2) + 'M'
  }
  if (value >= 1000) {
    return (value / 1000).toFixed(1) + 'K'
  }
  return value.toLocaleString()
}
</script>

<template>
  <div class="grid gap-4 grid-cols-2 md:grid-cols-4">
    <div
      v-for="stat in statItems"
      :key="stat.label"
      class="rounded-lg border border-border bg-background p-4 transition-colors hover:bg-muted/50"
    >
      <div class="flex items-center gap-2 mb-2">
        <component :is="stat.icon" class="h-4 w-4 text-muted-foreground" />
        <p class="text-sm font-medium text-muted-foreground">{{ stat.label }}</p>
      </div>
      <div v-if="loading" class="h-8 w-20 bg-muted animate-pulse rounded" />
      <h3 v-else class="text-2xl font-bold" :class="stat.colorClass">
        {{ formatNumber(stat.value) }}
      </h3>
      <p class="text-xs text-muted-foreground mt-1">{{ stat.description }}</p>
    </div>
  </div>
</template>
