<script setup lang="ts">
/**
 * UsageFilters - 用量筛选器组件
 * Requirements: 3.4, 3.5 - 实现日期范围选择和模型下拉筛选
 */
import { computed } from 'vue'
import UiSelect from '@/components/ui/Select.vue'
import type { UsageFilters, ProviderName } from '@/types'
import type { SelectOption } from '@/components/ui/Select.vue'
import { Calendar, Filter, RotateCcw, Server } from 'lucide-vue-next'

/** 供应商显示名称映射（与凭证管理保持一致） */
const PROVIDER_DISPLAY_NAMES: Record<ProviderName, string> = {
  grok: 'xAI',
  openai: 'OpenAI',
  claude: 'Anthropic',
  gemini: 'Google AI',
  kiro: 'Kiro (AWS)',
  'vertex-gemini': 'Vertex AI'
}

export interface UsageFiltersProps {
  /** 当前筛选条件 */
  modelValue: UsageFilters
  /** 可用模型列表 */
  models: string[]
  /** 可用供应商列表 */
  providers: ProviderName[]
  /** 是否禁用 */
  disabled?: boolean
}

const props = withDefaults(defineProps<UsageFiltersProps>(), {
  disabled: false,
  models: () => [],
  providers: () => []
})

const emit = defineEmits<{
  'update:modelValue': [filters: UsageFilters]
  'apply': []
  'reset': []
}>()

const providerOptions = computed<SelectOption[]>(() => [
  { value: '', label: '全部供应商' },
  ...props.providers.map(provider => ({
    value: provider,
    label: PROVIDER_DISPLAY_NAMES[provider] || provider
  }))
])

const modelOptions = computed<SelectOption[]>(() => [
  { value: '', label: '全部模型' },
  ...props.models.map(model => ({
    value: model,
    label: model
  }))
])

function updateStartDate(event: Event) {
  const target = event.target as HTMLInputElement
  emit('update:modelValue', {
    ...props.modelValue,
    startDate: target.value || null
  })
}

function updateEndDate(event: Event) {
  const target = event.target as HTMLInputElement
  emit('update:modelValue', {
    ...props.modelValue,
    endDate: target.value || null
  })
}

function updateProvider(value: string | number) {
  emit('update:modelValue', {
    ...props.modelValue,
    provider: (value as ProviderName) || null
  })
}

function updateModel(value: string | number) {
  emit('update:modelValue', {
    ...props.modelValue,
    model: (value as string) || null
  })
}

function handleApply() {
  emit('apply')
}

function handleReset() {
  emit('update:modelValue', {
    startDate: null,
    endDate: null,
    model: null,
    provider: null
  })
  emit('reset')
}

/**
 * 获取今天的日期字符串 (YYYY-MM-DD)
 */
function getTodayString(): string {
  const today = new Date().toISOString().split('T')[0]
  return today ?? ''
}
</script>

<template>
  <div class="flex flex-wrap items-end gap-4">
    <!-- 开始日期 -->
    <div class="flex flex-col gap-1.5">
      <label class="text-sm font-medium text-muted-foreground flex items-center gap-1">
        <Calendar class="h-3.5 w-3.5" />
        开始日期
      </label>
      <input
        type="date"
        :value="modelValue.startDate || ''"
        :max="modelValue.endDate || getTodayString()"
        :disabled="disabled"
        class="flex h-10 w-40 rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
        @input="updateStartDate"
      />
    </div>

    <!-- 结束日期 -->
    <div class="flex flex-col gap-1.5">
      <label class="text-sm font-medium text-muted-foreground flex items-center gap-1">
        <Calendar class="h-3.5 w-3.5" />
        结束日期
      </label>
      <input
        type="date"
        :value="modelValue.endDate || ''"
        :min="modelValue.startDate || ''"
        :max="getTodayString()"
        :disabled="disabled"
        class="flex h-10 w-40 rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
        @input="updateEndDate"
      />
    </div>

    <!-- 供应商筛选 -->
    <div class="flex flex-col gap-1.5">
      <label class="text-sm font-medium text-muted-foreground flex items-center gap-1">
        <Server class="h-3.5 w-3.5" />
        供应商
      </label>
      <UiSelect
        :model-value="modelValue.provider || ''"
        :options="providerOptions"
        :disabled="disabled"
        class="w-36"
        placeholder="选择供应商"
        @change="updateProvider"
      />
    </div>

    <!-- 模型筛选 -->
    <div class="flex flex-col gap-1.5">
      <label class="text-sm font-medium text-muted-foreground flex items-center gap-1">
        <Filter class="h-3.5 w-3.5" />
        模型
      </label>
      <UiSelect
        :model-value="modelValue.model || ''"
        :options="modelOptions"
        :disabled="disabled"
        class="w-44"
        placeholder="选择模型"
        @change="updateModel"
      />
    </div>

    <!-- 操作按钮 -->
    <div class="flex items-center gap-2">
      <button
        type="button"
        :disabled="disabled"
        class="inline-flex items-center justify-center gap-1.5 rounded-md bg-primary px-4 h-10 text-sm font-medium text-primary-foreground ring-offset-background transition-colors hover:bg-primary/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50"
        @click="handleApply"
      >
        <Filter class="h-4 w-4" />
        应用筛选
      </button>
      <button
        type="button"
        :disabled="disabled"
        class="inline-flex items-center justify-center gap-1.5 rounded-md border border-input bg-background px-4 h-10 text-sm font-medium ring-offset-background transition-colors hover:bg-accent hover:text-accent-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50"
        @click="handleReset"
      >
        <RotateCcw class="h-4 w-4" />
        重置
      </button>
    </div>
  </div>
</template>
