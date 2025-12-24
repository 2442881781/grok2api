/**
 * API 响应类型定义
 * Requirements: 7.1
 */

import type { Token, TokenStats, TestTokenResult } from './token'
import type { GlobalConfig, GrokConfig, CacheSize } from './settings'

/** 通用 API 响应 */
export interface ApiResponse<T = unknown> {
  success: boolean
  message?: string
  data?: T
}

/** 登录响应 */
export interface LoginResponse {
  success: boolean
  token?: string
  message: string
}

/** Token 列表响应 */
export interface TokenListResponse extends ApiResponse<Token[]> {
  total?: number
}

/** Token 统计响应 */
export interface TokenStatsResponse extends ApiResponse<{
  normal: TokenStats
  super: TokenStats
  total: number
}> {}

/** 添加 Token 响应 */
export interface AddTokensResponse extends ApiResponse {
  count?: number
}

/** 删除 Token 响应 */
export interface DeleteTokensResponse extends ApiResponse {
  count?: number
}

/** 更新标签响应 */
export interface UpdateTagsResponse extends ApiResponse {
  tags?: string[]
}

/** 更新备注响应 */
export interface UpdateNoteResponse extends ApiResponse {
  note?: string
}

/** 测试 Token 响应 */
export interface TestTokenResponse extends ApiResponse<TestTokenResult> {}

/** 配置响应 */
export interface SettingsResponse extends ApiResponse<{
  global: GlobalConfig
  grok: GrokConfig
}> {}

/** 缓存大小响应 */
export interface CacheSizeResponse extends ApiResponse<CacheSize> {}

/** 清理缓存响应 */
export interface ClearCacheResponse extends ApiResponse<{
  deleted_count: number
}> {}

/** Chat 消息 */
export interface ChatMessage {
  role: 'user' | 'assistant' | 'system'
  content: string
}

/** Chat 请求 (OpenAI 格式) */
export interface ChatCompletionRequest {
  model: string
  messages: ChatMessage[]
  stream?: boolean
  temperature?: number
  max_tokens?: number
}

/** Chat 响应 Choice */
export interface ChatCompletionChoice {
  index: number
  message: ChatMessage
  finish_reason: string | null
}

/** Chat 响应 (OpenAI 格式) */
export interface ChatCompletionResponse {
  id: string
  object: string
  created: number
  model: string
  choices: ChatCompletionChoice[]
  usage?: {
    prompt_tokens: number
    completion_tokens: number
    total_tokens: number
  }
}

/** Chat 流式响应 Delta */
export interface ChatCompletionDelta {
  role?: 'assistant'
  content?: string
}

/** Chat 流式响应 Choice */
export interface ChatCompletionStreamChoice {
  index: number
  delta: ChatCompletionDelta
  finish_reason: string | null
}

/** Chat 流式响应 Chunk */
export interface ChatCompletionChunk {
  id: string
  object: string
  created: number
  model: string
  choices: ChatCompletionStreamChoice[]
}
