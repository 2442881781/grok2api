<script setup lang="ts">
/**
 * TokenStats - Token 统计卡片组件
 * Requirements: 3.1, 12.3 - 显示 total, active, unused, limited, expired 统计，按 Provider 显示
 */
import { computed } from 'vue'
import type { TokenStats, Token, ProviderTokenStats } from '@/types'
import { Activity, Clock, AlertTriangle, XCircle, Hash, MessageSquare, Image, Video, Server } from 'lucide-vue-next'

export interface TokenStatsProps {
  /** 普通 Token 统计 */
  normalStats: TokenStats
  /** 高级 Token 统计 */
  superStats: TokenStats
  /** 总数 */
  total: number
  /** Token 列表（用于计算剩余次数） */
  tokens?: Token[]
  /** 是否加载中 */
  loading?: boolean
  /** 按 Provider 分组的统计 */
  byProvider?: ProviderTokenStats[]
}

const props = withDefaults(defineProps<TokenStatsProps>(), {
  loading: false,
  tokens: () => [],
  byProvider: () => []
})

// 计算剩余次数
const remainingStats = computed(() => {
  let normalRemaining = 0
  let heavyRemaining = 0
  
  props.tokens.forEach(token => {
    if (token.remaining_queries > 0) {
      normalRemaining += token.remaining_queries
    }
    if (token.heavy_remaining_queries > 0) {
      heavyRemaining += token.heavy_remaining_queries
    }
  })
  
  const chatTotal = normalRemaining + heavyRemaining
  const imageTotal = Math.floor(chatTotal / 2)
  
  return {
    chat: chatTotal,
    image: imageTotal,
    video: '无法统计'
  }
})

// Provider 显示名称映射
const providerDisplayNames: Record<string, string> = {
  grok: 'Grok',
  openai: 'OpenAI',
  claude: 'Claude',
  gemini: 'Gemini'
}

// Provider 颜色映射
const providerColors: Record<string, string> = {
  grok: 'text-orange-600',
  openai: 'text-emerald-600',
  claude: 'text-amber-600',
  gemini: 'text-blue-600'
}

interface StatItem {
  label: string
  normalValue: number
  superValue: number
  totalValue: number | string
  icon: typeof Activity
  colorClass: string
  showBreakdown?: boolean
}

const statItems = computed<StatItem[]>(() => [
  {
    label: 'Token 总数',
    normalValue: props.normalStats.total,
    superValue: props.superStats.total,
    totalValue: props.total,
    icon: Hash,
    colorClass: 'text-foreground',
    showBreakdown: false
  },
  {
    label: 'Token 正常',
    normalValue: props.normalStats.active,
    superValue: props.superStats.active,
    totalValue: props.normalStats.active + props.superStats.active,
    icon: Activity,
    colorClass: 'text-green-600',
    showBreakdown: false
  },
  {
    label: 'Token 未使用',
    normalValue: props.normalStats.unused,
    superValue: props.superStats.unused,
    totalValue: props.normalStats.unused + props.superStats.unused,
    icon: Clock,
    colorClass: 'text-gray-500',
    showBreakdown: false
  },
  {
    label: 'Token 限流中',
    normalValue: props.normalStats.limited,
    superValue: props.superStats.limited,
    totalValue: props.normalStats.limited + props.superStats.limited,
    icon: AlertTriangle,
    colorClass: 'text-orange-600',
    showBreakdown: false
  },
  {
    label: 'Token 失效',
    normalValue: props.normalStats.expired,
    superValue: props.superStats.expired,
    totalValue: props.normalStats.expired + props.superStats.expired,
    icon: XCircle,
    colorClass: 'text-destructive',
    showBreakdown: false
  },
  {
    label: 'Chat 总剩余',
    normalValue: 0,
    superValue: 0,
    totalValue: remainingStats.value.chat === 0 ? '-' : remainingStats.value.chat.toLocaleString(),
    icon: MessageSquare,
    colorClass: 'text-foreground',
    showBreakdown: false
  },
  {
    label: 'Image 总剩余',
    normalValue: 0,
    superValue: 0,
    totalValue: remainingStats.value.image === 0 ? '-' : remainingStats.value.image.toLocaleString(),
    icon: Image,
    colorClass: 'text-blue-600',
    showBreakdown: false
  },
  {
    label: 'Video 总剩余',
    normalValue: 0,
    superValue: 0,
    totalValue: remainingStats.value.video,
    icon: Video,
    colorClass: 'text-purple-600',
    showBreakdown: false
  }
])
</script>

<template>
  <div class="space-y-4">
    <!-- 主要统计卡片 -->
    <div class="grid gap-4 grid-cols-2 md:grid-cols-4">
      <div
        v-for="stat in statItems"
        :key="stat.label"
        class="rounded-lg border border-border bg-background p-4"
      >
        <p class="text-sm font-medium text-muted-foreground mb-2">{{ stat.label }}</p>
        <div v-if="loading" class="h-7 w-16 bg-muted animate-pulse rounded" />
        <h3 v-else class="text-xl font-bold" :class="stat.colorClass">{{ stat.totalValue }}</h3>
      </div>
    </div>

    <!-- 按 Provider 分组的统计 -->
    <div v-if="byProvider && byProvider.length > 0" class="rounded-lg border border-border bg-background p-4">
      <div class="flex items-center gap-2 mb-4">
        <Server class="h-4 w-4 text-muted-foreground" />
        <h4 class="text-sm font-medium text-muted-foreground">按 Provider 统计</h4>
      </div>
      <div class="grid gap-4 grid-cols-2 md:grid-cols-4">
        <div
          v-for="providerStat in byProvider"
          :key="providerStat.provider"
          class="rounded-lg border border-border bg-muted/30 p-3"
        >
          <div class="flex items-center justify-between mb-2">
            <span 
              class="text-sm font-medium"
              :class="providerColors[providerStat.provider] || 'text-foreground'"
            >
              {{ providerStat.provider_display || providerDisplayNames[providerStat.provider] || providerStat.provider }}
            </span>
            <span class="text-lg font-bold">{{ providerStat.stats.total }}</span>
          </div>
          <div class="flex flex-wrap gap-2 text-xs text-muted-foreground">
            <span v-if="providerStat.stats.active > 0" class="text-green-600">
              正常: {{ providerStat.stats.active }}
            </span>
            <span v-if="providerStat.stats.unused > 0" class="text-gray-500">
              未使用: {{ providerStat.stats.unused }}
            </span>
            <span v-if="providerStat.stats.limited > 0" class="text-orange-600">
              限流: {{ providerStat.stats.limited }}
            </span>
            <span v-if="providerStat.stats.expired > 0" class="text-destructive">
              失效: {{ providerStat.stats.expired }}
            </span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
