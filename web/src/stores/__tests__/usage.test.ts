/**
 * Unit Tests: Usage Store
 * Tests state management logic for usage statistics
 * Requirements: 3.6
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { useUsageStore } from '../usage'
import type { UsageSummary, UsageRecord } from '@/types'

// Mock the API module
vi.mock('@/api/usage', () => ({
  getUsageSummary: vi.fn(),
  getUsageRecords: vi.fn(),
  clearUsageRecords: vi.fn()
}))

import * as usageApi from '@/api/usage'

const mockSummary: UsageSummary = {
  total_prompt_tokens: 1000,
  total_completion_tokens: 500,
  total_tokens: 1500,
  total_requests: 10,
  by_model: {
    'openai/gpt-4': {
      prompt_tokens: 600,
      completion_tokens: 300,
      total_tokens: 900,
      requests: 6
    },
    'claude/claude-3': {
      prompt_tokens: 400,
      completion_tokens: 200,
      total_tokens: 600,
      requests: 4
    }
  },
  by_date: {
    '2025-12-24': {
      prompt_tokens: 400,
      completion_tokens: 200,
      total_tokens: 600,
      requests: 4
    },
    '2025-12-25': {
      prompt_tokens: 600,
      completion_tokens: 300,
      total_tokens: 900,
      requests: 6
    }
  }
}

const mockRecords: UsageRecord[] = [
  {
    id: '1',
    timestamp: '2025-12-25T10:00:00Z',
    model: 'grok-4',
    prompt_tokens: 100,
    completion_tokens: 50,
    total_tokens: 150,
    request_id: 'req-1'
  },
  {
    id: '2',
    timestamp: '2025-12-25T11:00:00Z',
    model: 'gpt-4',
    prompt_tokens: 200,
    completion_tokens: 100,
    total_tokens: 300,
    request_id: 'req-2'
  }
]

describe('Usage Store', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  describe('Initial State', () => {
    it('should have correct initial state', () => {
      const store = useUsageStore()

      expect(store.summary).toBeNull()
      expect(store.records).toEqual([])
      expect(store.total).toBe(0)
      expect(store.loading).toBe(false)
      expect(store.lastRefresh).toBeNull()
      expect(store.filters).toEqual({
        startDate: null,
        endDate: null,
        model: null,
        provider: null
      })
      expect(store.pagination).toEqual({
        page: 1,
        pageSize: 50
      })
    })
  })

  describe('Getters', () => {
    it('should compute availableModels from summary', () => {
      const store = useUsageStore()
      store.summary = mockSummary

      expect(store.availableModels).toEqual(['claude/claude-3', 'openai/gpt-4'])
    })

    it('should return empty array for availableModels when no summary', () => {
      const store = useUsageStore()
      expect(store.availableModels).toEqual([])
    })

    it('should compute availableProviders from summary', () => {
      const store = useUsageStore()
      store.summary = mockSummary

      expect(store.availableProviders).toEqual(['claude', 'openai'])
    })

    it('should return empty array for availableProviders when no summary', () => {
      const store = useUsageStore()
      expect(store.availableProviders).toEqual([])
    })

    it('should compute dailyUsageData sorted by date', () => {
      const store = useUsageStore()
      store.summary = mockSummary

      expect(store.dailyUsageData).toEqual([
        { date: '2025-12-24', tokens: 600 },
        { date: '2025-12-25', tokens: 900 }
      ])
    })

    it('should compute modelUsageData sorted by tokens descending', () => {
      const store = useUsageStore()
      store.summary = mockSummary

      expect(store.modelUsageData).toEqual([
        { model: 'openai/gpt-4', tokens: 900 },
        { model: 'claude/claude-3', tokens: 600 }
      ])
    })

    it('should compute hasData correctly', () => {
      const store = useUsageStore()

      expect(store.hasData).toBe(false)

      store.summary = mockSummary
      expect(store.hasData).toBe(true)

      store.summary = { ...mockSummary, total_requests: 0 }
      expect(store.hasData).toBe(false)
    })

    it('should compute totalPages correctly', () => {
      const store = useUsageStore()
      store.total = 120
      store.pagination.pageSize = 50

      expect(store.totalPages).toBe(3)
    })
  })

  describe('Actions - fetchSummary', () => {
    it('should fetch and store summary', async () => {
      const store = useUsageStore()
      vi.mocked(usageApi.getUsageSummary).mockResolvedValue(mockSummary)

      await store.fetchSummary()

      expect(usageApi.getUsageSummary).toHaveBeenCalledWith({
        startDate: null,
        endDate: null,
        model: null,
        provider: null
      })
      expect(store.summary).toEqual(mockSummary)
      expect(store.lastRefresh).toBeInstanceOf(Date)
    })

    it('should pass filters to API', async () => {
      const store = useUsageStore()
      vi.mocked(usageApi.getUsageSummary).mockResolvedValue(mockSummary)

      store.setFilters({
        startDate: '2025-12-01',
        endDate: '2025-12-31',
        model: 'openai/gpt-4',
        provider: 'openai'
      })

      await store.fetchSummary()

      expect(usageApi.getUsageSummary).toHaveBeenCalledWith({
        startDate: '2025-12-01',
        endDate: '2025-12-31',
        model: 'openai/gpt-4',
        provider: 'openai'
      })
    })

    it('should set loading state during fetch', async () => {
      const store = useUsageStore()
      let loadingDuringFetch = false

      vi.mocked(usageApi.getUsageSummary).mockImplementation(async () => {
        loadingDuringFetch = store.loading
        return mockSummary
      })

      await store.fetchSummary()

      expect(loadingDuringFetch).toBe(true)
      expect(store.loading).toBe(false)
    })
  })

  describe('Actions - fetchRecords', () => {
    it('should fetch and store records', async () => {
      const store = useUsageStore()
      vi.mocked(usageApi.getUsageRecords).mockResolvedValue({
        records: mockRecords,
        total: 100,
        page: 1,
        pageSize: 50
      })

      await store.fetchRecords()

      expect(usageApi.getUsageRecords).toHaveBeenCalledWith({
        startDate: null,
        endDate: null,
        model: null,
        provider: null,
        page: 1,
        pageSize: 50
      })
      expect(store.records).toEqual(mockRecords)
      expect(store.total).toBe(100)
    })

    it('should pass pagination to API', async () => {
      const store = useUsageStore()
      vi.mocked(usageApi.getUsageRecords).mockResolvedValue({
        records: mockRecords,
        total: 100,
        page: 2,
        pageSize: 20
      })

      // Set page size first (which resets page to 1), then set page
      store.setPageSize(20)
      store.setPage(2)

      await store.fetchRecords()

      expect(usageApi.getUsageRecords).toHaveBeenCalledWith({
        startDate: null,
        endDate: null,
        model: null,
        provider: null,
        page: 2,
        pageSize: 20
      })
    })
  })

  describe('Actions - clearRecords', () => {
    it('should clear records and refresh data', async () => {
      const store = useUsageStore()
      vi.mocked(usageApi.clearUsageRecords).mockResolvedValue(5)
      vi.mocked(usageApi.getUsageSummary).mockResolvedValue(mockSummary)
      vi.mocked(usageApi.getUsageRecords).mockResolvedValue({
        records: [],
        total: 0,
        page: 1,
        pageSize: 50
      })

      const deletedCount = await store.clearRecords('2025-12-01')

      expect(usageApi.clearUsageRecords).toHaveBeenCalledWith({ beforeDate: '2025-12-01' })
      expect(deletedCount).toBe(5)
    })
  })

  describe('Actions - setFilters', () => {
    it('should update filters and reset page', () => {
      const store = useUsageStore()
      store.pagination.page = 5

      store.setFilters({ startDate: '2025-12-01' })

      expect(store.filters.startDate).toBe('2025-12-01')
      expect(store.pagination.page).toBe(1)
    })

    it('should merge filters', () => {
      const store = useUsageStore()
      store.setFilters({ startDate: '2025-12-01' })
      store.setFilters({ model: 'openai/gpt-4' })

      expect(store.filters).toEqual({
        startDate: '2025-12-01',
        endDate: null,
        model: 'openai/gpt-4',
        provider: null
      })
    })
  })

  describe('Actions - resetFilters', () => {
    it('should reset all filters and page', () => {
      const store = useUsageStore()
      store.setFilters({
        startDate: '2025-12-01',
        endDate: '2025-12-31',
        model: 'openai/gpt-4',
        provider: 'openai'
      })
      store.pagination.page = 5

      store.resetFilters()

      expect(store.filters).toEqual({
        startDate: null,
        endDate: null,
        model: null,
        provider: null
      })
      expect(store.pagination.page).toBe(1)
    })
  })

  describe('Actions - pagination', () => {
    it('should set page', () => {
      const store = useUsageStore()
      store.setPage(3)
      expect(store.pagination.page).toBe(3)
    })

    it('should set page size and reset page', () => {
      const store = useUsageStore()
      store.pagination.page = 5
      store.setPageSize(20)

      expect(store.pagination.pageSize).toBe(20)
      expect(store.pagination.page).toBe(1)
    })
  })

  describe('Actions - reset', () => {
    it('should reset all state to initial values', () => {
      const store = useUsageStore()

      // Set some state
      store.summary = mockSummary
      store.records = mockRecords
      store.total = 100
      store.loading = true
      store.lastRefresh = new Date()
      store.setFilters({ startDate: '2025-12-01', model: 'openai/gpt-4', provider: 'openai' })
      store.setPage(5)

      // Reset
      store.reset()

      // Verify all state is reset
      expect(store.summary).toBeNull()
      expect(store.records).toEqual([])
      expect(store.total).toBe(0)
      expect(store.loading).toBe(false)
      expect(store.lastRefresh).toBeNull()
      expect(store.filters).toEqual({
        startDate: null,
        endDate: null,
        model: null,
        provider: null
      })
      expect(store.pagination).toEqual({
        page: 1,
        pageSize: 50
      })
    })
  })
})
