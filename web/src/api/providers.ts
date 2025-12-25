/**
 * Provider 管理 API
 * Requirements: 9.1, 9.3, 9.4, 9.5
 */

import api from './index'
import type {
  ProviderInfo,
  ProviderConfigDetail,
  ProvidersListResponse,
  ProviderConfigResponse
} from '@/types'

/**
 * 获取所有 Provider 列表
 * Requirements: 9.1
 */
export async function getProviders(): Promise<ProviderInfo[]> {
  const response = await api.get<ProvidersListResponse>('/api/providers')
  return response.data.data
}

/**
 * 获取 Provider 配置详情
 * Requirements: 9.1
 */
export async function getProviderConfig(name: string): Promise<ProviderConfigDetail> {
  const response = await api.get<ProviderConfigResponse>(`/api/providers/${name}/config`)
  return response.data.data
}

/**
 * 更新 Provider 配置
 * Requirements: 9.5
 */
export async function updateProviderConfig(
  name: string, 
  config: Record<string, unknown>
): Promise<void> {
  await api.put(`/api/providers/${name}/config`, { config })
}

/**
 * 切换 Provider 启用状态
 * Requirements: 9.5
 */
export async function toggleProvider(name: string, enabled: boolean): Promise<void> {
  await api.post(`/api/providers/${name}/toggle`, { enabled })
}
