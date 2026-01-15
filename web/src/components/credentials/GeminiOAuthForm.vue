<script setup lang="ts">
/**
 * GeminiOAuthForm - Gemini OAuth 登录表单组件
 *
 * 支持三种模式：
 * - CLI 模式：使用 Gemini CLI 官方 OAuth 流程，用户复制授权码
 * - Web 商业版模式：使用 Cookie 方式，访问 business.gemini.google
 * - Web 消费者版模式：使用 Cookie 方式，访问 gemini.google.com
 *
 * Requirements: 1.1, 1.5
 */
import { ref, computed, watch } from 'vue'
import UiButton from '@/components/ui/Button.vue'
import api from '@/api'
import { autoFetchGeminiCredential } from '@/api/credentials'

// 流程步骤
type OAuthStep = 'idle' | 'getting_url' | 'waiting_code' | 'exchanging' | 'success' | 'error'

// OAuth 模式: cli, web-business, web-consumer
type OAuthMode = 'cli' | 'web-business' | 'web-consumer'

const props = withDefaults(defineProps<{
  /** OAuth 模式: cli (默认), web-business 或 web-consumer */
  mode?: OAuthMode
}>(), {
  mode: 'cli'
})

const emit = defineEmits<{
  success: [credentialId: string, email?: string]
  error: [message: string]
  cancel: []
}>()

// 组件状态
const step = ref<OAuthStep>('idle')
const error = ref<string | null>(null)
const email = ref<string | null>(null)
const authUrl = ref<string | null>(null)
const authState = ref<string | null>(null)
const authCode = ref('')
const copied = ref(false)

// Web 模式专用状态
const cookieInput = ref('')
const accountInput = ref('')


// HAR 智能提取状态
const harInput = ref('')
const harExtractLoading = ref(false)
const harExtractLogs = ref('')
const harExtractError = ref<string | null>(null)
const showHarExtract = ref(true)  // 默认显示 HAR 提取

// 自动获取状态（消费者版专用）
const autoFetchLoading = ref(false)
const autoFetchStatus = ref<string | null>(null)

// 商业版专用状态
const csesidxInput = ref('')
const configIdInput = ref('')

// 模型 ID 配置
const modelIdParser = ref('')
const modelIdFlash = ref('')
const modelIdPro = ref('')
const modelIdThinking = ref('')
const showModelIdConfig = ref(false)

// Cookie 字段映射（与后端保持一致）
const COOKIE_FIELD_MAP: Record<string, string> = {
  '__Secure-1PSID': 'SECURE_1PSID',
  '__Secure-1PSIDTS': 'SECURE_1PSIDTS',
  '__Secure-1PAPISID': 'SAPISID',
  '__Secure-3PSID': 'SECURE_1PSID',
  '__Secure-3PSIDTS': 'SECURE_1PSIDTS',
  '__Secure-3PAPISID': 'SAPISID',
  'SAPISID': 'SAPISID',
  'SID': 'SID',
  'HSID': 'HSID',
  'SSID': 'SSID',
  'APISID': 'APISID',
}

// 解析 Cookie 字符串
const parsedCookieFields = computed(() => {
  const result: Record<string, string> = {}
  const cookie = cookieInput.value.trim()
  if (!cookie) return result

  for (const item of cookie.split(';')) {
    const trimmed = item.trim()
    const eqIndex = trimmed.indexOf('=')
    if (eqIndex > 0) {
      const key = trimmed.substring(0, eqIndex).trim()
      const value = trimmed.substring(eqIndex + 1).trim()
      if (COOKIE_FIELD_MAP[key]) {
        result[COOKIE_FIELD_MAP[key]] = value
      }
    }
  }
  return result
})

// 是否有解析到的字段
const hasParsedFields = computed(() => Object.keys(parsedCookieFields.value).length > 0)

// 解析模型 ID（从 x-goog-ext-525001261-jspb 数组中提取）
const parsedModelId = computed(() => {
  const input = modelIdParser.value.trim()
  if (!input) return null
  
  try {
    // 尝试解析 JSON 数组
    const arr = JSON.parse(input)
    if (Array.isArray(arr) && arr.length > 4 && typeof arr[4] === 'string') {
      return arr[4]
    }
  } catch {
    // 尝试用正则提取 16 位十六进制字符串
    const match = input.match(/["']([a-f0-9]{16})["']/i)
    if (match) {
      return match[1]
    }
  }
  return null
})

// 填入模型 ID
function fillModelId(type: 'flash' | 'pro' | 'thinking') {
  const id = parsedModelId.value
  if (!id) return
  
  if (type === 'flash') modelIdFlash.value = id
  else if (type === 'pro') modelIdPro.value = id
  else if (type === 'thinking') modelIdThinking.value = id
}

// 脱敏显示 Cookie 值
function maskCookieValue(value: string, visibleChars: number = 20): string {
  if (!value) return ''
  if (value.length <= visibleChars * 2) return '*'.repeat(value.length)
  return `${value.substring(0, visibleChars)}...`
}

// 是否是 Web 模式
const isWebMode = computed(() => props.mode === 'web-business' || props.mode === 'web-consumer')

// Web 模式的目标 URL
const webTargetUrl = computed(() => {
  if (props.mode === 'web-business') {
    return 'https://business.gemini.google'
  }
  return 'https://gemini.google.com'
})

// Web 模式的版本名称
const webVersionName = computed(() => {
  if (props.mode === 'web-business') {
    return '商业版'
  }
  return '消费者版'
})

// 步骤描述（根据模式动态变化）
const stepDescriptions = computed(() => {
  if (isWebMode.value) {
    return {
      idle: `请从浏览器复制 ${webVersionName.value} Gemini 网站的 Cookie`,
      getting_url: '准备中...',
      waiting_code: '请输入 Cookie',
      exchanging: '正在验证 Cookie...',
      success: '凭证创建成功！',
      error: '凭证创建失败'
    }
  }
  return {
    idle: '点击下方按钮开始 Google OAuth 授权',
    getting_url: '正在获取授权 URL...',
    waiting_code: '请在浏览器中完成授权，然后复制授权码',
    exchanging: '正在验证授权码...',
    success: '授权成功！',
    error: '授权失败'
  }
})

// 是否可以提交授权码（CLI 模式）
const canSubmitCode = computed(() => {
  return step.value === 'waiting_code' && authCode.value.trim().length > 0
})

// 是否可以提交 Cookie（Web 模式）
// 消费者版：支持 __Secure-1PSID 和 __Secure-3PSID 两种格式
// 商业版：需要 __Secure-C_SES + csesidx + config_id
const canSubmitCookie = computed(() => {
  const cookie = cookieInput.value.trim()
  if (!cookie) return false
  
  if (props.mode === 'web-business') {
    // 商业版需要 __Secure-C_SES 和额外参数
    return cookie.includes('__Secure-C_SES') && 
           csesidxInput.value.trim().length > 0 && 
           configIdInput.value.trim().length > 0
  }
  // 消费者版
  return cookie.includes('__Secure-1PSID') || cookie.includes('__Secure-3PSID')
})

// 当模式变化时重置状态
watch(() => props.mode, () => {
  resetState()
})

/**
 * 获取授权 URL（CLI 模式）
 */
async function getAuthUrl() {
  step.value = 'getting_url'
  error.value = null
  authUrl.value = null
  authState.value = null
  authCode.value = ''

  try {
    const response = await api.post<{
      success: boolean
      auth_url?: string
      state?: string
      message?: string
    }>('/api/oauth/gemini/start')

    if (!response.data.success || !response.data.auth_url) {
      throw new Error(response.data.message || '获取授权 URL 失败')
    }

    authUrl.value = response.data.auth_url
    authState.value = response.data.state || null
    step.value = 'waiting_code'

  } catch (err: any) {
    const message = err.response?.data?.detail?.message || err.message || '获取授权 URL 失败'
    handleError(message)
  }
}

/**
 * 复制授权 URL
 */
async function copyAuthUrl() {
  if (!authUrl.value) return

  try {
    await navigator.clipboard.writeText(authUrl.value)
    copied.value = true
    setTimeout(() => {
      copied.value = false
    }, 2000)
  } catch (err) {
    console.error('复制失败:', err)
  }
}

/**
 * 在新窗口打开授权 URL
 */
function openAuthUrl() {
  if (!authUrl.value) return
  window.open(authUrl.value, '_blank', 'noopener,noreferrer')
}

/**
 * 提交授权码（CLI 模式）
 */
async function submitAuthCode() {
  if (!canSubmitCode.value) return

  step.value = 'exchanging'
  error.value = null

  try {
    const response = await api.post<{
      success: boolean
      credential_id?: string
      email?: string
      message?: string
    }>('/api/oauth/gemini/exchange', {
      code: authCode.value.trim(),
      state: authState.value
    })

    if (!response.data.success) {
      throw new Error(response.data.message || '授权码验证失败')
    }

    step.value = 'success'
    email.value = response.data.email || null
    emit('success', response.data.credential_id || '', response.data.email)

  } catch (err: any) {
    const message = err.response?.data?.detail?.message ||
                    err.response?.data?.detail?.error ||
                    err.message ||
                    '授权码验证失败'
    handleError(message)
  }
}

/**
 * 提交 Cookie（Web 模式）
 */
async function submitCookie() {
  if (!canSubmitCookie.value) return

  step.value = 'exchanging'
  error.value = null

  // 根据模式确定凭证类型
  const credentialType = props.mode === 'web-business' ? 'oauth-web-b' : 'oauth-web-c'

  // 构建模型 ID 对象（只包含非空值）
  const modelIds: Record<string, string> = {}
  if (modelIdFlash.value.trim()) modelIds.flash = modelIdFlash.value.trim()
  if (modelIdPro.value.trim()) modelIds.pro = modelIdPro.value.trim()
  if (modelIdThinking.value.trim()) modelIds.thinking = modelIdThinking.value.trim()

  try {
    const response = await api.post<{
      success: boolean
      credential_id?: string
      email?: string
      models?: string[]
      message?: string
    }>('/api/oauth/gemini/exchange-web', {
      cookie: cookieInput.value.trim(),
      account: accountInput.value.trim() || undefined,
      credential_type: credentialType,
      model_ids: Object.keys(modelIds).length > 0 ? modelIds : undefined,
      // 商业版专用参数
      csesidx: props.mode === 'web-business' ? csesidxInput.value.trim() : undefined,
      config_id: props.mode === 'web-business' ? configIdInput.value.trim() : undefined
    })

    if (!response.data.success) {
      throw new Error(response.data.message || 'Cookie 验证失败')
    }

    step.value = 'success'
    email.value = response.data.email || accountInput.value || null
    emit('success', response.data.credential_id || '', response.data.email)

  } catch (err: any) {
    const message = err.response?.data?.detail?.message ||
                    err.response?.data?.detail?.error ||
                    err.message ||
                    'Cookie 验证失败'
    handleError(message)
  }
}

/**
 * 处理错误
 */
function handleError(message: string) {
  step.value = 'error'
  error.value = message
  emit('error', message)
}

/**
 * 重置状态
 */
function resetState() {
  step.value = 'idle'
  error.value = null
  email.value = null
  authUrl.value = null
  authState.value = null
  authCode.value = ''
  copied.value = false
  cookieInput.value = ''
  accountInput.value = ''
  csesidxInput.value = ''
  configIdInput.value = ''
  modelIdParser.value = ''
  modelIdFlash.value = ''
  modelIdPro.value = ''
  modelIdThinking.value = ''
  showModelIdConfig.value = false
  harInput.value = ''
  harExtractLoading.value = false
  harExtractLogs.value = ''
  harExtractError.value = null
  showHarExtract.value = true
}

/**
 * 重试
 */
function retry() {
  resetState()
}

/**
 * 从 HAR/cURL 提取 Cookie
 */
async function extractFromHar() {
  const content = harInput.value.trim()
  if (!content) {
    harExtractError.value = '请粘贴 HAR 文件或请求内容'
    return
  }

  harExtractLoading.value = true
  harExtractError.value = null
  harExtractLogs.value = ''

  try {
    const response = await api.post<{
      success: boolean
      cookies?: Record<string, string>
      full_cookie_string?: string
      version?: string
      logs: string
      message: string
    }>('/api/oauth/gemini/extract-cookies', {
      content: content
    })

    harExtractLogs.value = response.data.logs || ''

    if (!response.data.success) {
      harExtractError.value = response.data.message || '提取失败'
      return
    }

    // 提取成功，填充 Cookie
    if (response.data.full_cookie_string) {
      cookieInput.value = response.data.full_cookie_string
      showHarExtract.value = false  // 隐藏 HAR 输入，显示 Cookie 输入
    }

  } catch (err: any) {
    harExtractError.value = err.response?.data?.detail?.error || err.message || '提取失败'
  } finally {
    harExtractLoading.value = false
  }
}

/**
 * 切换 HAR 提取显示
 */
function toggleHarExtract() {
  showHarExtract.value = !showHarExtract.value
}

/**
 * 自动获取 Gemini 凭证（消费者版专用）
 * 使用 Playwright 启动浏览器，用户登录后自动提取凭证
 */
async function handleAutoFetch() {
  autoFetchLoading.value = true
  autoFetchStatus.value = '正在启动浏览器，请在弹出的窗口中登录 Google 账号...'
  error.value = null

  try {
    const response = await autoFetchGeminiCredential({
      headless: false,
      timeout: 300,
      auto_save: true,
      account: accountInput.value.trim() || undefined
    })

    if (response.success) {
      step.value = 'success'
      autoFetchStatus.value = null
      email.value = accountInput.value || null
      emit('success', response.data?.credential_id || '', accountInput.value)
    } else {
      autoFetchStatus.value = null

      // 处理特定错误类型
      if (response.data?.error_type === 'playwright_not_installed') {
        handleError('Playwright 未安装，请在服务器上运行: playwright install chromium')
      } else if (response.data?.error_type === 'timeout') {
        handleError('操作超时，请重试')
      } else {
        handleError(response.message || '自动获取失败')
      }
    }
  } catch (err: any) {
    autoFetchStatus.value = null
    const message = err.response?.data?.message || err.message || '自动获取失败'
    handleError(message)
  } finally {
    autoFetchLoading.value = false
  }
}

</script>

<template>
  <div class="gemini-oauth-form space-y-4">
    <!-- 状态显示（紧凑版） -->
    <div class="text-center py-2">
      <!-- 图标 + 状态文字 -->
      <div class="flex items-center justify-center gap-2">
        <!-- Idle / Getting URL -->
        <div v-if="step === 'idle' || step === 'getting_url'" class="w-8 h-8 rounded-full bg-blue-100 dark:bg-blue-900/30 flex items-center justify-center">
          <svg class="w-4 h-4 text-blue-600 dark:text-blue-400" viewBox="0 0 24 24" fill="currentColor">
            <path d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"/>
            <path d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"/>
            <path d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"/>
            <path d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"/>
          </svg>
        </div>

        <!-- Exchanging -->
        <div v-else-if="step === 'exchanging'" class="w-8 h-8 rounded-full bg-blue-100 dark:bg-blue-900/30 flex items-center justify-center">
          <svg class="w-4 h-4 text-blue-600 dark:text-blue-400 animate-spin" fill="none" viewBox="0 0 24 24">
            <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
            <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
          </svg>
        </div>

        <!-- Success -->
        <div v-else-if="step === 'success'" class="w-8 h-8 rounded-full bg-green-100 dark:bg-green-900/30 flex items-center justify-center">
          <svg class="w-4 h-4 text-green-600 dark:text-green-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7" />
          </svg>
        </div>

        <!-- Error -->
        <div v-else-if="step === 'error'" class="w-8 h-8 rounded-full bg-red-100 dark:bg-red-900/30 flex items-center justify-center">
          <svg class="w-4 h-4 text-red-600 dark:text-red-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
          </svg>
        </div>

        <!-- 状态文字 -->
        <p class="text-sm text-muted-foreground">
          {{ stepDescriptions[step] }}
        </p>
      </div>

      <!-- 错误/成功信息 -->
      <p v-if="error" class="mt-1 text-xs text-red-600 dark:text-red-400">{{ error }}</p>
      <p v-if="step === 'success' && email" class="mt-1 text-xs text-green-600 dark:text-green-400">已授权: {{ email }}</p>
    </div>

    <!-- CLI 模式：授权 URL 显示区域 -->
    <div v-if="mode === 'cli' && step === 'waiting_code' && authUrl" class="space-y-3">
      <!-- 提示信息 -->
      <div class="rounded-lg border border-blue-200 bg-blue-50 dark:border-blue-800 dark:bg-blue-950/30 p-3">
        <p class="text-sm text-blue-700 dark:text-blue-300">
          1. 点击下方按钮在浏览器中打开授权页面
        </p>
        <p class="text-sm text-blue-700 dark:text-blue-300 mt-1">
          2. 完成 Google 登录授权
        </p>
        <p class="text-sm text-blue-700 dark:text-blue-300 mt-1">
          3. 复制页面显示的授权码，粘贴到下方输入框
        </p>
      </div>

      <!-- URL 操作按钮 -->
      <div class="flex gap-2">
        <UiButton
          class="flex-1"
          @click="openAuthUrl"
        >
          <svg class="w-4 h-4 mr-2" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14" />
          </svg>
          打开授权页面
        </UiButton>
        <UiButton
          variant="outline"
          @click="copyAuthUrl"
        >
          <svg v-if="!copied" class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z" />
          </svg>
          <svg v-else class="w-4 h-4 text-green-600" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7" />
          </svg>
          {{ copied ? '已复制' : '复制链接' }}
        </UiButton>
      </div>

      <!-- 授权码输入 -->
      <div class="space-y-2">
        <label class="text-sm font-medium">
          授权码 <span class="text-red-500">*</span>
        </label>
        <input
          v-model="authCode"
          type="text"
          placeholder="粘贴授权页面显示的授权码..."
          class="w-full rounded-lg border bg-background px-3 py-2 text-sm font-mono"
          @keyup.enter="submitAuthCode"
        />
      </div>

      <!-- 提交按钮 -->
      <UiButton
        class="w-full"
        :disabled="!canSubmitCode"
        @click="submitAuthCode"
      >
        验证授权码
      </UiButton>
    </div>

    <!-- 自动获取（消费者版专用） -->
    <div v-if="mode === 'web-consumer' && (step === 'idle' || step === 'error') && !autoFetchLoading" class="space-y-3">
      <!-- 自动获取区域 -->
      <div class="rounded-lg border border-green-200 bg-green-50 dark:border-green-800 dark:bg-green-950/30 p-3">
        <p class="text-sm text-green-700 dark:text-green-300 font-medium mb-2">
          🤖 自动获取凭证
        </p>
        <p class="text-xs text-green-600 dark:text-green-400 mb-3">
          点击按钮后会打开浏览器窗口，请在窗口中登录 Google 账号，登录成功后会自动提取凭证。
        </p>

        <!-- 账号输入 -->
        <div class="space-y-1 mb-3">
          <label class="text-sm font-medium text-green-700 dark:text-green-300">账号 <span class="text-muted-foreground text-xs">(可选)</span></label>
          <input
            v-model="accountInput"
            type="text"
            placeholder="用于标识凭证..."
            class="w-full rounded-lg border bg-background px-3 py-1.5 text-sm"
          />
        </div>

        <UiButton
          class="w-full"
          variant="default"
          @click="handleAutoFetch"
        >
          <svg class="w-4 h-4 mr-2" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9.75 17L9 20l-1 1h8l-1-1-.75-3M3 13h18M5 17h14a2 2 0 002-2V5a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
          </svg>
          启动浏览器自动获取
        </UiButton>
      </div>

      <div class="text-center text-xs text-muted-foreground">或者使用下方手动方式</div>
    </div>

    <!-- 自动获取进行中状态 -->
    <div v-if="autoFetchLoading" class="rounded-lg border border-blue-200 bg-blue-50 dark:border-blue-800 dark:bg-blue-950/30 p-4">
      <div class="flex items-center gap-3">
        <svg class="w-5 h-5 text-blue-600 dark:text-blue-400 animate-spin" fill="none" viewBox="0 0 24 24">
          <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
          <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
        </svg>
        <div>
          <p class="text-sm font-medium text-blue-700 dark:text-blue-300">{{ autoFetchStatus }}</p>
          <p class="text-xs text-blue-600 dark:text-blue-400 mt-1">
            请在弹出的浏览器窗口中完成登录，登录后会自动提取凭证
          </p>
        </div>
      </div>
    </div>

    <!-- HAR 智能提取（Web 模式） -->
    <div v-if="isWebMode && (step === 'idle' || step === 'error') && !autoFetchLoading" class="space-y-3">
      <!-- 切换按钮 -->
      <div class="flex items-center justify-between">
        <button
          type="button"
          class="text-sm text-blue-600 dark:text-blue-400 hover:underline flex items-center gap-1"
          @click="toggleHarExtract"
        >
          <svg class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z" />
          </svg>
          {{ showHarExtract ? '切换到手动输入' : '切换到智能提取' }}
        </button>
      </div>

      <!-- HAR 智能提取区域 -->
      <div v-if="showHarExtract" class="space-y-3">
        <div class="rounded-lg border border-blue-200 bg-blue-50 dark:border-blue-800 dark:bg-blue-950/30 p-2 text-xs">
          <p class="text-blue-700 dark:text-blue-300 font-medium mb-1">🔮 智能提取 Cookie</p>
          <p class="text-blue-700 dark:text-blue-300">
            支持格式：HAR 文件、cURL 命令、请求头文本
          </p>
          <p class="text-blue-700 dark:text-blue-300 mt-1">
            获取方法：F12 → Network → 找到任意 Gemini 请求 → 右键 → Copy → Copy as HAR
          </p>
        </div>

        <!-- 账号输入 -->
        <div class="space-y-1">
          <label class="text-sm font-medium">账号 <span class="text-muted-foreground text-xs">(可选)</span></label>
          <input
            v-model="accountInput"
            type="text"
            placeholder="用于标识凭证..."
            class="w-full rounded-lg border bg-background px-3 py-1.5 text-sm"
          />
        </div>

        <!-- HAR 内容输入 -->
        <div class="space-y-1">
          <label class="text-sm font-medium">粘贴 HAR/请求内容</label>
          <textarea
            v-model="harInput"
            placeholder="粘贴 HAR 文件内容、cURL 命令或请求头..."
            class="w-full rounded-lg border bg-background px-3 py-2 text-sm font-mono min-h-[120px] resize-y"
          />
        </div>

        <!-- 提取日志 -->
        <div v-if="harExtractLogs" class="rounded-lg border bg-muted/50 p-2">
          <p class="text-xs font-medium text-muted-foreground mb-1">📊 提取日志</p>
          <pre class="text-xs whitespace-pre-wrap max-h-[150px] overflow-y-auto">{{ harExtractLogs }}</pre>
        </div>

        <!-- 错误信息 -->
        <div v-if="harExtractError" class="text-xs text-red-600 dark:text-red-400">
          ❌ {{ harExtractError }}
        </div>

        <!-- 提取按钮 -->
        <UiButton
          class="w-full"
          :loading="harExtractLoading"
          :disabled="!harInput.trim()"
          @click="extractFromHar"
        >
          📡 自动提取 Cookie
        </UiButton>
      </div>

      <!-- 手动 Cookie 输入区域（当 showHarExtract 为 false 时显示） -->
      <div v-if="!showHarExtract" class="space-y-3">

      <!-- 提示信息（根据版本不同） -->
      <div v-if="mode === 'web-business'" class="rounded-lg border border-amber-200 bg-amber-50 dark:border-amber-800 dark:bg-amber-950/30 p-2 text-xs">
        <p class="text-amber-700 dark:text-amber-300 font-medium mb-1">商业版获取方法：</p>
        <ol class="text-amber-700 dark:text-amber-300 list-decimal list-inside space-y-0.5">
          <li>打开 <a :href="webTargetUrl" target="_blank" class="underline">{{ webTargetUrl }}</a> 并登录</li>
          <li>F12 → Network → 发送一条消息</li>
          <li>找到 <code class="bg-amber-100 dark:bg-amber-900 px-1 rounded">getoxsrf</code> 请求，URL 中有 <code class="bg-amber-100 dark:bg-amber-900 px-1 rounded">csesidx</code></li>
          <li>找到 <code class="bg-amber-100 dark:bg-amber-900 px-1 rounded">widgetStreamAssist</code> 请求，Body 中有 <code class="bg-amber-100 dark:bg-amber-900 px-1 rounded">configId</code></li>
          <li>复制请求头中的 Cookie（需包含 <code class="bg-amber-100 dark:bg-amber-900 px-1 rounded">__Secure-C_SES</code>）</li>
        </ol>
      </div>
      <div v-else class="rounded-lg border border-amber-200 bg-amber-50 dark:border-amber-800 dark:bg-amber-950/30 p-2 text-xs">
        <p class="text-amber-700 dark:text-amber-300">
          <span class="font-medium">获取方法：</span>
          打开 <a :href="webTargetUrl" target="_blank" class="underline">{{ webTargetUrl }}</a> → F12 → Network → 复制请求头中的 Cookie
        </p>
      </div>

      <!-- 账号输入 -->
      <div class="space-y-2">
        <label class="text-sm font-medium">账号 <span class="text-muted-foreground text-xs">(可选)</span></label>
        <input
          v-model="accountInput"
          type="text"
          placeholder="用于标识凭证..."
          class="w-full rounded-lg border bg-background px-3 py-1.5 text-sm"
        />
      </div>

      <!-- 商业版专用：csesidx 和 config_id -->
      <div v-if="mode === 'web-business'" class="grid grid-cols-2 gap-2">
        <div class="space-y-1">
          <label class="text-sm font-medium">
            csesidx <span class="text-red-500">*</span>
          </label>
          <input
            v-model="csesidxInput"
            type="text"
            placeholder="从 getoxsrf URL 获取"
            class="w-full rounded-lg border bg-background px-3 py-1.5 text-sm font-mono"
          />
        </div>
        <div class="space-y-1">
          <label class="text-sm font-medium">
            config_id <span class="text-red-500">*</span>
          </label>
          <input
            v-model="configIdInput"
            type="text"
            placeholder="从请求 Body 获取"
            class="w-full rounded-lg border bg-background px-3 py-1.5 text-sm font-mono"
          />
        </div>
      </div>

      <!-- Cookie 输入 -->
      <div class="space-y-2">
        <label class="text-sm font-medium">
          Cookie <span class="text-red-500">*</span>
        </label>
        <textarea
          v-model="cookieInput"
          :placeholder="mode === 'web-business' ? '粘贴 Cookie（需包含 __Secure-C_SES）' : '粘贴 Cookie（需包含 __Secure-1PSID）'"
          class="w-full rounded-lg border bg-background px-3 py-2 text-sm font-mono min-h-[80px] resize-y"
        />
        
        <!-- 解析结果（简化显示） -->
        <div v-if="mode !== 'web-business' && hasParsedFields" class="text-xs text-green-600 dark:text-green-400">
          ✅ 已解析: {{ Object.keys(parsedCookieFields).join(', ') }}
        </div>
        <div v-else-if="mode === 'web-business' && cookieInput.includes('__Secure-C_SES')" class="text-xs text-green-600 dark:text-green-400">
          ✅ 已检测到 __Secure-C_SES
        </div>
        <p v-else-if="cookieInput && mode === 'web-business' && !cookieInput.includes('__Secure-C_SES')" class="text-xs text-red-500">
          缺少 __Secure-C_SES 字段
        </p>
        <p v-else-if="cookieInput && mode !== 'web-business' && !canSubmitCookie" class="text-xs text-red-500">
          缺少 __Secure-1PSID 字段
        </p>
      </div>

      <!-- 模型 ID 配置（折叠）- 仅消费者版 -->
      <details v-if="mode !== 'web-business'" class="text-sm">
        <summary class="cursor-pointer text-muted-foreground hover:text-foreground">
          高级选项：模型 ID 配置
        </summary>
        <div class="mt-2 space-y-2 pl-2 border-l-2 border-muted">
          <p class="text-xs text-muted-foreground">
            F12 → Network → 切换模型发消息 → 复制 <code class="bg-muted px-1 rounded">x-goog-ext-525001261-jspb</code> 值
          </p>
          <input
            v-model="modelIdParser"
            type="text"
            placeholder='粘贴数组自动提取 ID，如: [1,null,null,null,"56fdd199312815e2",...]'
            class="w-full rounded border bg-background px-2 py-1 text-xs font-mono"
          />
          <div v-if="parsedModelId" class="flex items-center gap-2 text-xs">
            <span class="text-green-600">提取: {{ parsedModelId }}</span>
            <button type="button" class="px-2 py-0.5 bg-muted rounded hover:bg-muted/80" @click="fillModelId('flash')">→Flash</button>
            <button type="button" class="px-2 py-0.5 bg-muted rounded hover:bg-muted/80" @click="fillModelId('pro')">→Pro</button>
            <button type="button" class="px-2 py-0.5 bg-muted rounded hover:bg-muted/80" @click="fillModelId('thinking')">→Think</button>
          </div>
          <div class="grid grid-cols-3 gap-2">
            <input v-model="modelIdFlash" type="text" placeholder="Flash ID" class="rounded border bg-background px-2 py-1 text-xs font-mono" />
            <input v-model="modelIdPro" type="text" placeholder="Pro ID" class="rounded border bg-background px-2 py-1 text-xs font-mono" />
            <input v-model="modelIdThinking" type="text" placeholder="Think ID" class="rounded border bg-background px-2 py-1 text-xs font-mono" />
          </div>
        </div>
      </details>

      <!-- 提交按钮 -->
      <UiButton
        class="w-full"
        :disabled="!canSubmitCookie"
        @click="submitCookie"
      >
        验证并添加凭证
      </UiButton>
      </div>
    </div>

    <!-- Web 模式：正在验证 -->
    <div v-if="isWebMode && step === 'exchanging'" class="text-center py-4">
      <p class="text-sm text-muted-foreground">
        正在验证 Cookie 并获取 Token...
      </p>
    </div>

    <!-- CLI 模式：操作按钮 -->
    <div v-if="mode === 'cli' && (step === 'idle' || step === 'getting_url' || step === 'error')" class="flex justify-center gap-2">
      <!-- 开始授权按钮 -->
      <UiButton
        v-if="step === 'idle'"
        @click="getAuthUrl"
      >
        <svg class="w-4 h-4 mr-2" viewBox="0 0 24 24" fill="currentColor">
          <path d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"/>
          <path d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"/>
          <path d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"/>
          <path d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"/>
        </svg>
        获取授权链接
      </UiButton>

      <!-- 加载中按钮 -->
      <UiButton
        v-else-if="step === 'getting_url'"
        :loading="true"
        disabled
      >
        获取中...
      </UiButton>

      <!-- 重试按钮 -->
      <UiButton
        v-else-if="step === 'error'"
        variant="outline"
        @click="retry"
      >
        重试
      </UiButton>
    </div>

    <!-- Web 模式：重试按钮（错误状态下已在上面显示表单） -->
  </div>
</template>

<style scoped>
.gemini-oauth-form {
  min-height: 200px;
}
</style>
