<script setup lang="ts">
/**
 * ModelTable - 模型列表表格组件
 */
import type { ModelInfo } from '@/types/model'
import { useToast } from '@/composables/useToast'
import { Copy, Check, ChevronDown, ChevronRight } from 'lucide-vue-next'
import { ref } from 'vue'

defineProps<{
  models: ModelInfo[]
  modelsByProvider: Record<string, ModelInfo[]>
  loading?: boolean
}>()

const { showToast } = useToast()
const copiedId = ref<string | null>(null)
const expandedProviders = ref<Set<string>>(new Set())

// 能力显示名称和颜色映射
const capabilityConfig: Record<string, { name: string; color: string }> = {
  chat: { name: '对话', color: 'bg-blue-100 text-blue-700' },
  vision: { name: '视觉', color: 'bg-purple-100 text-purple-700' },
  image_generation: { name: '图片', color: 'bg-green-100 text-green-700' },
  video_generation: { name: '视频', color: 'bg-pink-100 text-pink-700' },
  reasoning: { name: '推理', color: 'bg-orange-100 text-orange-700' },
  streaming: { name: '流式', color: 'bg-gray-100 text-gray-700' }
}

// Provider 颜色映射
const providerColors: Record<string, string> = {
  grok: 'border-l-orange-500',
  openai: 'border-l-emerald-500',
  claude: 'border-l-amber-500',
  gemini: 'border-l-blue-500',
  kiro: 'border-l-violet-500'
}

async function copyModelId(id: string) {
  try {
    await navigator.clipboard.writeText(id)
    copiedId.value = id
    showToast('已复制模型 ID', 'success')
    setTimeout(() => {
      copiedId.value = null
    }, 2000)
  } catch {
    showToast('复制失败', 'error')
  }
}

function toggleProvider(provider: string) {
  if (expandedProviders.value.has(provider)) {
    expandedProviders.value.delete(provider)
  } else {
    expandedProviders.value.add(provider)
  }
}

function isExpanded(provider: string) {
  return expandedProviders.value.has(provider)
}

function formatNumber(num: number): string {
  if (num >= 1000000) {
    return (num / 1000000).toFixed(1) + 'M'
  }
  if (num >= 1000) {
    return (num / 1000).toFixed(0) + 'K'
  }
  return num.toString()
}
</script>

<template>
  <div class="rounded-lg border border-border bg-background overflow-hidden">
    <!-- 加载状态 -->
    <div v-if="loading" class="p-8 text-center">
      <div class="inline-block h-8 w-8 animate-spin rounded-full border-4 border-solid border-primary border-r-transparent"></div>
      <p class="mt-2 text-sm text-muted-foreground">加载中...</p>
    </div>

    <!-- 空状态 -->
    <div v-else-if="models.length === 0" class="p-8 text-center">
      <p class="text-muted-foreground">没有找到模型</p>
    </div>

    <!-- 模型列表（按 Provider 分组） -->
    <div v-else class="divide-y divide-border">
      <div
        v-for="(providerModels, provider) in modelsByProvider"
        :key="provider"
        class="border-l-4"
        :class="providerColors[provider as string] || 'border-l-gray-500'"
      >
        <!-- Provider 标题 -->
        <button
          @click="toggleProvider(provider as string)"
          class="w-full flex items-center justify-between px-4 py-3 bg-muted/30 hover:bg-muted/50 transition-colors"
        >
          <div class="flex items-center gap-2">
            <component
              :is="isExpanded(provider as string) ? ChevronDown : ChevronRight"
              class="h-4 w-4 text-muted-foreground"
            />
            <span class="font-medium capitalize">{{ provider }}</span>
            <span class="text-sm text-muted-foreground">({{ providerModels.length }} 个模型)</span>
          </div>
        </button>

        <!-- 模型列表 -->
        <div v-show="isExpanded(provider as string)" class="divide-y divide-border">
          <div
            v-for="model in providerModels"
            :key="model.id"
            class="px-4 py-3 hover:bg-muted/20 transition-colors"
          >
            <div class="flex items-start justify-between gap-4">
              <!-- 模型信息 -->
              <div class="flex-1 min-w-0">
                <div class="flex items-center gap-2">
                  <span class="font-medium text-foreground">{{ model.name }}</span>
                  <span v-if="model.is_default" class="px-1.5 py-0.5 text-xs bg-primary/10 text-primary rounded">
                    默认
                  </span>
                </div>
                <div class="flex items-center gap-2 mt-1">
                  <code class="text-xs text-muted-foreground bg-muted px-1.5 py-0.5 rounded font-mono">
                    {{ model.id }}
                  </code>
                  <button
                    @click="copyModelId(model.id)"
                    class="p-1 hover:bg-muted rounded transition-colors"
                    title="复制模型 ID"
                  >
                    <component
                      :is="copiedId === model.id ? Check : Copy"
                      class="h-3 w-3"
                      :class="copiedId === model.id ? 'text-green-600' : 'text-muted-foreground'"
                    />
                  </button>
                </div>
                <!-- 能力标签 -->
                <div class="flex flex-wrap gap-1 mt-2">
                  <span
                    v-for="cap in model.capabilities"
                    :key="cap"
                    class="px-1.5 py-0.5 text-xs rounded"
                    :class="capabilityConfig[cap]?.color || 'bg-gray-100 text-gray-700'"
                  >
                    {{ capabilityConfig[cap]?.name || cap }}
                  </span>
                </div>
              </div>

              <!-- 模型参数 -->
              <div class="flex gap-4 text-sm text-muted-foreground shrink-0">
                <div class="text-right">
                  <div class="text-xs text-muted-foreground">Max Tokens</div>
                  <div class="font-medium text-foreground">{{ formatNumber(model.max_tokens) }}</div>
                </div>
                <div class="text-right">
                  <div class="text-xs text-muted-foreground">Context</div>
                  <div class="font-medium text-foreground">{{ formatNumber(model.context_window) }}</div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
