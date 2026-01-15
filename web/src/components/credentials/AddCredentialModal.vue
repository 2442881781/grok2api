<script setup lang="ts">
/**
 * AddCredentialModal - 添加凭证弹窗组件
 * Requirements: 3.2, 3.3, 6.3, 12.2 - 实现批量添加凭证功能，支持选择 Provider 和 OAuth
 */
import { ref, computed, watch, onMounted } from 'vue'
import UiModal from '@/components/ui/Modal.vue'
import UiButton from '@/components/ui/Button.vue'
import UiSelect from '@/components/ui/Select.vue'
import GeminiOAuthForm from '@/components/credentials/GeminiOAuthForm.vue'
import ClaudeOAuthForm from '@/components/credentials/ClaudeOAuthForm.vue'
import api from '@/api'
import type { CredentialType, ProviderName } from '@/types'
import type { SelectOption } from '@/components/ui/Select.vue'

const props = defineProps<{
  /** 初始 Provider（从筛选条件同步） */
  initialProvider?: ProviderName | 'all'
}>()

const modelValue = defineModel<boolean>({ default: false })

const emit = defineEmits<{
  submit: [credentials: string[], credentialType: CredentialType, provider: ProviderName, cacheEnabled?: boolean, cache_ttl_seconds?: number]
  oauthSuccess: [credentialId: string, email?: string]
}>()

const provider = ref<ProviderName>('grok')
const credentialType = ref<CredentialType>('sso')
const credentialsText = ref('')
const submitting = ref(false)

// OAuth 配置状态（使用内置凭证，始终可用）
const oauthConfigured = ref(true)
const oauthConfigLoading = ref(false)

// Gemini 凭证输入模式: 'keys', 'oauth' 或 'oauth-web'
const geminiInputMode = ref<'keys' | 'oauth' | 'oauth-web'>('keys')

// Claude 凭证输入模式: 'keys' 或 'oauth' 或 'web'
const claudeInputMode = ref<'keys' | 'oauth' | 'web'>('keys')

// Kiro 凭证
const kiroFilePath = ref('~/.aws/sso/cache/kiro-auth-token.json')  // 凭证文件路径
const kiroAccount = ref('')  // 账号（可选）
const kiroLoading = ref(false)
const kiroError = ref('')
const cacheEnabled = ref(false)
const cacheTtl = ref(3600)

const providerOptions: SelectOption[] = [
  { value: 'grok', label: 'Grok (xAI)' },
  { value: 'openai', label: 'OpenAI' },
  { value: 'claude', label: 'Claude (Anthropic)' },
  { value: 'gemini', label: 'Gemini (Google AI)' },
  { value: 'vertex-gemini', label: 'Vertex AI Gemini (Google Cloud)' },
  { value: 'kiro', label: 'Kiro (AWS)' }
]

// Gemini 输入模式选项（根据 OAuth 配置状态动态生成）
// Requirements: 6.3 - OAuth 配置缺失时隐藏选项
const geminiModeOptions = computed<SelectOption[]>(() => {
  const options: SelectOption[] = [
    { value: 'keys', label: 'API Key' }
  ]
  
  // 只有在 OAuth 已配置时才显示 OAuth 选项
  if (oauthConfigured.value) {
    options.push({ value: 'oauth', label: 'OAuth-cli' })
    options.push({ value: 'oauth-web-b', label: 'OAuth-web 商业版' })
    options.push({ value: 'oauth-web-c', label: 'OAuth-web 消费者版' })
  }

  return options
})

// Claude 输入模式选项
const claudeModeOptions = computed<SelectOption[]>(() => {
  return [
    { value: 'keys', label: 'API Key' },
    { value: 'web', label: 'Web (Session Key)' },
    { value: 'oauth', label: 'OAuth 登录' }
  ]
})

// 凭证类型选项根据 Provider 动态变化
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

// 是否显示 Gemini 模式选择器
const showGeminiModeSelector = computed(() => {
  return provider.value === 'gemini' && !oauthConfigLoading.value
})

// 是否显示 Claude 模式选择器
const showClaudeModeSelector = computed(() => {
  return provider.value === 'claude'
})

// 是否显示 Gemini OAuth 表单
const showGeminiOAuthForm = computed(() => {
  return provider.value === 'gemini' && (
    geminiInputMode.value === 'oauth' || 
    geminiInputMode.value === 'oauth-web-b' || 
    geminiInputMode.value === 'oauth-web-c'
  )
})

// 是否显示 Claude OAuth 表单
const showClaudeOAuthForm = computed(() => {
  return provider.value === 'claude' && claudeInputMode.value === 'oauth'
})

// 是否显示凭证文本输入
const showCredentialsInput = computed(() => {
  if (provider.value === 'gemini') {
    return geminiInputMode.value === 'keys'
  }
  if (provider.value === 'claude') {
    return claudeInputMode.value === 'keys' || claudeInputMode.value === 'web'
  }
  if (provider.value === 'kiro') {
    return false  // Kiro 使用专用 JSON 输入
  }
  return true
})

// 是否显示 Kiro 输入
const showKiroInput = computed(() => {
  return provider.value === 'kiro'
})

// Kiro 可以提交
const canSubmitKiro = computed(() => {
  return kiroFilePath.value.trim().length > 0 && !kiroLoading.value
})

// 当 Provider 变化时，重置凭证类型和输入模式
watch(provider, (newProvider) => {
  if (newProvider === 'grok') {
    credentialType.value = 'sso'
  } else if (newProvider === 'kiro') {
    credentialType.value = 'kiro'
    kiroFilePath.value = '~/.aws/sso/cache/kiro-auth-token.json'
    kiroAccount.value = ''
    kiroError.value = ''
  } else {
    credentialType.value = 'keys'
  }
  
  // 重置 Gemini 输入模式
  if (newProvider === 'gemini') {
    geminiInputMode.value = 'keys'
  }
  
  // 重置 Claude 输入模式
  if (newProvider === 'claude') {
    claudeInputMode.value = 'keys'
  }
})

// 当 Gemini 输入模式变化时，更新凭证类型
watch(geminiInputMode, (newMode) => {
  if (provider.value === 'gemini') {
    if (newMode === 'oauth') {
      credentialType.value = 'oauth'
    } else if (newMode === 'oauth-web-b') {
      credentialType.value = 'oauth-web-b'
    } else if (newMode === 'oauth-web-c') {
      credentialType.value = 'oauth-web-c'
    } else {
      credentialType.value = 'keys'
    }
  }
})

// 当 Claude 输入模式变化时，更新凭证类型
watch(claudeInputMode, (newMode) => {
  if (provider.value === 'claude') {
    if (newMode === 'web') {
      credentialType.value = 'claude-web'
    } else {
      credentialType.value = newMode === 'oauth' ? 'oauth-web' : 'keys'
    }
  }
})

/**
 * 检查 OAuth 配置状态（使用内置凭证，始终可用）
 * Requirements: 6.3
 */
async function checkOAuthConfig() {
  // 使用 Gemini CLI 官方凭证，无需检查配置
  oauthConfigured.value = true
  oauthConfigLoading.value = false
}

/**
 * 处理 OAuth 成功
 */
function handleOAuthSuccess(credentialId: string, email?: string) {
  emit('oauthSuccess', credentialId, email)
  handleClose()
}

/**
 * 处理 OAuth 错误
 */
function handleOAuthError(message: string) {
  // 错误已在 GeminiOAuthForm 中显示，这里可以添加额外处理
  console.error('[OAuth] Error:', message)
}

/**
 * 处理 OAuth 取消
 */
function handleOAuthCancel() {
  // 用户取消授权，可以选择关闭弹窗或保持打开
  console.log('[OAuth] Cancelled by user')
}

// 组件挂载时检查 OAuth 配置
onMounted(() => {
  checkOAuthConfig()
})

// 弹窗打开时，同步筛选条件中的 provider
watch(modelValue, (isOpen) => {
  if (isOpen && props.initialProvider && props.initialProvider !== 'all') {
    provider.value = props.initialProvider
  }
})

const parsedCredentials = computed(() => {
  return credentialsText.value
    .split('\n')
    .map(line => line.trim())
    .filter(line => line.length > 0)
})

const credentialCount = computed(() => parsedCredentials.value.length)

// Kiro JSON 凭证验证
const parsedKiroJson = computed(() => {
  return null  // 不再需要前端解析
})

const canSubmit = computed(() => {
  if (provider.value === 'kiro') {
    return canSubmitKiro.value && !submitting.value
  }
  return credentialCount.value > 0 && !submitting.value
})

// 凭证输入提示文本
const placeholderText = computed(() => {
  if (provider.value === 'grok') {
    return '每行输入一个凭证\n例如:\nsso=xxx\nsso=yyy'
  }
  if (provider.value === 'claude' && claudeInputMode.value === 'web') {
    return '输入 Session Key (Cookie sessionKey的值)\n例如:\nsk-ant-sid01-...'
  }
  return '每行输入一个 API Key\n例如:\nsk-xxx\nsk-yyy'
})

function handleClose() {
  modelValue.value = false
  resetForm()
}

function resetForm() {
  provider.value = 'grok'
  credentialType.value = 'sso'
  credentialsText.value = ''
  submitting.value = false
  geminiInputMode.value = 'keys'
  claudeInputMode.value = 'keys'
  kiroFilePath.value = '~/.aws/sso/cache/kiro-auth-token.json'
  kiroAccount.value = ''
  kiroError.value = ''
  kiroLoading.value = false
  cacheEnabled.value = false
  cacheTtl.value = 3600
}

async function handleSubmit() {
  if (!canSubmit.value) return
  
  submitting.value = true
  try {
    if (provider.value === 'kiro') {
      // Kiro 凭证：传递文件路径和账号给后端
      kiroLoading.value = true
      kiroError.value = ''
      
      try {
        const response = await api.post('/api/credentials/kiro/add', {
          file_path: kiroFilePath.value,
          account: kiroAccount.value.trim() || undefined
        })
        
        if (response.data.success) {
          emit('oauthSuccess', response.data.credential_id || '', response.data.account)
          handleClose()
        } else {
          kiroError.value = response.data.message || '添加失败'
        }
      } catch (err: any) {
        kiroError.value = err.response?.data?.detail?.error || err.message || '添加失败'
      } finally {
        kiroLoading.value = false
      }
    } else {
      emit('submit', parsedCredentials.value, credentialType.value, provider.value, cacheEnabled.value, cacheTtl.value)
      handleClose()
    }
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <UiModal
    v-model="modelValue"
    title="添加凭证"
    description="批量添加凭证，每行一个"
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

      <!-- Gemini Mode Selection (API Key / OAuth) -->
      <!-- Requirements: 3.2, 6.3 -->
      <div v-if="showGeminiModeSelector" class="space-y-2">
        <label class="text-sm font-medium">添加方式</label>
        <UiSelect
          v-model="geminiInputMode"
          :options="geminiModeOptions"
          class="w-full"
        />
      </div>

      <!-- Claude Mode Selection (API Key / OAuth) -->
      <div v-if="showClaudeModeSelector" class="space-y-2">
        <label class="text-sm font-medium">添加方式</label>
        <UiSelect
          v-model="claudeInputMode"
          :options="claudeModeOptions"
          class="w-full"
        />
      </div>

      <!-- Credential Type Selection (for Grok only - has sso/ssoSuper options) -->
      <!-- Claude web mode credential type is set automatically, no need to select -->
      <div v-if="showCredentialsInput && provider === 'grok'" class="space-y-2">
        <label class="text-sm font-medium">凭证类型</label>
        <UiSelect
          v-model="credentialType"
          :options="typeOptions"
          class="w-full"
        />
      </div>

      <!-- OAuth Form (for Gemini OAuth mode) -->
      <!-- Requirements: 1.1, 1.5 -->
      <GeminiOAuthForm
        v-if="showGeminiOAuthForm"
        :mode="geminiInputMode === 'oauth' ? 'cli' : (geminiInputMode === 'oauth-web-b' ? 'web-business' : 'web-consumer')"
        @success="handleOAuthSuccess"
        @error="handleOAuthError"
        @cancel="handleOAuthCancel"
      />

      <!-- OAuth Form (for Claude OAuth mode) -->
      <ClaudeOAuthForm
        v-if="showClaudeOAuthForm"
        @success="handleOAuthSuccess"
        @error="handleOAuthError"
        @cancel="handleOAuthCancel"
      />

      <!-- Kiro 凭证输入 -->
      <div v-if="showKiroInput" class="space-y-4">
        <!-- 账号输入（可选） -->
        <div class="space-y-2">
          <label class="text-sm font-medium">账号 (可选)</label>
          <input
            v-model="kiroAccount"
            type="text"
            class="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
            placeholder="用于标识这个凭证..."
          />
        </div>

        <!-- 凭证文件路径 -->
        <div class="space-y-2">
          <label class="text-sm font-medium">凭证文件路径 <span class="text-destructive">*</span></label>
          <input
            v-model="kiroFilePath"
            type="text"
            class="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 font-mono"
            placeholder="~/.aws/sso/cache/kiro-auth-token.json"
          />
          <p class="text-xs text-muted-foreground">
            默认路径: ~/.aws/sso/cache/kiro-auth-token.json
          </p>
        </div>

        <!-- 错误提示 -->
        <p v-if="kiroError" class="text-xs text-destructive">
          ✗ {{ kiroError }}
        </p>
      </div>

      <!-- Credentials Input (for API Key mode) -->
      <div v-if="showCredentialsInput" class="space-y-2">
        <label class="text-sm font-medium">凭证列表</label>
        <textarea
          v-model="credentialsText"
          class="flex min-h-[200px] w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50 font-mono"
          :placeholder="placeholderText"
        />
        <p class="text-xs text-muted-foreground">
          已识别 <span class="font-medium text-foreground">{{ credentialCount }}</span> 个凭证
        </p>
      </div>

      <!-- Cache Enabled Toggle (Vertex Gemini only) -->
      <div v-if="provider === 'vertex-gemini'" class="space-y-2">
        <label class="text-sm font-medium">Vertex AI 缓存</label>
        <div class="flex items-center gap-4 bg-muted/30 p-3 rounded-md border border-border">
          <label class="flex items-center gap-2 cursor-pointer">
            <input 
              type="checkbox" 
              v-model="cacheEnabled"
              class="h-4 w-4 rounded border-input text-primary focus:ring-ring"
            > 
            <span class="text-sm">启用缓存 (Context Caching)</span>
          </label>
          
          <select 
            v-if="cacheEnabled"
            v-model="cacheTtl"
            class="flex h-8 w-32 items-center justify-between rounded-md border border-input bg-background px-3 py-1 text-sm ring-offset-background placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <option :value="300">5 分钟</option>
            <option :value="3600">1 小时</option>
          </select>
        </div>
      </div>
    </div>

    <template #footer>
      <UiButton variant="outline" @click="handleClose">
        取消
      </UiButton>
      <!-- 只在非 OAuth 模式下显示添加按钮 -->
      <UiButton
        v-if="showCredentialsInput || showKiroInput"
        :disabled="!canSubmit"
        :loading="submitting || kiroLoading"
        @click="handleSubmit"
      >
        添加凭证
      </UiButton>
    </template>
  </UiModal>
</template>
