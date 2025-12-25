/**
 * Provider 相关类型定义
 * Requirements: 9.1, 9.2
 */

/** Provider 能力 */
export type ProviderCapability = 'chat' | 'vision' | 'image_generation' | 'video_generation' | 'reasoning' | 'streaming'

/** 模型信息 */
export interface ModelInfo {
  id: string
  name: string
  capabilities: ProviderCapability[]
  max_tokens: number
  is_default: boolean
}

/** Provider 信息 */
export interface ProviderInfo {
  name: string
  display_name: string
  enabled: boolean
  models_count: number
  models: ModelInfo[]
  config_only?: boolean
}

/** JSON Schema 属性定义 */
export interface SchemaProperty {
  type: 'string' | 'boolean' | 'integer' | 'number'
  title: string
  default?: string | boolean | number
  format?: 'password'
}

/** Provider 配置 Schema */
export interface ProviderConfigSchema {
  type: 'object'
  properties: Record<string, SchemaProperty>
  required?: string[]
}

/** Provider 配置详情 */
export interface ProviderConfigDetail {
  name: string
  display_name: string
  enabled: boolean
  config_schema: ProviderConfigSchema
  current_config: Record<string, unknown>
}

/** Provider 列表响应 */
export interface ProvidersListResponse {
  success: boolean
  data: ProviderInfo[]
}

/** Provider 配置响应 */
export interface ProviderConfigResponse {
  success: boolean
  data: ProviderConfigDetail
}

/** 更新 Provider 配置请求 */
export interface UpdateProviderConfigRequest {
  config: Record<string, unknown>
}

/** 切换 Provider 状态请求 */
export interface ToggleProviderRequest {
  enabled: boolean
}
