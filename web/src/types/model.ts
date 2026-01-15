/**
 * Model Types - 模型管理类型定义
 */

/** 模型能力 */
export type ModelCapability = 'chat' | 'vision' | 'image_generation' | 'video_generation' | 'reasoning' | 'streaming'

/** 模型信息 */
export interface ModelInfo {
  id: string                    // 完整模型ID (provider/model)
  name: string                  // 显示名称
  provider: string              // Provider 名称
  provider_display: string      // Provider 显示名称
  capabilities: ModelCapability[]
  max_tokens: number
  context_window: number
  is_default: boolean
}

/** Provider 信息 */
export interface ProviderInfo {
  name: string                  // Provider 唯一标识
  display_name: string          // 显示名称
  enabled: boolean              // 是否启用
  model_count: number           // 模型数量
  credential_count: number      // 凭证数量
}

/** 模型列表响应 */
export interface ModelsResponse {
  object: string
  data: ModelInfo[]
}

/** Provider 列表响应 */
export interface ProvidersResponse {
  success: boolean
  data: ProviderInfo[]
}

/** 模型筛选条件 */
export interface ModelFilters {
  provider: string              // 'all' 或 provider name
  search: string                // 搜索关键词
}
