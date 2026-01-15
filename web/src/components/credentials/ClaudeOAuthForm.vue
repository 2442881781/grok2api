<script setup lang="ts">
/**
 * ClaudeOAuthForm - Claude OAuth 登录表单组件
 * 
 * 使用 Claude OAuth 自动回调流程：
 * 1. 获取授权 URL 并启动本地回调服务器
 * 2. 用户在浏览器中打开 URL 完成授权
 * 3. 授权成功后自动回调到本地服务器
 * 4. 服务器自动交换 Token 并存储凭证
 */
import { ref, computed, onUnmounted } from 'vue'
import UiButton from '@/components/ui/Button.vue'
import api from '@/api'

// 流程步骤
type OAuthStep = 'idle' | 'starting' | 'waiting' | 'success' | 'error'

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
const callbackPort = ref<number | null>(null)

// 步骤描述
const stepDescriptions: Record<OAuthStep, string> = {
  idle: '点击下方按钮开始 Claude OAuth 授权',
  starting: '正在启动授权服务...',
  waiting: '请在浏览器中完成授权',
  success: '授权成功！',
  error: '授权失败'
}

// 是否正在等待授权
const isWaiting = computed(() => step.value === 'waiting')

// 等待请求的 AbortController
let waitAbortController: AbortController | null = null

/**
 * 开始 OAuth 流程
 */
async function startOAuth() {
  step.value = 'starting'
  error.value = null
  authUrl.value = null
  authState.value = null
  callbackPort.value = null

  try {
    // 1. 启动 OAuth 流程（获取 URL + 启动回调服务器）
    const startResponse = await api.post<{
      success: boolean
      auth_url?: string
      state?: string
      callback_port?: number
      callback_url?: string
      message?: string
    }>('/api/oauth/claude/start')

    if (!startResponse.data.success || !startResponse.data.auth_url) {
      throw new Error(startResponse.data.message || '启动 OAuth 失败')
    }

    authUrl.value = startResponse.data.auth_url
    authState.value = startResponse.data.state || null
    callbackPort.value = startResponse.data.callback_port || null
    
    // 2. 打开授权页面
    window.open(authUrl.value, '_blank', 'noopener,noreferrer')
    
    step.value = 'waiting'
    
    // 3. 等待授权完成
    await waitForOAuthCompletion()

  } catch (err: any) {
    const message = err.response?.data?.detail?.message || 
                    err.response?.data?.detail?.error ||
                    err.message || 
                    '启动 OAuth 失败'
    handleError(message)
  }
}

/**
 * 等待 OAuth 完成
 */
async function waitForOAuthCompletion() {
  if (!authState.value || !callbackPort.value) {
    handleError('缺少必要的 OAuth 参数')
    return
  }

  try {
    // 创建 AbortController 用于取消请求
    waitAbortController = new AbortController()
    
    const response = await api.post<{
      success: boolean
      completed: boolean
      credential_id?: string
      email?: string
      message?: string
      error_code?: string
    }>('/api/oauth/claude/wait', {
      state: authState.value,
      callback_port: callbackPort.value,
      timeout: 300  // 5 分钟超时
    }, {
      signal: waitAbortController.signal,
      timeout: 310000  // 比服务端超时稍长
    })

    waitAbortController = null

    if (response.data.success && response.data.completed) {
      step.value = 'success'
      email.value = response.data.email || null
      emit('success', response.data.credential_id || '', response.data.email)
    } else {
      handleError(response.data.message || '授权失败')
    }

  } catch (err: any) {
    waitAbortController = null
    
    // 检查是否是取消请求
    if (err.name === 'CanceledError' || err.code === 'ERR_CANCELED') {
      return
    }
    
    const message = err.response?.data?.detail?.message || 
                    err.response?.data?.detail?.error ||
                    err.message || 
                    '等待授权完成失败'
    handleError(message)
  }
}

/**
 * 取消 OAuth 流程
 */
async function cancelOAuth() {
  // 取消等待请求
  if (waitAbortController) {
    waitAbortController.abort()
    waitAbortController = null
  }

  // 通知后端取消
  if (authState.value && callbackPort.value) {
    try {
      await api.post('/api/oauth/claude/cancel', null, {
        params: {
          state: authState.value,
          callback_port: callbackPort.value
        }
      })
    } catch (err) {
      console.error('取消 OAuth 失败:', err)
    }
  }

  resetState()
  emit('cancel')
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
  callbackPort.value = null
}

/**
 * 重试
 */
function retry() {
  resetState()
}

// 组件卸载时取消等待
onUnmounted(() => {
  if (waitAbortController) {
    waitAbortController.abort()
  }
})
</script>

<template>
  <div class="claude-oauth-form space-y-4">
    <!-- 状态显示 -->
    <div class="text-center py-4">
      <!-- 图标 -->
      <div class="mb-4">
        <!-- Idle / Starting -->
        <div v-if="step === 'idle' || step === 'starting'" class="mx-auto w-16 h-16 rounded-full bg-orange-100 dark:bg-orange-900/30 flex items-center justify-center">
          <svg class="w-8 h-8 text-orange-600 dark:text-orange-400" viewBox="0 0 24 24" fill="currentColor">
            <path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-1 17.93c-3.95-.49-7-3.85-7-7.93 0-.62.08-1.21.21-1.79L9 15v1c0 1.1.9 2 2 2v1.93zm6.9-2.54c-.26-.81-1-1.39-1.9-1.39h-1v-3c0-.55-.45-1-1-1H8v-2h2c.55 0 1-.45 1-1V7h2c1.1 0 2-.9 2-2v-.41c2.93 1.19 5 4.06 5 7.41 0 2.08-.8 3.97-2.1 5.39z"/>
          </svg>
        </div>
        
        <!-- Waiting -->
        <div v-else-if="step === 'waiting'" class="mx-auto w-16 h-16 rounded-full bg-orange-100 dark:bg-orange-900/30 flex items-center justify-center">
          <svg class="w-8 h-8 text-orange-600 dark:text-orange-400 animate-spin" fill="none" viewBox="0 0 24 24">
            <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
            <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
          </svg>
        </div>
        
        <!-- Success -->
        <div v-else-if="step === 'success'" class="mx-auto w-16 h-16 rounded-full bg-green-100 dark:bg-green-900/30 flex items-center justify-center">
          <svg class="w-8 h-8 text-green-600 dark:text-green-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7" />
          </svg>
        </div>
        
        <!-- Error -->
        <div v-else-if="step === 'error'" class="mx-auto w-16 h-16 rounded-full bg-red-100 dark:bg-red-900/30 flex items-center justify-center">
          <svg class="w-8 h-8 text-red-600 dark:text-red-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
          </svg>
        </div>
      </div>
      
      <!-- 状态文字 -->
      <p class="text-sm text-muted-foreground">
        {{ stepDescriptions[step] }}
      </p>
      
      <!-- 错误信息 -->
      <p v-if="error" class="mt-2 text-sm text-red-600 dark:text-red-400">
        {{ error }}
      </p>
      
      <!-- 成功信息 -->
      <p v-if="step === 'success' && email" class="mt-2 text-sm text-green-600 dark:text-green-400">
        已授权账号: {{ email }}
      </p>
    </div>

    <!-- 等待中的提示 -->
    <div v-if="step === 'waiting'" class="space-y-3">
      <div class="rounded-lg border border-orange-200 bg-orange-50 dark:border-orange-800 dark:bg-orange-950/30 p-3">
        <p class="text-sm text-orange-700 dark:text-orange-300">
          已在新窗口打开 Claude 授权页面
        </p>
        <p class="text-sm text-orange-700 dark:text-orange-300 mt-1">
          请在浏览器中完成登录和授权
        </p>
        <p class="text-sm text-orange-700 dark:text-orange-300 mt-1">
          授权完成后将自动返回
        </p>
      </div>

      <!-- 取消按钮 -->
      <UiButton
        variant="outline"
        class="w-full"
        @click="cancelOAuth"
      >
        取消授权
      </UiButton>
    </div>
    
    <!-- 操作按钮 -->
    <div v-if="step === 'idle' || step === 'starting' || step === 'error'" class="flex justify-center gap-2">
      <!-- 开始授权按钮 -->
      <UiButton
        v-if="step === 'idle'"
        class="bg-orange-600 hover:bg-orange-700"
        @click="startOAuth"
      >
        <svg class="w-4 h-4 mr-2" viewBox="0 0 24 24" fill="currentColor">
          <path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-1 17.93c-3.95-.49-7-3.85-7-7.93 0-.62.08-1.21.21-1.79L9 15v1c0 1.1.9 2 2 2v1.93zm6.9-2.54c-.26-.81-1-1.39-1.9-1.39h-1v-3c0-.55-.45-1-1-1H8v-2h2c.55 0 1-.45 1-1V7h2c1.1 0 2-.9 2-2v-.41c2.93 1.19 5 4.06 5 7.41 0 2.08-.8 3.97-2.1 5.39z"/>
        </svg>
        开始 Claude 授权
      </UiButton>
      
      <!-- 加载中按钮 -->
      <UiButton
        v-else-if="step === 'starting'"
        :loading="true"
        disabled
        class="bg-orange-600"
      >
        启动中...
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
  </div>
</template>

<style scoped>
.claude-oauth-form {
  min-height: 200px;
}
</style>
