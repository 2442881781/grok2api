/**
 * 配置相关类型定义
 * Requirements: 7.1
 */

/** 日志级别 */
export type LogLevel = 'DEBUG' | 'INFO' | 'WARNING' | 'ERROR'

/** 图片模式 */
export type ImageMode = 'url' | 'base64'

/** 全局配置 */
export interface GlobalConfig {
  admin_username: string
  admin_password?: string
  log_level: LogLevel
  image_mode: ImageMode
  base_url: string
  image_cache_max_size: number
  video_cache_max_size: number
}

/** Grok 配置 */
export interface GrokConfig {
  api_key: string
  x_statsig_id: string
  dynamic_statsig: boolean
  filtered_tags: string
  show_thinking: boolean
  temporary: boolean
  cf_clearance: string
  proxy_url: string
  proxy_pool_url: string
  proxy_pool_interval: number
  cache_proxy_url: string
  stream_first_response_timeout: number
  stream_chunk_timeout: number
  stream_total_timeout: number
  retry_status_codes: number[]
}

/** 缓存大小信息 */
export interface CacheSize {
  image_size: string
  video_size: string
  total_size: string
}

/** Settings Store 状态 */
export interface SettingsState {
  global: GlobalConfig | null
  grok: GrokConfig | null
  cache: CacheSize
  loading: boolean
}

/** 保存配置请求 */
export interface SaveSettingsRequest {
  global_config?: Partial<GlobalConfig>
  grok_config?: Partial<GrokConfig>
}
