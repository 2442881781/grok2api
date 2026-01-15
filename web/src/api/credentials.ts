/**
 * 凭证管理 API
 * Requirements: 7.1
 */

import api from './index'
import type {
  Credential,
  AddCredentialsRequest,
  DeleteCredentialsRequest,
  UpdateTagsRequest,
  UpdateNoteRequest,
  UpdateAccountRequest,
  TestCredentialRequest,
  CredentialListResponse,
  CredentialStatsResponse,
  AddCredentialsResponse,
  DeleteCredentialsResponse,
  UpdateTagsResponse,
  UpdateNoteResponse,
  UpdateAccountResponse,
  TestCredentialResponse
} from '@/types'

/**
 * 获取凭证列表
 */
export async function getCredentials(): Promise<Credential[]> {
  const response = await api.get<CredentialListResponse>('/api/credentials')
  return response.data.data || []
}

/**
 * 获取凭证统计信息
 */
export async function getCredentialStats(): Promise<CredentialStatsResponse['data']> {
  const response = await api.get<CredentialStatsResponse>('/api/stats')
  return response.data.data!
}

/**
 * 添加凭证
 */
export async function addCredentials(data: AddCredentialsRequest): Promise<AddCredentialsResponse> {
  const response = await api.post<AddCredentialsResponse>('/api/credentials/add', data)
  return response.data
}

/**
 * 删除凭证
 */
export async function deleteCredentials(data: DeleteCredentialsRequest): Promise<DeleteCredentialsResponse> {
  const response = await api.post<DeleteCredentialsResponse>('/api/credentials/delete', data)
  return response.data
}

/**
 * 更新凭证标签
 */
export async function updateTags(data: UpdateTagsRequest): Promise<UpdateTagsResponse> {
  const response = await api.post<UpdateTagsResponse>('/api/credentials/tags', data)
  return response.data
}

/**
 * 更新凭证备注
 */
export async function updateNote(data: UpdateNoteRequest): Promise<UpdateNoteResponse> {
  const response = await api.post<UpdateNoteResponse>('/api/credentials/note', data)
  return response.data
}

/**
 * 更新凭证账号
 */
export async function updateAccount(data: UpdateAccountRequest): Promise<UpdateAccountResponse> {
  const response = await api.post<UpdateAccountResponse>('/api/credentials/account', data)
  return response.data
}

/**
 * 更新凭证值
 */
export async function updateCredentialValue(data: { old_credential: string; new_credential: string; credential_type: string; provider?: string }): Promise<{ success: boolean; message: string; new_credential?: string }> {
  const response = await api.post<{ success: boolean; message: string; new_credential?: string }>('/api/credentials/update', data)
  return response.data
}

/**
 * 测试凭证有效性
 */
export async function testCredential(data: TestCredentialRequest): Promise<TestCredentialResponse> {
  const response = await api.post<TestCredentialResponse>('/api/credentials/test', data)
  return response.data
}

/**
 * 统一编辑凭证
 */
export interface EditCredentialRequest {
  credential: string
  credential_type: string
  provider: string
  new_credential?: string
  tags?: string[]
  note?: string
  account?: string
  status?: string
  cache_enabled?: boolean
  cache_ttl_seconds?: number
}

export interface EditCredentialResponse {
  success: boolean
  message: string
  updated_fields?: string[]
  credential?: string
}

export async function editCredential(data: EditCredentialRequest): Promise<EditCredentialResponse> {
  const response = await api.post<EditCredentialResponse>('/api/credentials/edit', data)
  return response.data
}

/**
 * 刷新 OAuth Token
 * Requirements: 4.3
 */
export interface RefreshOAuthTokenResponse {
  success: boolean
  expires_at?: number
  message: string
}

export async function refreshOAuthToken(credentialKey: string): Promise<RefreshOAuthTokenResponse> {
  const response = await api.post<RefreshOAuthTokenResponse>(`/api/oauth/gemini/refresh/${encodeURIComponent(credentialKey)}`)
  return response.data
}

/**
 * Kiro 凭证相关 API
 */

/**
 * 添加 Kiro 凭证
 */
export interface AddKiroCredentialRequest {
  file_path: string
  account?: string
}

export interface AddKiroCredentialResponse {
  success: boolean
  message: string
  credential_id?: string
  account?: string
}

export async function addKiroCredential(data: AddKiroCredentialRequest): Promise<AddKiroCredentialResponse> {
  const response = await api.post<AddKiroCredentialResponse>('/api/credentials/kiro/add', data)
  return response.data
}

/**
 * 获取 Kiro 用量信息
 */
export interface KiroUsageItem {
  account: string
  subscription_title: string
  usage_limit: number
  current_usage: number
  balance: number
  is_low_balance: boolean
}

export interface KiroUsageResponse {
  success: boolean
  data: {
    credentials: KiroUsageItem[]
    total_usage_limit: number
    total_current_usage: number
    total_balance: number
  }
}

export async function getKiroUsage(): Promise<KiroUsageResponse['data']> {
  const response = await api.get<KiroUsageResponse>('/api/credentials/kiro/usage')
  return response.data.data
}

/**
 * 简化凭证信息（用于Chat测试页面）
 */
export interface SimpleCredential {
  credential: string           // 完整凭证值（用于请求）
  credential_masked: string    // 脱敏显示
  credential_type: string
  provider: string
  account: string
  status: string
}

export interface SimpleCredentialsResponse {
  success: boolean
  data: SimpleCredential[]
}

/**
 * 获取简化的凭证列表（用于Chat测试页面选择凭证）
 */
export async function getSimpleCredentials(): Promise<SimpleCredential[]> {
  const response = await api.get<SimpleCredentialsResponse>('/api/credentials/simple')
  return response.data.data || []
}

/**
 * 自动获取 Gemini 凭证（使用 Playwright 浏览器自动化）
 */
export interface AutoFetchGeminiRequest {
  headless?: boolean      // 是否无头模式（默认 false，显示浏览器窗口）
  timeout?: number        // 超时时间（秒，默认 300）
  auto_save?: boolean     // 是否自动保存（默认 true）
  account?: string        // 可选的账号名称
}

export interface AutoFetchGeminiResponse {
  success: boolean
  message: string
  data?: {
    credential_id?: string
    credential_key?: string
    has_snlm0e?: boolean
    has_push_id?: boolean
    model_ids?: Record<string, string>
    credentials?: Record<string, any>  // auto_save=false 时返回完整凭证
    error_type?: string
  }
}

export async function autoFetchGeminiCredential(data: AutoFetchGeminiRequest = {}): Promise<AutoFetchGeminiResponse> {
  const response = await api.post<AutoFetchGeminiResponse>('/api/credentials/auto-fetch/gemini', data)
  return response.data
}
