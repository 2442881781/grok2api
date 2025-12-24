/**
 * useToast - Toast 通知组合式函数
 * Requirements: 6.4 - 显示 toast 通知用于成功和错误消息
 */
import { ref, readonly } from 'vue'

export type ToastType = 'success' | 'error' | 'warning' | 'info'

export interface Toast {
  id: number
  type: ToastType
  message: string
  duration: number
}

export interface ToastOptions {
  /** 持续时间（毫秒），默认 3000 */
  duration?: number
}

const toasts = ref<Toast[]>([])
let toastId = 0

/**
 * 添加 toast 通知
 */
function addToast(type: ToastType, message: string, options: ToastOptions = {}) {
  const { duration = 3000 } = options
  const id = ++toastId

  const toast: Toast = {
    id,
    type,
    message,
    duration
  }

  toasts.value.push(toast)

  // 自动移除
  if (duration > 0) {
    setTimeout(() => {
      removeToast(id)
    }, duration)
  }

  return id
}

/**
 * 移除 toast 通知
 */
function removeToast(id: number) {
  const index = toasts.value.findIndex((t) => t.id === id)
  if (index > -1) {
    toasts.value.splice(index, 1)
  }
}

/**
 * 清除所有 toast 通知
 */
function clearToasts() {
  toasts.value = []
}

/**
 * 成功通知
 */
function success(message: string, options?: ToastOptions) {
  return addToast('success', message, options)
}

/**
 * 错误通知
 */
function error(message: string, options?: ToastOptions) {
  return addToast('error', message, options)
}

/**
 * 警告通知
 */
function warning(message: string, options?: ToastOptions) {
  return addToast('warning', message, options)
}

/**
 * 信息通知
 */
function info(message: string, options?: ToastOptions) {
  return addToast('info', message, options)
}

export function useToast() {
  return {
    toasts: readonly(toasts),
    success,
    error,
    warning,
    info,
    remove: removeToast,
    clear: clearToasts
  }
}

// 导出单例实例供全局使用
export const toast = {
  success,
  error,
  warning,
  info,
  remove: removeToast,
  clear: clearToasts
}
