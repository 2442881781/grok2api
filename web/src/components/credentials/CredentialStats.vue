<script setup lang="ts">
/**
 * CredentialStats - 凭证统计卡片组件
 * Requirements: 3.1, 5.4, 12.3 - 显示 total, active, unused, limited, expired 统计，按 Provider 显示，分别显示 OAuth 和 API Key 凭证数量
 */
import { computed, onMounted } from 'vue'
import type { CredentialStats, Credential, ProviderCredentialStats } from '@/types'
import type { KiroUsageItem } from '@/api/credentials'
import { Activity, Clock, AlertTriangle, XCircle, Hash, MessageSquare, Image, Video, Server, Key, UserCheck, Zap } from 'lucide-vue-next'

export interface CredentialStatsProps {
  /** 普通凭证统计 */
  normalStats: CredentialStats
  /** 高级凭证统计 */
  superStats: CredentialStats
  /** 总数 */
  total: number
  /** 凭证列表（用于计算剩余次数） */
  credentials?: Credential[]
  /** 是否加载中 */
  loading?: boolean
  /** 按 Provider 分组的统计 */
  byProvider?: ProviderCredentialStats[]
  /** Kiro 用量信息 */
  kiroUsage?: {
    credentials: KiroUsageItem[]
    total_usage_limit: number
    total_current_usage: number
    total_balance: number
  }
  /** Kiro 用量加载中 */
  kiroUsageLoading?: boolean
}

const props = withDefaults(defineProps<CredentialStatsProps>(), {
  loading: false,
  credentials: () => [],
  byProvider: () => [],
  kiroUsage: () => ({
    credentials: [],
    total_usage_limit: 0,
    total_current_usage: 0,
    total_balance: 0
  }),
  kiroUsageLoading: false
})

// 计算剩余次数
const remainingStats = computed(() => {
  let normalRemaining = 0
  let heavyRemaining = 0
  
  props.credentials.forEach(credential => {
    if (credential.remaining_queries > 0) {
      normalRemaining += credential.remaining_queries
    }
    if (credential.heavy_remaining_queries > 0) {
      heavyRemaining += credential.heavy_remaining_queries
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

/**
 * 按凭证类型统计数量
 * Property 12: Stats Count By Type - 正确统计 OAuth 和 API Key 凭证数量
 * Requirements: 5.4
 */
const credentialTypeStats = computed(() => {
  let oauthCount = 0
  let apiKeyCount = 0
  
  props.credentials.forEach(credential => {
    if (credential.credential_type === 'oauth') {
      oauthCount++
    } else if (credential.credential_type === 'keys') {
      apiKeyCount++
    }
  })
  
  return {
    oauth: oauthCount,
    apiKey: apiKeyCount
  }
})

// Provider 显示名称映射
const providerDisplayNames: Record<string, string> = {
  grok: 'Grok',
  openai: 'OpenAI',
  claude: 'Claude',
  gemini: 'Gemini',
  kiro: 'Kiro'
}

// Provider 颜色映射
const providerColors: Record<string, string> = {
  grok: 'text-orange-600',
  openai: 'text-emerald-600',
  claude: 'text-amber-600',
  gemini: 'text-blue-600',
  kiro: 'text-violet-600'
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
    label: '凭证总数',
    normalValue: props.normalStats.total,
    superValue: props.superStats.total,
    totalValue: props.total,
    icon: Hash,
    colorClass: 'text-foreground',
    showBreakdown: false
  },
  {
    label: 'OAuth 凭证',
    normalValue: 0,
    superValue: 0,
    totalValue: credentialTypeStats.value.oauth,
    icon: UserCheck,
    colorClass: 'text-blue-600',
    showBreakdown: false
  },
  {
    label: 'API Key 凭证',
    normalValue: 0,
    superValue: 0,
    totalValue: credentialTypeStats.value.apiKey,
    icon: Key,
    colorClass: 'text-purple-600',
    showBreakdown: false
  },
  {
    label: '凭证正常',
    normalValue: props.normalStats.active,
    superValue: props.superStats.active,
    totalValue: props.normalStats.active + props.superStats.active,
    icon: Activity,
    colorClass: 'text-green-600',
    showBreakdown: false
  },
  {
    label: '凭证未使用',
    normalValue: props.normalStats.unused,
    superValue: props.superStats.unused,
    totalValue: props.normalStats.unused + props.superStats.unused,
    icon: Clock,
    colorClass: 'text-gray-500',
    showBreakdown: false
  },
  {
    label: '凭证限流中',
    normalValue: props.normalStats.limited,
    superValue: props.superStats.limited,
    totalValue: props.normalStats.limited + props.superStats.limited,
    icon: AlertTriangle,
    colorClass: 'text-orange-600',
    showBreakdown: false
  },
  {
    label: '凭证失效',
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
    totalValue: remainingStats.value.chat.toLocaleString(),
    icon: MessageSquare,
    colorClass: 'text-foreground',
    showBreakdown: false
  },
  {
    label: 'Image 总剩余',
    normalValue: 0,
    superValue: 0,
    totalValue: remainingStats.value.image.toLocaleString(),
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

    <!-- Kiro 用量统计 -->
    <div v-if="kiroUsage && kiroUsage.credentials.length > 0" class="rounded-lg border border-border bg-background p-4">
      <div class="flex items-center gap-2 mb-4">
        <Zap class="h-4 w-4 text-violet-600" />
        <h4 class="text-sm font-medium text-muted-foreground">Kiro 用量统计</h4>
      </div>
      
      <!-- 总计 -->
      <div class="grid gap-4 grid-cols-3 mb-4">
        <div class="rounded-lg border border-border bg-muted/30 p-3">
          <p class="text-xs text-muted-foreground mb-1">总额度</p>
          <p class="text-lg font-bold text-foreground">{{ kiroUsage.total_usage_limit.toFixed(0) }}</p>
        </div>
        <div class="rounded-lg border border-border bg-muted/30 p-3">
          <p class="text-xs text-muted-foreground mb-1">已使用</p>
          <p class="text-lg font-bold text-orange-600">{{ kiroUsage.total_current_usage.toFixed(0) }}</p>
        </div>
        <div class="rounded-lg border border-border bg-muted/30 p-3">
          <p class="text-xs text-muted-foreground mb-1">剩余</p>
          <p class="text-lg font-bold" :class="kiroUsage.total_balance < kiroUsage.total_usage_limit * 0.2 ? 'text-destructive' : 'text-green-600'">
            {{ kiroUsage.total_balance.toFixed(0) }}
          </p>
        </div>
      </div>
      
      <!-- 各账号详情 -->
      <div class="space-y-2">
        <div
          v-for="item in kiroUsage.credentials"
          :key="item.account"
          class="flex items-center justify-between p-2 rounded border border-border bg-muted/20"
        >
          <div class="flex items-center gap-2">
            <span class="text-sm font-medium">{{ item.account || '未知账号' }}</span>
            <span v-if="item.subscription_title" class="text-xs text-muted-foreground px-1.5 py-0.5 bg-muted rounded">
              {{ item.subscription_title }}
            </span>
          </div>
          <div class="flex items-center gap-4 text-sm">
            <span class="text-muted-foreground">
              {{ item.current_usage.toFixed(0) }} / {{ item.usage_limit.toFixed(0) }}
            </span>
            <span 
              class="font-medium"
              :class="item.is_low_balance ? 'text-destructive' : 'text-green-600'"
            >
              剩余: {{ item.balance.toFixed(0) }}
            </span>
          </div>
        </div>
      </div>
      
      <!-- 加载状态 -->
      <div v-if="kiroUsageLoading" class="flex items-center justify-center py-4">
        <div class="animate-spin h-5 w-5 border-2 border-violet-600 border-t-transparent rounded-full"></div>
        <span class="ml-2 text-sm text-muted-foreground">加载中...</span>
      </div>
    </div>
  </div>
</template>
