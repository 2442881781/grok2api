/**
 * Chat Store - 聊天状态管理
 * Requirements: 5.2, 5.3, 5.4, 5.5
 */

import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import * as chatApi from '@/api/chat'
import type { ChatMessage } from '@/types'

/** 带时间戳的聊天消息 */
export interface TimestampedChatMessage extends ChatMessage {
  timestamp: number
}

export const useChatStore = defineStore('chat', () => {
  // State
  const messages = ref<TimestampedChatMessage[]>([])
  const model = ref<string>('grok-4.1')
  const availableModels = ref<string[]>(['grok-4.1', 'grok-3-fast'])
  const loading = ref<boolean>(false)
  const streamingContent = ref<string>('')

  // Getters
  const hasMessages = computed(() => messages.value.length > 0)
  const isStreaming = computed(() => loading.value && streamingContent.value.length > 0)

  /**
   * 获取可用模型列表
   * Requirements: 5.3
   */
  async function fetchModels(): Promise<void> {
    try {
      const models = await chatApi.getModels()
      if (models.length > 0) {
        availableModels.value = models
      }
    } catch {
      // 使用默认模型列表
    }
  }

  /**
   * 设置当前模型
   * Requirements: 5.3
   */
  function setModel(newModel: string): void {
    model.value = newModel
  }

  /**
   * 添加消息到历史记录
   * Requirements: 5.4
   */
  function addMessage(role: ChatMessage['role'], content: string): TimestampedChatMessage {
    const message: TimestampedChatMessage = {
      role,
      content,
      timestamp: Date.now()
    }
    messages.value.push(message)
    return message
  }

  /**
   * 发送消息（流式响应）
   * Requirements: 5.2
   * @param content 消息内容
   * @param customApiKey 自定义 API Key（可选）
   */
  async function sendMessage(content: string, customApiKey?: string): Promise<void> {
    if (!content.trim() || loading.value) return

    // 添加用户消息
    addMessage('user', content)

    // 准备发送的消息（不包含时间戳）
    const apiMessages: ChatMessage[] = messages.value.map(m => ({
      role: m.role,
      content: m.content
    }))

    loading.value = true
    streamingContent.value = ''

    try {
      await chatApi.sendChatMessageStream(
        apiMessages,
        model.value,
        // onChunk: 累积流式内容
        (chunk: string) => {
          streamingContent.value += chunk
        },
        // onDone: 完成时添加助手消息
        () => {
          if (streamingContent.value) {
            addMessage('assistant', streamingContent.value)
          }
          streamingContent.value = ''
          loading.value = false
        },
        // onError: 错误处理
        (error: Error) => {
          console.error('Chat error:', error)
          if (streamingContent.value) {
            // 保存已接收的部分内容
            addMessage('assistant', streamingContent.value + '\n\n[响应中断]')
          }
          streamingContent.value = ''
          loading.value = false
          throw error
        },
        customApiKey
      )
    } catch (error) {
      loading.value = false
      streamingContent.value = ''
      throw error
    }
  }

  /**
   * 清空对话历史
   * Requirements: 5.5
   */
  function clearMessages(): void {
    messages.value = []
    streamingContent.value = ''
  }

  return {
    // State
    messages,
    model,
    availableModels,
    loading,
    streamingContent,
    // Getters
    hasMessages,
    isStreaming,
    // Actions
    fetchModels,
    setModel,
    addMessage,
    sendMessage,
    clearMessages
  }
})
