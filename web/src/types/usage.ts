/**
 * 用量统计相关类型定义
 * Requirements: 2.1, 2.2
 */

/** 单条用量记录 */
export interface UsageRecord {
  id: string
  timestamp: string
  model: string
  prompt_tokens: number
  completion_tokens: number
  total_tokens: number
  request_id?: string
}

/** 按模型分组的用量统计 */
export interface ModelUsageStats {
  prompt_tokens: number
  completion_tokens: number
  total_tokens: number
  requests: number
}

/** 按日期分组的用量统计 */
export interface DateUsageStats {
  prompt_tokens: number
  completion_tokens: number
  total_tokens: number
  requests: number
}

/** 用量汇总 */
export interface UsageSummary {
  total_prompt_tokens: number
  total_completion_tokens: number
  total_tokens: number
  total_requests: number
  by_model: Record<string, ModelUsageStats>
  by_date: Record<string, DateUsageStats>
}

/** 用量筛选条件 */
export interface UsageFilters {
  startDate: string | null
  endDate: string | null
  model: string | null
  provider: string | null
}

/** 用量分页参数 */
export interface UsagePagination {
  page: number
  pageSize: number
}

/** 用量记录查询参数 */
export interface UsageRecordsParams extends UsageFilters, UsagePagination {}

/** 用量汇总查询参数 */
export interface UsageSummaryParams extends UsageFilters {}

/** 清除用量记录参数 */
export interface ClearUsageParams {
  beforeDate?: string
}

/** 用量汇总响应 */
export interface UsageSummaryResponse {
  success: boolean
  data?: UsageSummary
  message?: string
}

/** 用量记录响应 */
export interface UsageRecordsResponse {
  success: boolean
  data?: {
    records: UsageRecord[]
    total: number
    page: number
    page_size: number
  }
  message?: string
}

/** 清除用量记录响应 */
export interface ClearUsageResponse {
  success: boolean
  deleted_count?: number
  message?: string
}

/** 用量 Store 状态 */
export interface UsageState {
  summary: UsageSummary | null
  records: UsageRecord[]
  total: number
  loading: boolean
  lastRefresh: Date | null
  filters: UsageFilters
  pagination: UsagePagination
}
