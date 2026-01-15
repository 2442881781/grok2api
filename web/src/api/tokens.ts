/**
 * Token 管理 API (向后兼容 - 已弃用，请使用 credentials.ts)
 * Requirements: 7.1
 * @deprecated 请使用 credentials.ts 中的 API
 */

import api from './index'
import type {
  Token,
  AddTokensRequest,
  DeleteTokensRequest,
  UpdateTagsRequest,
  UpdateNoteRequest,
  TestTokenRequest,
  TokenListResponse,
  TokenStatsResponse,
  AddTokensResponse,
  DeleteTokensResponse,
  UpdateTagsResponse,
  UpdateNoteResponse,
  TestTokenResponse
} from '@/types'

/**
 * 获取 Token 列表
 * @deprecated 请使用 credentials.ts 中的 getCredentials
 */
export async function getTokens(): Promise<Token[]> {
  const response = await api.get<TokenListResponse>('/api/credentials')
  // 转换字段名以保持向后兼容
  const data = response.data.data || []
  return data.map((item: any) => ({
    token: item.credential,
    token_type: item.credential_type,
    provider: item.provider,
    created_time: item.created_time,
    remaining_queries: item.remaining_queries,
    heavy_remaining_queries: item.heavy_remaining_queries,
    status: item.status,
    tags: item.tags,
    note: item.note
  }))
}

/**
 * 获取 Token 统计信息
 * @deprecated 请使用 credentials.ts 中的 getCredentialStats
 */
export async function getTokenStats(): Promise<TokenStatsResponse['data']> {
  const response = await api.get<TokenStatsResponse>('/api/stats')
  return response.data.data!
}

/**
 * 添加 Token
 * @deprecated 请使用 credentials.ts 中的 addCredentials
 */
export async function addTokens(data: AddTokensRequest): Promise<AddTokensResponse> {
  const response = await api.post<AddTokensResponse>('/api/credentials/add', {
    credentials: data.tokens,
    credential_type: data.token_type,
    provider: data.provider
  })
  return response.data
}

/**
 * 删除 Token
 * @deprecated 请使用 credentials.ts 中的 deleteCredentials
 */
export async function deleteTokens(data: DeleteTokensRequest): Promise<DeleteTokensResponse> {
  const response = await api.post<DeleteTokensResponse>('/api/credentials/delete', {
    credentials: data.tokens,
    credential_type: data.token_type,
    provider: data.provider
  })
  return response.data
}

/**
 * 更新 Token 标签
 * @deprecated 请使用 credentials.ts 中的 updateTags
 */
export async function updateTags(data: UpdateTagsRequest): Promise<UpdateTagsResponse> {
  const response = await api.post<UpdateTagsResponse>('/api/credentials/tags', {
    credential: data.token,
    credential_type: data.token_type,
    tags: data.tags
  })
  return response.data
}

/**
 * 更新 Token 备注
 * @deprecated 请使用 credentials.ts 中的 updateNote
 */
export async function updateNote(data: UpdateNoteRequest): Promise<UpdateNoteResponse> {
  const response = await api.post<UpdateNoteResponse>('/api/credentials/note', {
    credential: data.token,
    credential_type: data.token_type,
    note: data.note
  })
  return response.data
}

/**
 * 更新 Token 值
 * @deprecated 请使用 credentials.ts 中的 updateCredentialValue
 */
export async function updateTokenValue(data: { old_token: string; new_token: string; token_type: string }): Promise<{ success: boolean; message: string; new_token?: string }> {
  const response = await api.post<{ success: boolean; message: string; new_credential?: string }>('/api/credentials/update', {
    old_credential: data.old_token,
    new_credential: data.new_token,
    credential_type: data.token_type
  })
  return {
    success: response.data.success,
    message: response.data.message,
    new_token: response.data.new_credential
  }
}

/**
 * 测试 Token 有效性
 * @deprecated 请使用 credentials.ts 中的 testCredential
 */
export async function testToken(data: TestTokenRequest): Promise<TestTokenResponse> {
  const response = await api.post<TestTokenResponse>('/api/credentials/test', {
    credential: data.token,
    credential_type: data.token_type
  })
  return response.data
}
