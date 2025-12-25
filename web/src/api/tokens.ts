/**
 * Token 管理 API
 * Requirements: 7.1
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
 */
export async function getTokens(): Promise<Token[]> {
  const response = await api.get<TokenListResponse>('/api/tokens')
  return response.data.data || []
}

/**
 * 获取 Token 统计信息
 */
export async function getTokenStats(): Promise<TokenStatsResponse['data']> {
  const response = await api.get<TokenStatsResponse>('/api/stats')
  return response.data.data!
}

/**
 * 添加 Token
 */
export async function addTokens(data: AddTokensRequest): Promise<AddTokensResponse> {
  const response = await api.post<AddTokensResponse>('/api/tokens/add', data)
  return response.data
}

/**
 * 删除 Token
 */
export async function deleteTokens(data: DeleteTokensRequest): Promise<DeleteTokensResponse> {
  const response = await api.post<DeleteTokensResponse>('/api/tokens/delete', data)
  return response.data
}

/**
 * 更新 Token 标签
 */
export async function updateTags(data: UpdateTagsRequest): Promise<UpdateTagsResponse> {
  const response = await api.post<UpdateTagsResponse>('/api/tokens/tags', data)
  return response.data
}

/**
 * 更新 Token 备注
 */
export async function updateNote(data: UpdateNoteRequest): Promise<UpdateNoteResponse> {
  const response = await api.post<UpdateNoteResponse>('/api/tokens/note', data)
  return response.data
}

/**
 * 更新 Token 值
 */
export async function updateTokenValue(data: { old_token: string; new_token: string; token_type: string }): Promise<{ success: boolean; message: string; new_token?: string }> {
  const response = await api.post<{ success: boolean; message: string; new_token?: string }>('/api/tokens/update', data)
  return response.data
}

/**
 * 测试 Token 有效性
 */
export async function testToken(data: TestTokenRequest): Promise<TestTokenResponse> {
  const response = await api.post<TestTokenResponse>('/api/tokens/test', data)
  return response.data
}
