<script setup lang="ts">
/**
 * 登录页面
 * Requirements: 2.2, 2.3, 6.3, 6.6
 */
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { toast } from '@/composables/useToast'
import UiButton from '@/components/ui/Button.vue'
import UiInput from '@/components/ui/Input.vue'

const router = useRouter()
const authStore = useAuthStore()

// Form state
const username = ref('')
const password = ref('')
const loading = ref(false)

// Validation errors
const usernameError = ref('')
const passwordError = ref('')

// Form validation
const isFormValid = computed(() => {
  return username.value.trim() !== '' && password.value !== ''
})

/**
 * 验证表单
 * Requirements: 6.6 - 显示用户友好的错误消息
 */
function validateForm(): boolean {
  let valid = true
  usernameError.value = ''
  passwordError.value = ''

  if (!username.value.trim()) {
    usernameError.value = '请输入用户名'
    valid = false
  }

  if (!password.value) {
    passwordError.value = '请输入密码'
    valid = false
  }

  return valid
}

/**
 * 处理登录
 * Requirements: 2.2 - 提交有效凭证后存储 token 并跳转
 * Requirements: 2.3 - 提交无效凭证后显示错误消息
 */
async function handleLogin() {
  if (!validateForm()) {
    return
  }

  loading.value = true

  try {
    const response = await authStore.login(username.value.trim(), password.value)

    if (response.success) {
      toast.success('登录成功')
      router.push('/tokens')
    } else {
      // Requirements: 2.3 - 显示错误消息
      toast.error(response.message || '登录失败，请检查用户名和密码')
    }
  } catch (error: unknown) {
    // Requirements: 6.6 - 显示用户友好的错误消息
    const errorMessage = error instanceof Error ? error.message : '网络错误，请稍后重试'
    toast.error(errorMessage)
  } finally {
    loading.value = false
  }
}

/**
 * 处理表单提交
 */
function onSubmit(event: Event) {
  event.preventDefault()
  handleLogin()
}
</script>

<template>
  <div class="flex min-h-screen flex-col justify-center py-12 px-4 sm:px-6 lg:px-8 bg-background antialiased">
    <div class="sm:mx-auto sm:w-full sm:max-w-md">
      <!-- Logo / Title -->
      <div class="text-center">
        <h1 class="text-4xl font-bold text-foreground">AiProxy2Api</h1>
        <p class="mt-2 text-sm text-muted-foreground">管理员控制台</p>
      </div>
    </div>

    <div class="mt-8 sm:mx-auto sm:w-full sm:max-w-md">
      <div class="bg-background py-8 px-4 sm:px-10 rounded-lg">
        <form @submit="onSubmit" class="space-y-6">
          <!-- Username Field -->
          <div class="space-y-2">
            <label for="username" class="text-sm font-medium text-foreground">
              账户
            </label>
            <UiInput
              id="username"
              v-model="username"
              type="text"
              placeholder="请输入账户"
              autocomplete="username"
              :disabled="loading"
              data-testid="username-input"
            />
            <p v-if="usernameError" class="text-sm text-destructive" data-testid="username-error">
              {{ usernameError }}
            </p>
          </div>

          <!-- Password Field -->
          <div class="space-y-2">
            <label for="password" class="text-sm font-medium text-foreground">
              密码
            </label>
            <UiInput
              id="password"
              v-model="password"
              type="password"
              placeholder="请输入密码"
              autocomplete="current-password"
              :disabled="loading"
              data-testid="password-input"
            />
            <p v-if="passwordError" class="text-sm text-destructive" data-testid="password-error">
              {{ passwordError }}
            </p>
          </div>

          <!-- Submit Button -->
          <UiButton
            type="submit"
            class="w-full"
            :loading="loading"
            :disabled="!isFormValid || loading"
            data-testid="login-button"
          >
            {{ loading ? '登录中...' : '登录' }}
          </UiButton>
        </form>

        <!-- Footer -->
        <div class="mt-6 text-center text-xs text-muted-foreground">
          <p>Created By Chenyme © 2025</p>
        </div>
      </div>
    </div>
  </div>
</template>
