/**
 * useConfirm - 确认对话框组合式函数
 * Requirements: 3.3, 3.4 - 用于确认删除等危险操作
 */
import { ref, readonly } from 'vue'

export interface ConfirmOptions {
  /** 对话框标题 */
  title?: string
  /** 对话框消息 */
  message: string
  /** 确认按钮文本 */
  confirmText?: string
  /** 取消按钮文本 */
  cancelText?: string
  /** 确认按钮类型 */
  confirmVariant?: 'default' | 'destructive'
}

export interface ConfirmState {
  isOpen: boolean
  title: string
  message: string
  confirmText: string
  cancelText: string
  confirmVariant: 'default' | 'destructive'
}

const state = ref<ConfirmState>({
  isOpen: false,
  title: '确认',
  message: '',
  confirmText: '确认',
  cancelText: '取消',
  confirmVariant: 'default'
})

let resolvePromise: ((value: boolean) => void) | null = null

/**
 * 显示确认对话框
 * @returns Promise<boolean> - 用户点击确认返回 true，取消返回 false
 */
function confirm(options: ConfirmOptions): Promise<boolean> {
  return new Promise((resolve) => {
    resolvePromise = resolve

    state.value = {
      isOpen: true,
      title: options.title || '确认',
      message: options.message,
      confirmText: options.confirmText || '确认',
      cancelText: options.cancelText || '取消',
      confirmVariant: options.confirmVariant || 'default'
    }
  })
}

/**
 * 用户点击确认
 */
function handleConfirm() {
  state.value.isOpen = false
  if (resolvePromise) {
    resolvePromise(true)
    resolvePromise = null
  }
}

/**
 * 用户点击取消
 */
function handleCancel() {
  state.value.isOpen = false
  if (resolvePromise) {
    resolvePromise(false)
    resolvePromise = null
  }
}

/**
 * 关闭对话框（等同于取消）
 */
function close() {
  handleCancel()
}

export function useConfirm() {
  return {
    state: readonly(state),
    confirm,
    handleConfirm,
    handleCancel,
    close
  }
}

// 导出单例实例供全局使用
export const confirmDialog = {
  confirm,
  handleConfirm,
  handleCancel,
  close
}
