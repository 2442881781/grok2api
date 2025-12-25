/**
 * 用量统计 API
 * Requirements: 2.1, 2.2, 5.1
 */

import api from './index'
import type {
  UsageSummaryParams,
  UsageRecordsParams,
  ClearUsageParams,
  UsageSummaryResponse,
  UsageRecordsResponse,
  ClearUsageResponse,
  UsageSummary,
  UsageRecord
} from '@/types'

/**
 * 获取用量汇总
 * GET /api/usage/summary
 */
export async function getUsageSummary(params?: UsageSummaryParams): Promise<UsageSummary> {
  const queryParams: Record<string, string> = {}
  
  if (params?.startDate) {
    queryParams.start_date = params.startDate
  }
  if (params?.endDate) {
    queryParams.end_date = params.endDate
  }
  if (params?.model) {
    queryParams.model = params.model
  }
  if (params?.provider) {
    queryParams.provider = params.provider
  }
  
  const response = await api.get<UsageSummaryResponse>('/api/usage/summary', {
    params: queryParams
  })
  
  if (!response.data.success || !response.data.data) {
    throw new Error(response.data.message || 'Failed to fetch usage summary')
  }
  
  return response.data.data
}

/**
 * 获取用量记录（分页）
 * GET /api/usage/records
 */
export async function getUsageRecords(params?: Partial<UsageRecordsParams>): Promise<{
  records: UsageRecord[]
  total: number
  page: number
  pageSize: number
}> {
  const queryParams: Record<string, string | number> = {
    page: params?.page ?? 1,
    page_size: params?.pageSize ?? 50
  }
  
  if (params?.startDate) {
    queryParams.start_date = params.startDate
  }
  if (params?.endDate) {
    queryParams.end_date = params.endDate
  }
  if (params?.model) {
    queryParams.model = params.model
  }
  if (params?.provider) {
    queryParams.provider = params.provider
  }
  
  const response = await api.get<UsageRecordsResponse>('/api/usage/records', {
    params: queryParams
  })
  
  if (!response.data.success || !response.data.data) {
    throw new Error(response.data.message || 'Failed to fetch usage records')
  }
  
  return {
    records: response.data.data.records,
    total: response.data.data.total,
    page: response.data.data.page,
    pageSize: response.data.data.page_size
  }
}

/**
 * 清除用量记录
 * DELETE /api/usage/clear
 */
export async function clearUsageRecords(params?: ClearUsageParams): Promise<number> {
  const queryParams: Record<string, string> = {}
  
  if (params?.beforeDate) {
    queryParams.before_date = params.beforeDate
  }
  
  const response = await api.delete<ClearUsageResponse>('/api/usage/clear', {
    params: queryParams
  })
  
  if (!response.data.success) {
    throw new Error(response.data.message || 'Failed to clear usage records')
  }
  
  return response.data.deleted_count ?? 0
}
