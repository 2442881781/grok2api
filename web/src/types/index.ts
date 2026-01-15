/**
 * 类型定义统一导出
 */

export * from './credential'
export * from './settings'
export * from './api'
export * from './provider'
export * from './usage'

// 向后兼容的类型别名 - 用于旧代码
import type { 
  Credential, 
  CredentialType, 
  CredentialStatus, 
  CredentialStats, 
  CredentialFilters,
  ProviderCredentialStats,
  ProviderName
} from './credential'

/** @deprecated 请使用 Credential */
export interface Token {
  token: string
  token_type: CredentialType
  provider: ProviderName
  created_time: number | null
  remaining_queries: number
  heavy_remaining_queries: number
  status: CredentialStatus
  tags: string[]
  note: string
}

/** @deprecated 请使用 CredentialType */
export type TokenType = CredentialType

/** @deprecated 请使用 CredentialStatus */
export type TokenStatus = CredentialStatus

/** @deprecated 请使用 CredentialStats */
export type TokenStats = CredentialStats

/** @deprecated 请使用 CredentialFilters */
export type TokenFilters = CredentialFilters

/** @deprecated 请使用 ProviderCredentialStats */
export type ProviderTokenStats = ProviderCredentialStats

/** @deprecated 请使用 AddCredentialsRequest */
export interface AddTokensRequest {
  tokens: string[]
  token_type: CredentialType
  provider: ProviderName
}

/** @deprecated 请使用 DeleteCredentialsRequest */
export interface DeleteTokensRequest {
  tokens: string[]
  token_type: CredentialType
  provider?: ProviderName
}

/** @deprecated 请使用 credential.ts 中的 UpdateTagsRequest */
export interface UpdateTagsRequestLegacy {
  token: string
  token_type: string
  tags: string[]
}

/** @deprecated 请使用 credential.ts 中的 UpdateNoteRequest */
export interface UpdateNoteRequestLegacy {
  token: string
  token_type: string
  note: string
}

/** @deprecated 请使用 TestCredentialRequest */
export interface TestTokenRequest {
  token: string
  token_type: string
}

/** @deprecated 请使用 TestCredentialResponse */
export interface TestTokenResponse {
  success: boolean
  message: string
  data?: {
    valid: boolean
    remaining_queries?: number
    heavy_remaining_queries?: number
    message?: string
  }
}

/** @deprecated 请使用 CredentialListResponse */
export interface TokenListResponse {
  success: boolean
  data: Token[]
  total: number
}

/** @deprecated 请使用 CredentialStatsResponse */
export interface TokenStatsResponse {
  success: boolean
  data: {
    normal: TokenStats
    super: TokenStats
    total: number
    by_provider: ProviderTokenStats[]
  }
}

/** @deprecated 请使用 AddCredentialsResponse */
export interface AddTokensResponse {
  success: boolean
  message: string
  count?: number
}

/** @deprecated 请使用 DeleteCredentialsResponse */
export interface DeleteTokensResponse {
  success: boolean
  message: string
  count?: number
}

export type { UpdateTagsResponse, UpdateNoteResponse } from './credential'
