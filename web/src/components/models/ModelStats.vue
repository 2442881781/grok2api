<script setup lang="ts">
/**
 * ModelStats - 模型统计卡片组件
 */
import type { ProviderInfo } from '@/types/model'
import { Layers, Server, Cpu, Zap } from 'lucide-vue-next'

interface Stats {
  total: number
  byProvider: Record<string, number>
  byCapability: Record<string, number>
}

defineProps<{
  stats: Stats
  providers: ProviderInfo[]
  loading?: boolean
}>()

// 能力显示名称映射
const capabilityNames: Record<string, string> = {
  chat: '对话',
  vision: '视觉',
  image_generation: '图片生成',
  video_generation: '视频生成',
  reasoning: '推理',
  streaming: '流式'
}

// Provider 颜色映射
const providerColors: Record<string, string> = {
  grok: 'text-orange-600',
  openai: 'text-emerald-600',
  claude: 'text-amber-600',
  gemini: 'text-blue-600'
}
</script>

<template>
  <div class="grid gap-4 grid-cols-2 md:grid-cols-4">
    <!-- 模型总数 -->
    <div class="rounded-lg border border-border bg-background p-4">
      <div class="flex items-center gap-2 mb-2">
        <Layers class="h-4 w-4 text-muted-foreground" />
        <p class="text-sm font-medium text-muted-foreground">模型总数</p>
      </div>
      <div v-if="loading" class="h-7 w-16 bg-muted animate-pulse rounded" />
      <h3 v-else class="text-2xl font-bold">{{ stats.total }}</h3>
    </div>

    <!-- Provider 数量 -->
    <div class="rounded-lg border border-border bg-background p-4">
      <div class="flex items-center gap-2 mb-2">
        <Server class="h-4 w-4 text-muted-foreground" />
        <p class="text-sm font-medium text-muted-foreground">Provider 数量</p>
      </div>
      <div v-if="loading" class="h-7 w-16 bg-muted animate-pulse rounded" />
      <h3 v-else class="text-2xl font-bold">{{ Object.keys(stats.byProvider).length }}</h3>
    </div>

    <!-- 对话模型 -->
    <div class="rounded-lg border border-border bg-background p-4">
      <div class="flex items-center gap-2 mb-2">
        <Cpu class="h-4 w-4 text-muted-foreground" />
        <p class="text-sm font-medium text-muted-foreground">对话模型</p>
      </div>
      <div v-if="loading" class="h-7 w-16 bg-muted animate-pulse rounded" />
      <h3 v-else class="text-2xl font-bold text-blue-600">{{ stats.byCapability['chat'] || 0 }}</h3>
    </div>

    <!-- 视觉模型 -->
    <div class="rounded-lg border border-border bg-background p-4">
      <div class="flex items-center gap-2 mb-2">
        <Zap class="h-4 w-4 text-muted-foreground" />
        <p class="text-sm font-medium text-muted-foreground">视觉模型</p>
      </div>
      <div v-if="loading" class="h-7 w-16 bg-muted animate-pulse rounded" />
      <h3 v-else class="text-2xl font-bold text-purple-600">{{ stats.byCapability['vision'] || 0 }}</h3>
    </div>
  </div>

  <!-- Provider 分布 -->
  <div v-if="Object.keys(stats.byProvider).length > 0" class="rounded-lg border border-border bg-background p-4 mt-4">
    <div class="flex items-center gap-2 mb-4">
      <Server class="h-4 w-4 text-muted-foreground" />
      <h4 class="text-sm font-medium text-muted-foreground">按 Provider 分布</h4>
    </div>
    <div class="grid gap-3 grid-cols-2 md:grid-cols-4">
      <div
        v-for="(count, provider) in stats.byProvider"
        :key="provider"
        class="flex items-center justify-between p-3 rounded-lg bg-muted/30 border border-border"
      >
        <span 
          class="text-sm font-medium capitalize"
          :class="providerColors[provider as string] || 'text-foreground'"
        >
          {{ provider }}
        </span>
        <span class="text-lg font-bold">{{ count }}</span>
      </div>
    </div>
  </div>
</template>
