/**
 * 凭证相关类型定义
 * Requirements: 7.1, 12.4, 3.1, 4.2
 */

/** 
 * Provider 名称类型
 * 注意: 这个类型应与数据库 providers 表的 provider_key 保持一致 
 * 如果需要添加新的供应商，应同时在数据库中添加记录
 */
export type ProviderName = 'grok' | 'openai' | 'claude' | 'gemini' | 'kiro' | 'vertex-gemini' | string

/** 凭证类型 - 扩展支持 oauth 和 oauth-web */
export type CredentialType = 'sso' | 'ssoSuper' | 'keys' | 'oauth' | 'oauth-web' | 'oauth-web-b' | 'oauth-web-c' | 'oauth-cli' | 'kiro' | 'claude-web'

/** 凭证状态 */
export type CredentialStatus = '未使用' | '正常' | '限流中' | '失效' | '已禁用'

/** Token 状态类型 */
export type TokenStatus = 'valid' | 'expiring' | 'expired' | 'unknown'

/** OAuth 凭证额外信息 */
export interface OAuthCredentialInfo {
  /** Google 邮箱 */
  email?: string
  /** Token 过期时间 (Unix timestamp) */
  expires_at?: number
  /** Token 状态 */
  token_status?: TokenStatus
}

/** 凭证实体 */
export interface Credential {
  credential: string
  credential_type: CredentialType
  /** Provider 名称 - 标识凭证所属的 Provider */
  provider: ProviderName
  /** 凭证账号 - 标识凭证来源账号 */
  account: string
  created_time: number | null
  remaining_queries: number
  heavy_remaining_queries: number
  status: CredentialStatus
  tags: string[]
  note: string
  /** OAuth 凭证额外信息 - 仅 credential_type='oauth' 时存在 */
  oauth_info?: OAuthCredentialInfo
  /** 是否启用缓存 - 仅 vertex-gemini 凭证有效 */
  cache_enabled?: boolean
  /** 缓存时长 - 仅 vertex-gemini 凭证有效 */
  cache_ttl_seconds?: number
}

/** 凭证统计信息 */
export interface CredentialStats {
  total: number
  active: number
  unused: number
  limited: number
  expired: number
}

/** 按 Provider 分组的凭证统计 */
export interface ProviderCredentialStats {
  provider: ProviderName
  provider_display: string
  stats: CredentialStats
}

/** 凭证筛选条件 */
export interface CredentialFilters {
  type: 'all' | CredentialType
  status: 'all' | CredentialStatus
  tag: string
  /** Provider 筛选 */
  provider: 'all' | ProviderName
}

/** 凭证 Store 状态 */
export interface CredentialsState {
  credentials: Credential[]
  stats: {
    normal: CredentialStats
    super: CredentialStats
    total: number
  }
  loading: boolean
  filters: CredentialFilters
  selectedCredentials: string[]
}

/** 添加凭证请求 */
export interface AddCredentialsRequest {
  credentials: string[]
  credential_type: CredentialType
  /** Provider 名称 */
  provider: ProviderName
  /** 是否启用缓存 - 仅 vertex-gemini */
  cache_enabled?: boolean
  /** 缓存时长 - 仅 vertex-gemini */
  cache_ttl_seconds?: number
}

/** 删除凭证请求 */
export interface DeleteCredentialsRequest {
  credentials: string[]
  credential_type: CredentialType
  /** Provider 名称 */
  provider: ProviderName
}

/** 更新标签请求 */
export interface UpdateTagsRequest {
  credential: string
  /** @deprecated Use credential */
  token?: string
  credential_type: string
  /** @deprecated Use credential_type */
  token_type?: string
  tags: string[]
  /** Provider 名称 */
  provider?: ProviderName
}

/** 更新备注请求 */
export interface UpdateNoteRequest {
  credential: string
  /** @deprecated Use credential */
  token?: string
  credential_type: string
  /** @deprecated Use credential_type */
  token_type?: string
  note: string
  /** Provider 名称 */
  provider?: ProviderName
}

/** 更新账号请求 */
export interface UpdateAccountRequest {
  credential: string
  credential_type: string
  account: string
  /** Provider 名称 */
  provider: ProviderName
}

/** 测试凭证请求 */
export interface TestCredentialRequest {
  credential: string
  credential_type: string
  /** Provider 名称 */
  provider: ProviderName
}

/** 测试凭证响应数据 */
export interface TestCredentialResult {
  valid: boolean
  remaining_queries?: number
  heavy_remaining_queries?: number
  message?: string
}

/** API 响应类型 */
export interface CredentialListResponse {
  success: boolean
  data: Credential[]
  total: number
}

export interface CredentialStatsResponse {
  success: boolean
  data: {
    normal: CredentialStats
    super: CredentialStats
    total: number
    by_provider: ProviderCredentialStats[]
  }
}

export interface AddCredentialsResponse {
  success: boolean
  message: string
  count?: number
}

export interface DeleteCredentialsResponse {
  success: boolean
  message: string
  count?: number
}

export interface UpdateTagsResponse {
  success: boolean
  message: string
  tags?: string[]
}

export interface UpdateNoteResponse {
  success: boolean
  message: string
  note?: string
}

export interface UpdateAccountResponse {
  success: boolean
  message: string
  account?: string
}

export interface TestCredentialResponse {
  success: boolean
  message: string
  data?: TestCredentialResult
}

/**
 * 计算 Token 状态
 * 
 * Property 8: Token Status Computation
 * - "valid" if expiration > current_time + 5 minutes
 * - "expiring" if current_time < expiration <= current_time + 5 minutes
 * - "expired" if expiration <= current_time
 * - "unknown" if expiration is undefined
 * 
 * @param expiresAt Token 过期时间 (Unix timestamp in seconds)
 * @param currentTime 当前时间 (Unix timestamp in seconds), 默认为当前时间
 * @returns TokenStatus
 */
export function computeTokenStatus(expiresAt?: number, currentTime?: number): TokenStatus {
  if (expiresAt === undefined || expiresAt === null) {
    return 'unknown'
  }

  const now = currentTime ?? Math.floor(Date.now() / 1000)
  const fiveMinutes = 5 * 60 // 5 minutes in seconds

  if (expiresAt <= now) {
    return 'expired'
  } else if (expiresAt <= now + fiveMinutes) {
    return 'expiring'
  } else {
    return 'valid'
  }
}
