/**
 * Axios 实例和拦截器配置
 * Requirements: 1.6, 7.2, 7.3, 7.4
 */

import axios, { type AxiosInstance, type InternalAxiosRequestConfig, type AxiosResponse, type AxiosError } from 'axios'

// Token 存储 key
const TOKEN_KEY = 'adminToken'

// 创建 Axios 实例
const api: AxiosInstance = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '',
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json'
  }
})

/**
 * 获取存储的 token
 */
export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}

/**
 * 设置存储的 token
 */
export function setStoredToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token)
}

/**
 * 清除存储的 token
 */
export function clearStoredToken(): void {
  localStorage.removeItem(TOKEN_KEY)
}

// 用于存储导航函数的引用，由 router 模块设置
let navigateToLogin: (() => void) | null = null

/**
 * 设置导航到登录页的函数
 * 由 router 模块在初始化时调用
 */
export function setNavigateToLogin(fn: () => void): void {
  navigateToLogin = fn
}

/**
 * 请求拦截器
 * Property 3: Request Authorization Header Injection
 * 为所有请求添加 Authorization 头
 */
api.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    const token = getStoredToken()
    if (token) {
      config.headers.Authorization = `Bearer ${token}`
    }
    return config
  },
  (error: AxiosError) => {
    return Promise.reject(error)
  }
)

/**
 * 响应拦截器
 * Property 4: Unauthorized Response Handling
 * 处理 401 错误，清除 token 并跳转登录页
 */
api.interceptors.response.use(
  (response: AxiosResponse) => response,
  (error: AxiosError) => {
    if (error.response?.status === 401) {
      // 清除 token
      clearStoredToken()
      // 跳转到登录页
      if (navigateToLogin) {
        navigateToLogin()
      }
    }
    return Promise.reject(error)
  }
)

export default api
