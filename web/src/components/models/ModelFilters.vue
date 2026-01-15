<script setup lang="ts">
/**
 * ModelFilters - 模型筛选组件（侧边栏样式）
 * 只保留供应商筛选，去掉类型和状态
 */
import { computed } from 'vue'
import type { ModelFilters } from '@/types/model'

export interface ModelFiltersProps {
  /** 当前筛选条件 */
  filters: ModelFilters
  /** 可用 Provider 列表 */
  availableProviders: string[]
}

const props = defineProps<ModelFiltersProps>()

const emit = defineEmits<{
  'update:filters': [filters: Partial<ModelFilters>]
  reset: []
}>()

// Provider 显示名称映射
const providerDisplayNames: Record<string, string> = {
  grok: 'xAI',
  openai: 'OpenAI',
  claude: 'Anthropic',
  gemini: 'Google',
  kiro: 'Kiro (AWS)'
}

function getProviderDisplayName(provider: string): string {
  return providerDisplayNames[provider] || provider
}

// 检查是否有激活的筛选条件
const hasActiveFilters = computed(() => {
  return props.filters.provider !== 'all' || props.filters.search !== ''
})

function updateFilter(key: keyof ModelFilters, value: string) {
  emit('update:filters', { [key]: value })
}

function resetFilters() {
  emit('reset')
}
</script>

<template>
  <div class="sticky top-20 rounded-lg border border-border bg-background p-4">
    <div class="flex items-center justify-between mb-4">
      <h3 class="font-semibold text-foreground">筛选</h3>
      <button
        v-if="hasActiveFilters"
        @click="resetFilters"
        class="text-xs text-muted-foreground hover:text-foreground transition-colors px-2 py-1 rounded hover:bg-accent"
      >
        重置
      </button>
    </div>
    
    <!-- Provider 筛选 -->
    <fieldset v-if="availableProviders.length > 0">
      <legend class="text-sm font-medium text-muted-foreground mb-2.5 flex items-center gap-1.5">
        <span class="w-1 h-3 bg-primary rounded-full"></span>
        供应商
      </legend>
      <div class="flex flex-wrap gap-2">
        <button
          @click="updateFilter('provider', 'all')"
          :class="[
            'px-3 py-1.5 text-sm rounded-md border transition-colors',
            filters.provider === 'all'
              ? 'bg-primary text-primary-foreground border-primary'
              : 'bg-background text-foreground border-border hover:bg-accent'
          ]"
        >
          全部供应商
        </button>
        <button
          v-for="provider in availableProviders"
          :key="provider"
          @click="updateFilter('provider', provider)"
          :class="[
            'px-3 py-1.5 text-sm rounded-md border transition-colors',
            filters.provider === provider
              ? 'bg-primary text-primary-foreground border-primary'
              : 'bg-background text-foreground border-border hover:bg-accent'
          ]"
        >
          {{ getProviderDisplayName(provider) }}
        </button>
      </div>
    </fieldset>
  </div>
</template>
