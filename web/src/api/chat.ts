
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
 * @param credential 指定使用的凭证（如果不传则从凭证池自动选择）
 */
export async function sendChatMessageStream(
  messages: ChatMessage[],
  model: string = 'grok/grok-4.1',
  onChunk: (content: string) => void,
  onDone?: () => void,
  onError?: (error: Error) => void,
  customApiKey?: string,
  credential?: string
): Promise<void> {
  const request: ChatCompletionRequest = {
    model,
    messages,
    stream: true
  }

  // 构建请求头
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    Authorization: `Bearer ${getApiKey(customApiKey)}`
  }

  // 如果指定了凭证，添加到请求头
  if (credential) {
    headers['X-Credential'] = credential
  }

  try {
    const response = await fetch(
      `${import.meta.env.VITE_API_BASE_URL || ''}/v1/chat/completions`,
      {
        method: 'POST',
        headers,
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
 * 发送 Gemini 原生消息（流式）
 */
export async function sendGeminiNativeMessageStream(
  contents: any[],
  model: string,
  onChunk: (content: string) => void,
  onDone?: () => void,
  onError?: (error: Error) => void,
  customApiKey?: string,
  credential?: string,
  tools?: any[],
  auto_execute_tools?: boolean
): Promise<void> {
  // 构建请求体
  const requestBody: any = {
    contents,
    auto_execute_tools
  }

  if (tools) {
    requestBody.tools = tools
  }

  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    Authorization: `Bearer ${getApiKey(customApiKey)}`
  }

  // Clean model name for URL (remove provider prefix if present for visual consistency provided by backend router, 
  // but for Native we usually expect clean model name or full resource name.
  // Our backend router for native gemini expects /models/{model}:streamGenerateContent
  // If model is 'gemini/gemini-1.5-pro', we should probably strip 'gemini/'.
  const cleanModel = model.replace(/^gemini\//, '')

  try {
    const response = await fetch(
      `${import.meta.env.VITE_API_BASE_URL || ''}/gemini/v1beta/models/${cleanModel}:streamGenerateContent`,
      {
        method: 'POST',
        headers,
        body: JSON.stringify(requestBody)
      }
    )

    if (!response.ok) {
      const errText = await response.text()
      throw new Error(`HTTP error! status: ${response.status} - ${errText}`)
    }

    const reader = response.body?.getReader()
    if (!reader) throw new Error('No response body')

    const decoder = new TextDecoder()
    let buffer = ''

    while (true) {
      const { done, value } = await reader.read()
      if (done) break

      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() || ''

      for (const line of lines) {
        const trimmedLine = line.trim()
        if (!trimmedLine) continue

        // 支持 SSE 格式 (data: {...}) 和纯 JSON 行格式 ({...})
        let data = trimmedLine
        if (trimmedLine.startsWith('data: ')) {
          data = trimmedLine.slice(6).trim()
        }

        if (data === '[DONE]') {
          onDone?.()
          return
        }

        try {
          const parsed = JSON.parse(data)
          // Gemini native stream chunk format
          // parsed is usually the Candidates object or similar
          // candidates[0].content.parts[0].text
          const text = parsed.candidates?.[0]?.content?.parts?.[0]?.text
          if (text) {
            onChunk(text)
          }
        } catch {
          // Ignore parse errors for incomplete chunks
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
/**
 * 发送 Gemini Native 消息（非流式，支持工具自动执行）
 */
export async function sendGeminiNativeMessage(
  contents: any[],
  model: string,
  customApiKey?: string,
  credential?: string,
  auto_execute_tools: boolean = true
): Promise<any> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    Authorization: `Bearer ${getApiKey(customApiKey)}`
  }
  if (credential) headers['X-Credential'] = credential

  const cleanModel = model.replace(/^gemini\//, '')
  const response = await fetch(
    `${import.meta.env.VITE_API_BASE_URL || ''}/gemini/v1beta/models/${cleanModel}:generateContent`,
    {
      method: 'POST',
      headers,
      body: JSON.stringify({
        contents,
        auto_execute_tools
      })
    }
  )

  if (!response.ok) {
    const error = await response.json()
    throw new Error(error.detail || 'Gemini API Error')
  }

  return await response.json()
}
