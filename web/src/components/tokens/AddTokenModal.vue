<script setup lang="ts">
/**
 * AddTokenModal - 添加 Token 弹窗组件
 * Requirements: 3.3, 12.2 - 实现批量添加 Token 功能，支持选择 Provider
 */
import { ref, computed, watch } from 'vue'
import UiModal from '@/components/ui/Modal.vue'
import UiButton from '@/components/ui/Button.vue'
import UiSelect from '@/components/ui/Select.vue'
import type { TokenType, ProviderName } from '@/types'
import type { SelectOption } from '@/components/ui/Select.vue'

const modelValue = defineModel<boolean>({ default: false })

const emit = defineEmits<{
  submit: [tokens: string[], tokenType: TokenType, provider: ProviderName]
}>()

const provider = ref<ProviderName>('grok')
const tokenType = ref<TokenType>('sso')
const tokensText = ref('')
const submitting = ref(false)

const providerOptions: SelectOption[] = [
  { value: 'grok', label: 'Grok (xAI)' },
  { value: 'openai', label: 'OpenAI' },
  { value: 'claude', label: 'Claude (Anthropic)' },
  { value: 'gemini', label: 'Gemini (Google)' }
]

// Token 类型选项根据 Provider 动态变化
const typeOptions = computed<SelectOption[]>(() => {
  if (provider.value === 'grok') {
    return [
      { value: 'sso', label: '普通 (sso)' },
      { value: 'ssoSuper', label: '高级 (ssoSuper)' }
    ]
  }
  // 其他 Provider 使用 API Key
  return [
    { value: 'keys', label: 'API Key' }
  ]
})

// 当 Provider 变化时，重置 Token 类型
watch(provider, (newProvider) => {
  if (newProvider === 'grok') {
    tokenType.value = 'sso'
  } else {
    tokenType.value = 'keys'
  }
})

const parsedTokens = computed(() => {
  return tokensText.value
    .split('\n')
    .map(line => line.trim())
    .filter(line => line.length > 0)
})

const tokenCount = computed(() => parsedTokens.value.length)

const canSubmit = computed(() => tokenCount.value > 0 && !submitting.value)

// Token 输入提示文本
const placeholderText = computed(() => {
  if (provider.value === 'grok') {
    return '每行输入一个 Token\n例如:\nsso=xxx\nsso=yyy'
  }
  return '每行输入一个 API Key\n例如:\nsk-xxx\nsk-yyy'
})

function handleClose() {
  modelValue.value = false
  resetForm()
}

function resetForm() {
  provider.value = 'grok'
  tokenType.value = 'sso'
  tokensText.value = ''
  submitting.value = false
}

async function handleSubmit() {
  if (!canSubmit.value) return
  
  submitting.value = true
  try {
    emit('submit', parsedTokens.value, tokenType.value, provider.value)
    handleClose()
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <UiModal
    v-model="modelValue"
    title="添加 Token"
    description="批量添加 Token，每行一个"
    width="lg"
    @close="handleClose"
  >
    <div class="space-y-4">
      <!-- Provider Selection -->
      <div class="space-y-2">
        <label class="text-sm font-medium">Provider</label>
        <UiSelect
          v-model="provider"
          :options="providerOptions"
          class="w-full"
        />
      </div>

      <!-- Token Type Selection -->
      <div class="space-y-2">
        <label class="text-sm font-medium">Token 类型</label>
        <UiSelect
          v-model="tokenType"
          :options="typeOptions"
          class="w-full"
        />
      </div>

      <!-- Tokens Input -->
      <div class="space-y-2">
        <label class="text-sm font-medium">Token 列表</label>
        <textarea
          v-model="tokensText"
          class="flex min-h-[200px] w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50 font-mono"
          :placeholder="placeholderText"
        />
        <p class="text-xs text-muted-foreground">
          已识别 <span class="font-medium text-foreground">{{ tokenCount }}</span> 个 Token
        </p>
      </div>
    </div>

    <template #footer>
      <UiButton variant="outline" @click="handleClose">
        取消
      </UiButton>
      <UiButton
        :disabled="!canSubmit"
        :loading="submitting"
        @click="handleSubmit"
      >
        添加 {{ tokenCount > 0 ? `(${tokenCount})` : '' }}
      </UiButton>
    </template>
  </UiModal>
</template>
