<script setup lang="ts">
/**
 * CredentialFilters - 凭证筛选组件（侧边栏样式）
 * Requirements: 3.7, 12.1 - 实现类型、状态、标签、Provider 筛选
 */
import { computed } from 'vue'
import type { CredentialFilters, CredentialType, CredentialStatus, ProviderName } from '@/types'

export interface CredentialFiltersProps {
  /** 当前筛选条件 */
  filters: CredentialFilters
  /** 可用标签列表 */
  availableTags: string[]
  /** 可用 Provider 列表 */
  availableProviders?: ProviderName[]
}

const props = withDefaults(defineProps<CredentialFiltersProps>(), {
  availableProviders: () => []
})

const emit = defineEmits<{
  'update:filters': [filters: Partial<CredentialFilters>]
}>()

const typeOptions = [
  { value: 'all', label: '全部类型' },
  { value: 'sso', label: 'SSO' },
  { value: 'ssoSuper', label: 'SuperSSO' },
  { value: 'keys', label: 'API Key' },
  { value: 'oauth', label: 'OAuth' },
  { value: 'oauth-cli', label: 'OAuth CLI' },
  { value: 'oauth-web', label: 'OAuth Web' },
  { value: 'oauth-web-b', label: 'OAuth Web 商业版' },
  { value: 'oauth-web-c', label: 'OAuth Web 消费者版' },
  { value: 'kiro', label: 'Kiro' }
]

const statusOptions = [
  { value: 'all', label: '全部状态' },
  { value: '未使用', label: '未使用' },
  { value: '正常', label: '正常' },
  { value: '限流中', label: '限流中' },
  { value: '失效', label: '失效' },
  { value: '已禁用', label: '已禁用' }
]

// 检查是否有激活的筛选条件
const hasActiveFilters = computed(() => {
  return props.filters.provider !== 'all' ||
    props.filters.type !== 'all' ||
    props.filters.status !== 'all' ||
    props.filters.tag !== ''
})

function getProviderDisplayName(provider: ProviderName): string {
  const displayNames: Record<ProviderName, string> = {
    grok: 'xAI',
    openai: 'OpenAI',
    claude: 'Anthropic',
    gemini: 'Google AI',
    kiro: 'Kiro (AWS)',
    'vertex-gemini': 'Vertex AI'
  }
  return displayNames[provider] || provider
}

function updateFilter(key: keyof CredentialFilters, value: string) {
  emit('update:filters', { [key]: value })
}

function resetFilters() {
  emit('update:filters', {
    provider: 'all',
    type: 'all',
    status: 'all',
    tag: ''
  })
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
    <fieldset v-if="availableProviders.length > 0" class="mb-5">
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

    <!-- 类型筛选 -->
    <fieldset class="mb-5">
      <legend class="text-sm font-medium text-muted-foreground mb-2.5 flex items-center gap-1.5">
        <span class="w-1 h-3 bg-blue-500 rounded-full"></span>
        类型
      </legend>
      <div class="flex flex-wrap gap-2">
        <button
          v-for="option in typeOptions"
          :key="option.value"
          @click="updateFilter('type', option.value)"
          :class="[
            'px-3 py-1.5 text-sm rounded-md border transition-colors',
            filters.type === option.value
              ? 'bg-primary text-primary-foreground border-primary'
              : 'bg-background text-foreground border-border hover:bg-accent'
          ]"
        >
          {{ option.label }}
        </button>
      </div>
    </fieldset>

    <!-- 状态筛选 -->
    <fieldset class="mb-5">
      <legend class="text-sm font-medium text-muted-foreground mb-2.5 flex items-center gap-1.5">
        <span class="w-1 h-3 bg-green-500 rounded-full"></span>
        状态
      </legend>
      <div class="flex flex-wrap gap-2">
        <button
          v-for="option in statusOptions"
          :key="option.value"
          @click="updateFilter('status', option.value)"
          :class="[
            'px-3 py-1.5 text-sm rounded-md border transition-colors',
            filters.status === option.value
              ? 'bg-primary text-primary-foreground border-primary'
              : 'bg-background text-foreground border-border hover:bg-accent'
          ]"
        >
          {{ option.label }}
        </button>
      </div>
    </fieldset>

    <!-- 标签筛选 -->
    <fieldset v-if="availableTags.length > 0">
      <legend class="text-sm font-medium text-muted-foreground mb-2.5 flex items-center gap-1.5">
        <span class="w-1 h-3 bg-orange-500 rounded-full"></span>
        标签
      </legend>
      <div class="flex flex-wrap gap-2">
        <button
          @click="updateFilter('tag', '')"
          :class="[
            'px-3 py-1.5 text-sm rounded-md border transition-colors',
            filters.tag === ''
              ? 'bg-primary text-primary-foreground border-primary'
              : 'bg-background text-foreground border-border hover:bg-accent'
          ]"
        >
          全部标签
        </button>
        <button
          v-for="tag in availableTags"
          :key="tag"
          @click="updateFilter('tag', tag)"
          :class="[
            'px-3 py-1.5 text-sm rounded-md border transition-colors',
            filters.tag === tag
              ? 'bg-primary text-primary-foreground border-primary'
              : 'bg-background text-foreground border-border hover:bg-accent'
          ]"
        >
          {{ tag }}
        </button>
      </div>
    </fieldset>
  </div>
</template>
