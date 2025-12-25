/**
 * Chat API
 * Requirements: 7.1, 10.3
 */

import { useSettingsStore } from '@/stores/settings'
import type {
  ChatCompletionRequest,
  ChatMessage,
  ModelInfo,
  ModelsListResponse
} from '@/types'

/**
 * 获取 API Key 用于认证
 * @param customApiKey 自定义 API Key，优先使用
 */
function getApiKey(customApiKey?: string): string {
  if (customApiKey) return customApiKey
  const settingsStore = useSettingsStore()
  return settingsStore.grok?.api_key || ''
}

/**
 * 发送聊天消息（流式）
 * @param messages 消息列表
 * @param model 模型名称
 * @param onChunk 收到数据块时的回调
 * @param onDone 完成时的回调
 * @param onError 错误时的回调
 * @param customApiKey 自定义 API Key
 */
export async function sendChatMessageStream(
  messages: ChatMessage[],
  model: string = 'grok/grok-4.1',
  onChunk: (content: string) => void,
  onDone?: () => void,
  onError?: (error: Error) => void,
  customApiKey?: string
): Promise<void> {
  const request: ChatCompletionRequest = {
    model,
    messages,
    stream: true
  }

  try {
    const response = await fetch(
      `${import.meta.env.VITE_API_BASE_URL || ''}/v1/chat/completions`,
      {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${getApiKey(customApiKey)}`
        },
        body: JSON.stringify(request)
      }
    )

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`)
    }

    const reader = response.body?.getReader()
    if (!reader) {
      throw new Error('No response body')
    }

    const decoder = new TextDecoder()
    let buffer = ''

    while (true) {
      const { done, value } = await reader.read()
      if (done) break

      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() || ''

      for (const line of lines) {
        if (line.startsWith('data: ')) {
          const data = line.slice(6).trim()
          if (data === '[DONE]') {
            onDone?.()
            return
          }
          try {
            const parsed = JSON.parse(data)
            const content = parsed.choices?.[0]?.delta?.content
            if (content) {
              onChunk(content)
            }
          } catch {
            // Ignore parse errors for incomplete chunks
          }
        }
      }
    }

    onDone?.()
  } catch (error) {
    onError?.(error as Error)
  }
}

/**
 * 从 API 获取可用模型列表
 * Requirements: 10.3
 * @param customApiKey 自定义 API Key（可选）
 */
export async function getModelsFromApi(customApiKey?: string): Promise<ModelInfo[]> {
  try {
    const response = await fetch(
      `${import.meta.env.VITE_API_BASE_URL || ''}/v1/models`,
      {
        method: 'GET',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${getApiKey(customApiKey)}`
        }
      }
    )

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`)
    }

    const data: ModelsListResponse = await response.json()
    return data.data || []
  } catch (error) {
    console.error('Failed to fetch models from API:', error)
    throw error
  }
}

/**
 * 获取可用模型列表（旧版，硬编码）
 * 硬编码模型列表，与后端 Models 枚举保持一致
 */
export async function getModels(): Promise<string[]> {
  // 模型列表硬编码，参考 app/models/grok_models.py 中的 Models 枚举
  return [
    'grok-4.1',
    'grok-4.1-thinking',
    'grok-4-1-fast-reasoning',
    'grok-4-1-fast-non-reasoning',
    'grok-4-fast',
    'grok-4-fast-expert',
    'grok-4-expert',
    'grok-4-heavy',
    'grok-3-fast',
    'grok-imagine-0.9'
  ]
}
