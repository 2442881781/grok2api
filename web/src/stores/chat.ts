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
   * @param credential 凭证值（可选，优先于 API Key）
   * @param images 图片数组（可选）
   * @param apiFormat API 格式 ('openai' | 'gemini')
   */
  async function sendMessage(
    content: string,
    customApiKey?: string,
    credential?: string,
    images?: Array<{ base64: string; type: string }>,
    apiFormat: 'openai' | 'gemini' = 'openai',
    autoExecuteTools: boolean = false
  ): Promise<void> {
    if ((!content.trim() && (!images || images.length === 0)) || loading.value) return

    // 构建用户消息内容
    let userContent: string | Array<{ type: string; text?: string; image_url?: { url: string } }>

    if (images && images.length > 0) {
      // 多模态消息：包含文本和图片
      userContent = []
      if (content.trim()) {
        userContent.push({ type: 'text', text: content })
      }
      for (const img of images) {
        userContent.push({
          type: 'image_url',
          image_url: { url: img.base64 }  // base64 已经是 data:image/xxx;base64,xxx 格式
        })
      }
    } else {
      // 纯文本消息
      userContent = content
    }

    // 添加用户消息（显示用纯文本）
    const displayContent = images && images.length > 0
      ? `${content}${content ? '\n' : ''}[已上传 ${images.length} 张图片]`
      : content
    addMessage('user', displayContent)

    // 准备发送的消息
    const apiMessages: ChatMessage[] = messages.value.slice(0, -1).map(m => ({
      role: m.role,
      content: m.content
    }))

    // 添加当前消息（包含图片）
    apiMessages.push({
      role: 'user',
      content: userContent as any
    })

    loading.value = true
    streamingContent.value = ''

    try {
      if (apiFormat === 'gemini') {
        // Gemini Logic
        console.log('[ChatStore] Sending using Gemini Native format')

        // 转换消息格式
        const geminiContents = apiMessages.map(msg => {
          let role = msg.role === 'assistant' ? 'model' : 'user'
          if (msg.role === 'system') role = 'user'

          const parts: any[] = []
          if (Array.isArray(msg.content)) {
            (msg.content as any[]).forEach((item: any) => {
              if (item.type === 'image_url') {
                const matches = item.image_url.url.match(/^data:(.+);base64,(.+)$/)
                if (matches) {
                  parts.push({ inline_data: { mime_type: matches[1], data: matches[2] } })
                }
              } else if (item.type === 'text') {
                parts.push({ text: item.text })
              }
            })
          } else {
            parts.push({ text: msg.content as string })
          }
          return { role, parts }
        })

        if (autoExecuteTools) {
          // 非流式模式 (支持工具执行)
          const result = await chatApi.sendGeminiNativeMessage(
            geminiContents,
            model.value,
            customApiKey,
            credential,
            true
          )

          let finalContent = ''

          // 新格式：直接 text 字段
          if (result.text) {
            finalContent = result.text
          }
          // 旧格式：嵌套在 candidates 中
          else if (result.candidates?.[0]?.content?.parts) {
            result.candidates[0].content.parts.forEach((p: any) => {
              if (p.text) finalContent += p.text
            })
          }

          // 新格式：直接 images 数组
          if (result.images && result.images.length > 0) {
            result.images.forEach((img: any) => {
              finalContent += `\n\n![Generated Image](${img.url})`
            })
          }

          // 兼容旧格式：tool_results 中的图片和错误
          if (result.tool_results) {
            result.tool_results.forEach((tr: any) => {
              if (tr.result?.images && tr.result.images.length > 0) {
                tr.result.images.forEach((img: any) => {
                  finalContent += `\n\n![Generated Image](${img.url})`
                })
              } else if (tr.result?.error) {
                // 显示工具执行错误
                finalContent += `\n\n⚠️ **图片生成失败**: ${tr.result.error}`
                if (tr.result.hint) {
                  finalContent += `\n💡 ${tr.result.hint}`
                }
              }
            })
          }

          if (finalContent) addMessage('assistant', finalContent)
          else addMessage('assistant', '[无文本响应]')
          loading.value = false
        } else {
          // 流式模式
          await chatApi.sendGeminiNativeMessageStream(
            geminiContents,
            model.value,
            (chunk) => { streamingContent.value += chunk },
            () => {
              if (streamingContent.value) addMessage('assistant', streamingContent.value)
              streamingContent.value = ''
              loading.value = false
            },
            (error) => {
              console.error('Gemini Chat error:', error)
              if (streamingContent.value) addMessage('assistant', streamingContent.value + '\n\n[响应中断-Gemini]')
              streamingContent.value = ''
              loading.value = false
              throw error
            },
            customApiKey,
            credential,
            undefined,
            false // auto_execute_tools = false
          )
        }
      } else {
        // OpenAI Logic
        await chatApi.sendChatMessageStream(
          apiMessages,
          model.value,
          (chunk: string) => {
            streamingContent.value += chunk
          },
          () => {
            if (streamingContent.value) {
              addMessage('assistant', streamingContent.value)
            }
            streamingContent.value = ''
            loading.value = false
          },
          (error: Error) => {
            console.error('Chat error:', error)
            if (streamingContent.value) {
              addMessage('assistant', streamingContent.value + '\n\n[响应中断]')
            }
            streamingContent.value = ''
            loading.value = false
            throw error
          },
          customApiKey,
          credential
        )
      }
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
}, {
  // 持久化配置：只保存消息和模型选择
  persist: {
    key: 'chat-store',
    storage: localStorage,
    pick: ['messages', 'model']
  }
})
