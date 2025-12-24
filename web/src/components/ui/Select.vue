<script setup lang="ts">
/**
 * Select - 下拉选择组件
 * Requirements: 6.1 - 保持与现有设计一致的视觉风格 (shadcn/ui style)
 */
import { computed } from 'vue'
import { ChevronDown } from 'lucide-vue-next'

export interface SelectOption {
  /** 选项值 */
  value: string | number
  /** 选项标签 */
  label: string
  /** 是否禁用 */
  disabled?: boolean
}

export interface SelectProps {
  /** 选项列表 */
  options: SelectOption[]
  /** 占位符 */
  placeholder?: string
  /** 是否禁用 */
  disabled?: boolean
  /** 是否必填 */
  required?: boolean
  /** 选择框名称 */
  name?: string
  /** 选择框 ID */
  id?: string
}

const props = withDefaults(defineProps<SelectProps>(), {
  placeholder: '请选择',
  disabled: false,
  required: false
})

const modelValue = defineModel<string | number>({ default: '' })

const emit = defineEmits<{
  change: [value: string | number]
}>()

const selectClasses = computed(() => [
  'flex h-10 w-full items-center justify-between rounded-md border border-input bg-background px-3 py-2 text-sm',
  'ring-offset-background',
  'placeholder:text-muted-foreground',
  'focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2',
  'disabled:cursor-not-allowed disabled:opacity-50',
  'appearance-none cursor-pointer'
])

function handleChange(event: Event) {
  const target = event.target as HTMLSelectElement
  const value = target.value
  emit('change', value)
}
</script>

<template>
  <div class="relative">
    <select
      v-model="modelValue"
      :class="selectClasses"
      :disabled="disabled"
      :required="required"
      :name="name"
      :id="id"
      @change="handleChange"
    >
      <option v-if="placeholder" value="" disabled>{{ placeholder }}</option>
      <option
        v-for="option in options"
        :key="option.value"
        :value="option.value"
        :disabled="option.disabled"
      >
        {{ option.label }}
      </option>
    </select>
    <ChevronDown
      class="absolute right-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground pointer-events-none"
    />
  </div>
</template>
