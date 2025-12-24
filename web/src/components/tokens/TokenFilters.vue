<script setup lang="ts">
/**
 * TokenFilters - Token 筛选组件
 * Requirements: 3.7 - 实现类型、状态、标签筛选
 */
import { computed } from 'vue'
import UiSelect from '@/components/ui/Select.vue'
import type { TokenFilters, TokenType, TokenStatus } from '@/types'
import type { SelectOption } from '@/components/ui/Select.vue'

export interface TokenFiltersProps {
  /** 当前筛选条件 */
  filters: TokenFilters
  /** 可用标签列表 */
  availableTags: string[]
}

const props = defineProps<TokenFiltersProps>()

const emit = defineEmits<{
  'update:filters': [filters: Partial<TokenFilters>]
}>()

const typeOptions: SelectOption[] = [
  { value: 'all', label: '全部类型' },
  { value: 'sso', label: '普通 (sso)' },
  { value: 'ssoSuper', label: '高级 (ssoSuper)' }
]

const statusOptions: SelectOption[] = [
  { value: 'all', label: '全部状态' },
  { value: '未使用', label: '未使用' },
  { value: '正常', label: '正常' },
  { value: '限流中', label: '限流中' },
  { value: '失效', label: '失效' }
]

const tagOptions = computed<SelectOption[]>(() => [
  { value: '', label: '全部标签' },
  ...props.availableTags.map(tag => ({ value: tag, label: tag }))
])

function updateType(value: string | number) {
  emit('update:filters', { type: value as 'all' | TokenType })
}

function updateStatus(value: string | number) {
  emit('update:filters', { status: value as 'all' | TokenStatus })
}

function updateTag(value: string | number) {
  emit('update:filters', { tag: value as string })
}
</script>

<template>
  <div class="flex flex-wrap items-center gap-4">
    <div class="flex items-center gap-2">
      <label class="text-sm font-medium text-muted-foreground whitespace-nowrap">类型:</label>
      <UiSelect
        :model-value="filters.type"
        :options="typeOptions"
        class="w-36"
        @change="updateType"
      />
    </div>

    <div class="flex items-center gap-2">
      <label class="text-sm font-medium text-muted-foreground whitespace-nowrap">状态:</label>
      <UiSelect
        :model-value="filters.status"
        :options="statusOptions"
        class="w-32"
        @change="updateStatus"
      />
    </div>

    <div class="flex items-center gap-2">
      <label class="text-sm font-medium text-muted-foreground whitespace-nowrap">标签:</label>
      <UiSelect
        :model-value="filters.tag"
        :options="tagOptions"
        class="w-36"
        @change="updateTag"
      />
    </div>
  </div>
</template>
