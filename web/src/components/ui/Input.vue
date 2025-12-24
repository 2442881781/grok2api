<script setup lang="ts">
/**
 * Input - 输入框组件
 * Requirements: 6.1 - 保持与现有设计一致的视觉风格 (shadcn/ui style)
 */
import { computed } from 'vue'

export interface InputProps {
  /** 输入框类型 */
  type?: 'text' | 'password' | 'email' | 'number' | 'tel' | 'url' | 'search'
  /** 占位符 */
  placeholder?: string
  /** 是否禁用 */
  disabled?: boolean
  /** 是否只读 */
  readonly?: boolean
  /** 是否必填 */
  required?: boolean
  /** 输入框名称 */
  name?: string
  /** 输入框 ID */
  id?: string
  /** 自动完成 */
  autocomplete?: string
  /** 最大长度 */
  maxlength?: number
  /** 最小长度 */
  minlength?: number
}

const props = withDefaults(defineProps<InputProps>(), {
  type: 'text',
  disabled: false,
  readonly: false,
  required: false
})

const modelValue = defineModel<string | number>({ default: '' })

const emit = defineEmits<{
  focus: [event: FocusEvent]
  blur: [event: FocusEvent]
  input: [event: Event]
}>()

const inputClasses = computed(() => [
  'flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm',
  'ring-offset-background',
  'file:border-0 file:bg-transparent file:text-sm file:font-medium',
  'placeholder:text-muted-foreground',
  'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2',
  'disabled:cursor-not-allowed disabled:opacity-50'
])

function handleFocus(event: FocusEvent) {
  emit('focus', event)
}

function handleBlur(event: FocusEvent) {
  emit('blur', event)
}

function handleInput(event: Event) {
  emit('input', event)
}
</script>

<template>
  <input
    v-model="modelValue"
    :type="type"
    :class="inputClasses"
    :placeholder="placeholder"
    :disabled="disabled"
    :readonly="readonly"
    :required="required"
    :name="name"
    :id="id"
    :autocomplete="autocomplete"
    :maxlength="maxlength"
    :minlength="minlength"
    @focus="handleFocus"
    @blur="handleBlur"
    @input="handleInput"
  />
</template>
