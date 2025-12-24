/**
 * 认证相关 API
 * Requirements: 7.1
 */

import api from './index'
import type { LoginResponse } from '@/types'

/**
 * 用户登录
 */
export async function login(username: string, password: string): Promise<LoginResponse> {
  const response = await api.post<LoginResponse>('/api/login', {
    username,
    password
  })
  return response.data
}

/**
 * 用户登出
 */
export async function logout(): Promise<void> {
  await api.post('/api/logout')
}
