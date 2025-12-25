/**
 * Chat Store - 聊天状态管理
 * Requirements: 5.2, 5.3, 5.4, 5.5, 10.3, 10.4, 10.7
 */

import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import * as chatApi from '@/api/chat'
import type { ChatMessage, ModelInfo, ModelGroup } from '@/types'

/** 带时间戳的聊天消息 */
export interface TimestampedChatMessage extends ChatMessage {
  timestamp: number
}

export const useChatStore = defineStore('chat', () => {
  // State
  const messages = ref<TimestampedChatMessage[]>([])
  const model = ref<string>('grok/grok-4.1')
  const availableModels = ref<ModelInfo[]>([])
  const loading = ref<boolean>(false)
  const streamingContent = ref<string>('')
  const modelsLoading = ref<boolean>(false)
  const modelsError = ref<string | null>(null)

  // Getters
  const hasMessages = computed(() => messages.value.length > 0)
  const isStreaming = computed(() => loading.value && streamingContent.value.length > 0)

  /**
   * 获取当前选中的模型信息
   * Requirements: 10.3
   */
  const currentModel = computed(() => {
    return availableModels.value.find(m => m.id === model.value)
  })

  /**
   * 按 Provider 分组的模型列表
   * Requirements: 10.4
   */
  const groupedModels = computed((): ModelGroup[] => {
    const groups: Record<string, ModelGroup> = {}
    
    for (const modelInfo of availableModels.value) {
      if (!groups[modelInfo.provider]) {
        groups[modelInfo.provider] = {
          provider: modelInfo.provider,
          provider_display: modelInfo.provider_display,
          models: []
        }
      }
      groups[modelInfo.provider].models.push(modelInfo)
    }
    
    // 按 provider 名称排序
    return Object.values(groups).sort((a, b) => 
      a.provider_display.localeCompare(b.provider_display)
    )
  })

  /**
   * 获取可用模型列表（简单字符串数组，向后兼容）
   */
  const availableModelIds = computed(() => {
    return availableModels.value.map(m => m.id)
  })

  /**
   * 获取可用模型列表
   * Requirements: 5.3, 10.3
   * @param customApiKey 自定义 API Key（可选）
   */
  async function fetchModels(customApiKey?: string): Promise<void> {
    modelsLoading.value = true
    modelsError.value = null
    
    try {
      const models = await chatApi.getModelsFromApi(customApiKey)
      if (models.length > 0) {
        availableModels.value = models
        
        // 如果当前模型不在列表中，选择默认模型
        if (!models.find(m => m.id === model.value)) {
          const defaultModel = models.find(m => m.is_default) || models[0]
          if (defaultModel) {
            model.value = defaultModel.id
          }
        }
      }
    } catch (error) {
      console.error('Failed to fetch models:', error)
      modelsError.value = '获取模型列表失败'
      // 使用默认模型列表作为回退
      await fetchModelsLegacy()
    } finally {
      modelsLoading.value = false
    }
  }

  /**
   * 获取模型列表（旧版回退）
   */
  async function fetchModelsLegacy(): Promise<void> {
    try {
      const modelIds = await chatApi.getModels()
      if (modelIds.length > 0) {
        // 转换为 ModelInfo 格式
        availableModels.value = modelIds.map(id => ({
          id,
          object: 'model',
          created: Date.now(),
          owned_by: 'grok',
          provider: 'grok',
          provider_display: 'Grok (xAI)',
          name: id,
          capabilities: ['chat', 'streaming'],
          max_tokens: 8192,
          context_window: 131072,
          is_default: id === 'grok-4.1'
        }))
      }
    } catch {
      // 使用硬编码的默认模型列表
      availableModels.value = [
        {
          id: 'grok/grok-4.1',
          object: 'model',
          created: Date.now(),
          owned_by: 'grok',
          provider: 'grok',
          provider_display: 'Grok (xAI)',
          name: 'Grok 4.1',
          capabilities: ['chat', 'streaming'],
          max_tokens: 8192,
          context_window: 131072,
          is_default: true
        }
      ]
    }
  }

  /**
   * 设置当前模型
   * Requirements: 5.3, 10.7
   */
  function setModel(newModel: string): void {
    // 检查模型是否可用
    const modelInfo = availableModels.value.find(m => m.id === newModel)
    if (modelInfo) {
      model.value = newModel
    } else if (availableModels.value.length > 0) {
      // 模型不可用，选择默认模型
      const defaultModel = availableModels.value.find(m => m.is_default) || availableModels.value[0]
      model.value = defaultModel.id
      console.warn(`Model ${newModel} not available, falling back to ${model.value}`)
    }
  }

  /**
   * 处理模型不可用情况
   * Requirements: 10.7
   */
  function handleModelUnavailable(): ModelInfo | undefined {
    if (availableModels.value.length === 0) {
      return undefined
    }
    
    // 当前模型不可用，选择默认模型或第一个可用模型
    const defaultModel = availableModels.value.find(m => m.is_default) || availableModels.value[0]
    if (defaultModel && model.value !== defaultModel.id) {
      model.value = defaultModel.id
    }
    return defaultModel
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
    modelsLoading,
    modelsError,
    // Getters
    hasMessages,
    isStreaming,
    currentModel,
    groupedModels,
    availableModelIds,
    // Actions
    fetchModels,
    setModel,
    handleModelUnavailable,
    addMessage,
    sendMessage,
    clearMessages
  }
})
