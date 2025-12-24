/**
 * Auth Store - 认证状态管理
 * Requirements: 2.2, 2.4, 2.6
 */

import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import * as authApi from '@/api/auth'
import type { LoginResponse } from '@/types'

const STORAGE_KEY = 'adminToken'

export const useAuthStore = defineStore('auth', () => {
  // State: 从 localStorage 恢复 token
  const token = ref<string | null>(localStorage.getItem(STORAGE_KEY))

  // Getters
  const isAuthenticated = computed(() => !!token.value)

  /**
   * 用户登录
   * Requirements: 2.2
   */
  async function login(username: string, password: string): Promise<LoginResponse> {
    const response = await authApi.login(username, password)
    if (response.success && response.token) {
      token.value = response.token
      localStorage.setItem(STORAGE_KEY, response.token)
    }
    return response
  }

  /**
   * 用户登出
   * Requirements: 2.4
   */
  function logout(): void {
    token.value = null
    localStorage.removeItem(STORAGE_KEY)
  }

  /**
   * 设置 token (用于测试和外部设置)
   */
  function setToken(newToken: string | null): void {
    token.value = newToken
    if (newToken) {
      localStorage.setItem(STORAGE_KEY, newToken)
    } else {
      localStorage.removeItem(STORAGE_KEY)
    }
  }

  return {
    token,
    isAuthenticated,
    login,
    logout,
    setToken
  }
})
