/**
 * Token 相关类型定义
 * Requirements: 7.1, 12.4
 */

/** Provider 名称类型 */
export type ProviderName = 'grok' | 'openai' | 'claude' | 'gemini'

/** Token 类型 */
export type TokenType = 'sso' | 'ssoSuper' | 'keys'

/** Token 状态 */
export type TokenStatus = '未使用' | '正常' | '限流中' | '失效'

/** Token 实体 */
export interface Token {
  token: string
  token_type: TokenType
  /** Provider 名称 - 标识 Token 所属的 Provider */
  provider: ProviderName
  created_time: number | null
  remaining_queries: number
  heavy_remaining_queries: number
  status: TokenStatus
  tags: string[]
  note: string
}

/** Token 统计信息 */
export interface TokenStats {
  total: number
  active: number
  unused: number
  limited: number
  expired: number
}

/** 按 Provider 分组的 Token 统计 */
export interface ProviderTokenStats {
  provider: ProviderName
  provider_display: string
  stats: TokenStats
}

/** Token 筛选条件 */
export interface TokenFilters {
  type: 'all' | TokenType
  status: 'all' | TokenStatus
  tag: string
  /** Provider 筛选 */
  provider: 'all' | ProviderName
}

/** Token Store 状态 */
export interface TokensState {
  tokens: Token[]
  stats: {
    normal: TokenStats
    super: TokenStats
    total: number
  }
  loading: boolean
  filters: TokenFilters
  selectedTokens: string[]
}

/** 添加 Token 请求 */
export interface AddTokensRequest {
  tokens: string[]
  token_type: TokenType
  /** Provider 名称 */
  provider: ProviderName
}

/** 删除 Token 请求 */
export interface DeleteTokensRequest {
  tokens: string[]
  token_type: TokenType
  /** Provider 名称 */
  provider: ProviderName
}

/** 更新标签请求 */
export interface UpdateTagsRequest {
  token: string
  token_type: string
  tags: string[]
}

/** 更新备注请求 */
export interface UpdateNoteRequest {
  token: string
  token_type: string
  note: string
}

/** 测试 Token 请求 */
export interface TestTokenRequest {
  token: string
  token_type: string
}

/** 测试 Token 响应数据 */
export interface TestTokenResult {
  valid: boolean
  remaining_queries?: number
  heavy_remaining_queries?: number
  message?: string
}
