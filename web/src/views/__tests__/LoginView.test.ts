/**
 * LoginView Unit Tests
 * Requirements: 2.2, 2.3
 * - 测试表单验证
 * - 测试登录成功/失败流程
 */

import { describe, it, expect, beforeEach, vi, afterEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createRouter, createWebHistory } from 'vue-router'
import LoginView from '@/views/LoginView.vue'
import { useAuthStore } from '@/stores/auth'

// Mock the toast composable
vi.mock('@/composables/useToast', () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    warning: vi.fn(),
    info: vi.fn()
  },
  useToast: () => ({
    success: vi.fn(),
    error: vi.fn(),
    warning: vi.fn(),
    info: vi.fn()
  })
}))

// Create a mock router
const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', name: 'login', component: { template: '<div>Login</div>' } },
    { path: '/credentials', name: 'credentials', component: { template: '<div>Credentials</div>' } }
  ]
})

describe('LoginView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
    vi.clearAllMocks()
  })

  afterEach(() => {
    localStorage.clear()
  })

  /**
   * Helper to mount LoginView with required plugins
   */
  function mountLoginView() {
    return mount(LoginView, {
      global: {
        plugins: [router],
        stubs: {
          // Don't stub UI components to test real behavior
        }
      }
    })
  }

  describe('Form Validation', () => {
    it('should render login form with username and password fields', () => {
      const wrapper = mountLoginView()

      expect(wrapper.find('[data-testid="username-input"]').exists()).toBe(true)
      expect(wrapper.find('[data-testid="password-input"]').exists()).toBe(true)
      expect(wrapper.find('[data-testid="login-button"]').exists()).toBe(true)
    })

    it('should disable login button when form is empty', () => {
      const wrapper = mountLoginView()
      const button = wrapper.find('[data-testid="login-button"]')

      expect(button.attributes('disabled')).toBeDefined()
    })

    it('should enable login button when both fields are filled', async () => {
      const wrapper = mountLoginView()

      await wrapper.find('[data-testid="username-input"]').setValue('admin')
      await wrapper.find('[data-testid="password-input"]').setValue('password')

      const button = wrapper.find('[data-testid="login-button"]')
      expect(button.attributes('disabled')).toBeUndefined()
    })

    it('should show validation error when submitting with empty username', async () => {
      const wrapper = mountLoginView()

      // Set only password
      await wrapper.find('[data-testid="password-input"]').setValue('password')

      // Force submit by calling the form submit
      await wrapper.find('form').trigger('submit')
      await flushPromises()

      // Check for username error
      const usernameError = wrapper.find('[data-testid="username-error"]')
      expect(usernameError.exists()).toBe(true)
      expect(usernameError.text()).toBe('请输入用户名')
    })

    it('should show validation error when submitting with empty password', async () => {
      const wrapper = mountLoginView()

      // Set only username
      await wrapper.find('[data-testid="username-input"]').setValue('admin')

      // Force submit
      await wrapper.find('form').trigger('submit')
      await flushPromises()

      // Check for password error
      const passwordError = wrapper.find('[data-testid="password-error"]')
      expect(passwordError.exists()).toBe(true)
      expect(passwordError.text()).toBe('请输入密码')
    })
  })

  describe('Login Success Flow', () => {
    it('should call auth store login with correct credentials', async () => {
      const wrapper = mountLoginView()
      const authStore = useAuthStore()

      // Mock successful login
      const loginSpy = vi.spyOn(authStore, 'login').mockResolvedValue({
        success: true,
        token: 'test-token',
        message: '登录成功'
      })

      await wrapper.find('[data-testid="username-input"]').setValue('admin')
      await wrapper.find('[data-testid="password-input"]').setValue('password123')
      await wrapper.find('form').trigger('submit')
      await flushPromises()

      expect(loginSpy).toHaveBeenCalledWith('admin', 'password123')
    })

    it('should redirect to /credentials on successful login', async () => {
      const wrapper = mountLoginView()
      const authStore = useAuthStore()
      const routerPushSpy = vi.spyOn(router, 'push')

      // Mock successful login
      vi.spyOn(authStore, 'login').mockResolvedValue({
        success: true,
        token: 'test-token',
        message: '登录成功'
      })

      await wrapper.find('[data-testid="username-input"]').setValue('admin')
      await wrapper.find('[data-testid="password-input"]').setValue('password123')
      await wrapper.find('form').trigger('submit')
      await flushPromises()

      expect(routerPushSpy).toHaveBeenCalledWith('/credentials')
    })
  })

  describe('Login Failure Flow', () => {
    it('should show error toast on invalid credentials', async () => {
      const { toast } = await import('@/composables/useToast')
      const wrapper = mountLoginView()
      const authStore = useAuthStore()

      // Mock failed login
      vi.spyOn(authStore, 'login').mockResolvedValue({
        success: false,
        message: '用户名或密码错误'
      })

      await wrapper.find('[data-testid="username-input"]').setValue('admin')
      await wrapper.find('[data-testid="password-input"]').setValue('wrongpassword')
      await wrapper.find('form').trigger('submit')
      await flushPromises()

      expect(toast.error).toHaveBeenCalledWith('用户名或密码错误')
    })

    it('should show error toast on network error', async () => {
      const { toast } = await import('@/composables/useToast')
      const wrapper = mountLoginView()
      const authStore = useAuthStore()

      // Mock network error
      vi.spyOn(authStore, 'login').mockRejectedValue(new Error('Network Error'))

      await wrapper.find('[data-testid="username-input"]').setValue('admin')
      await wrapper.find('[data-testid="password-input"]').setValue('password123')
      await wrapper.find('form').trigger('submit')
      await flushPromises()

      expect(toast.error).toHaveBeenCalledWith('Network Error')
    })

    it('should not redirect on failed login', async () => {
      const wrapper = mountLoginView()
      const authStore = useAuthStore()
      const routerPushSpy = vi.spyOn(router, 'push')

      // Mock failed login
      vi.spyOn(authStore, 'login').mockResolvedValue({
        success: false,
        message: '登录失败'
      })

      await wrapper.find('[data-testid="username-input"]').setValue('admin')
      await wrapper.find('[data-testid="password-input"]').setValue('wrongpassword')
      await wrapper.find('form').trigger('submit')
      await flushPromises()

      expect(routerPushSpy).not.toHaveBeenCalled()
    })
  })

  describe('Loading State', () => {
    it('should show loading state during login', async () => {
      const wrapper = mountLoginView()
      const authStore = useAuthStore()

      // Create a promise that we can control
      let resolveLogin: (value: { success: boolean; message: string }) => void
      const loginPromise = new Promise<{ success: boolean; message: string }>((resolve) => {
        resolveLogin = resolve
      })

      vi.spyOn(authStore, 'login').mockReturnValue(loginPromise)

      await wrapper.find('[data-testid="username-input"]').setValue('admin')
      await wrapper.find('[data-testid="password-input"]').setValue('password123')
      await wrapper.find('form').trigger('submit')

      // Check loading state
      const button = wrapper.find('[data-testid="login-button"]')
      expect(button.text()).toContain('登录中')
      expect(button.attributes('disabled')).toBeDefined()

      // Resolve the login
      resolveLogin!({ success: true, message: '登录成功' })
      await flushPromises()
    })
  })
})
