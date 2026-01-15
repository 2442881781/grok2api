/**
 * Models API - 模型管理接口
 */

import api from './index'
import type { ModelInfo, ProviderInfo, ModelsResponse, ProvidersResponse } from '@/types/model'

/**
 * 获取所有模型列表（管理接口，使用会话认证）
 */
export async function getModels(): Promise<ModelInfo[]> {
  const response = await api.get<ModelsResponse>('/api/models')
  return response.data.data || []
}

/**
 * 获取单个模型信息
 */
export async function getModel(modelId: string): Promise<ModelInfo | null> {
  try {
    const response = await api.get<ModelInfo>(`/api/models/${encodeURIComponent(modelId)}`)
    return response.data
  } catch {
    return null
  }
}

/**
 * 获取所有 Provider 列表
 */
export async function getProviders(): Promise<ProviderInfo[]> {
  const response = await api.get<ProvidersResponse>('/api/providers')
  return response.data.data || []
}

/**
 * 启用 Provider
 */
export async function enableProvider(name: string): Promise<{ success: boolean; message?: string }> {
  const response = await api.post<{ success: boolean; message?: string }>(`/api/providers/${name}/enable`)
  return response.data
}

/**
 * 禁用 Provider
 */
export async function disableProvider(name: string): Promise<{ success: boolean; message?: string }> {
  const response = await api.post<{ success: boolean; message?: string }>(`/api/providers/${name}/disable`)
  return response.data
}

// ==================== 模型功能配置 API ====================

/**
 * 功能配置 Schema 项
 */
export interface FeatureSchemaOption {
  value: string
  label: string
}

export interface FeatureSchemaItem {
  type: 'boolean' | 'select'
  title: string
  description: string
  default: string | boolean
  options?: FeatureSchemaOption[]
  icon?: string
}

export interface FeatureSchemaResponse {
  success: boolean
  data: {
    has_features: boolean
    supported_features: string[]
    schema: Record<string, FeatureSchemaItem>
  }
}

/**
 * 功能配置值
 */
export interface ModelFeatureConfig {
  tool_mode?: string  // 'none', 'google_search', 'code_execution'
  thinking_level?: string
  media_resolution?: string
  // 分类别安全设置
  safety_hate_speech?: string
  safety_dangerous_content?: string
  safety_harassment?: string
  safety_sexually_explicit?: string
  safety_block_method?: string
  // 其他
  context_caching_enabled?: boolean
}

export interface FeatureConfigResponse {
  success: boolean
  data: ModelFeatureConfig
}

/**
 * 获取模型功能配置 Schema
 */
export async function getModelFeatureSchema(modelId: string): Promise<FeatureSchemaResponse['data']> {
  const response = await api.get<FeatureSchemaResponse>(`/api/model-features/${encodeURIComponent(modelId)}/schema`)
  return response.data.data
}

/**
 * 获取模型当前功能配置
 */
export async function getModelFeatures(modelId: string): Promise<ModelFeatureConfig> {
  const response = await api.get<FeatureConfigResponse>(`/api/model-features/${encodeURIComponent(modelId)}`)
  return response.data.data
}

/**
 * 更新模型功能配置
 */
export async function updateModelFeatures(modelId: string, config: ModelFeatureConfig): Promise<{ success: boolean; message?: string }> {
  const response = await api.put<{ success: boolean; message?: string }>(`/api/model-features/${encodeURIComponent(modelId)}`, config)
  return response.data
}
