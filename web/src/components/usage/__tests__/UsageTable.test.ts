/**
 * UsageTable Unit Tests
 * Requirements: 3.3
 * - 测试表格渲染
 * - 测试分页功能
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import UsageTable from '@/components/usage/UsageTable.vue'
import type { UsageRecord } from '@/types'

describe('UsageTable', () => {
  const mockRecords: UsageRecord[] = [
    {
      id: 'record-1',
      timestamp: '2025-12-25T10:30:00Z',
      model: 'grok-4',
      prompt_tokens: 150,
      completion_tokens: 200,
      total_tokens: 350,
      request_id: 'req-123'
    },
    {
      id: 'record-2',
      timestamp: '2025-12-25T11:00:00Z',
      model: 'claude-3',
      prompt_tokens: 300,
      completion_tokens: 400,
      total_tokens: 700,
      request_id: 'req-456'
    },
    {
      id: 'record-3',
      timestamp: '2025-12-25T11:30:00Z',
      model: 'gpt-4',
      prompt_tokens: 500,
      completion_tokens: 600,
      total_tokens: 1100
    }
  ]

  beforeEach(() => {
    vi.clearAllMocks()
  })

  function mountUsageTable(props: Partial<{
    records: UsageRecord[]
    loading: boolean
    total: number
    page: number
    pageSize: number
  }> = {}) {
    return mount(UsageTable, {
      props: {
        records: props.records ?? mockRecords,
        loading: props.loading ?? false,
        total: props.total ?? 100,
        page: props.page ?? 1,
        pageSize: props.pageSize ?? 50
      }
    })
  }

  describe('Table Rendering', () => {
    it('should render all record rows', () => {
      const wrapper = mountUsageTable()
      const rows = wrapper.findAll('tbody tr')
      expect(rows.length).toBe(mockRecords.length)
    })

    it('should display column headers', () => {
      const wrapper = mountUsageTable()
      expect(wrapper.text()).toContain('时间')
      expect(wrapper.text()).toContain('模型')
      expect(wrapper.text()).toContain('Prompt Tokens')
      expect(wrapper.text()).toContain('Completion Tokens')
      expect(wrapper.text()).toContain('Total Tokens')
      expect(wrapper.text()).toContain('Request ID')
    })

    it('should display model names', () => {
      const wrapper = mountUsageTable()
      expect(wrapper.text()).toContain('grok-4')
      expect(wrapper.text()).toContain('claude-3')
      expect(wrapper.text()).toContain('gpt-4')
    })

    it('should display token values', () => {
      const wrapper = mountUsageTable()
      expect(wrapper.text()).toContain('150')
      expect(wrapper.text()).toContain('200')
      expect(wrapper.text()).toContain('350')
    })

    it('should display request IDs', () => {
      const wrapper = mountUsageTable()
      expect(wrapper.text()).toContain('req-123')
      expect(wrapper.text()).toContain('req-456')
    })

    it('should show dash for missing request ID', () => {
      const wrapper = mountUsageTable()
      // record-3 has no request_id
      const rows = wrapper.findAll('tbody tr')
      expect(rows[2]!.text()).toContain('-')
    })

    it('should show loading state', () => {
      const wrapper = mountUsageTable({ loading: true })
      expect(wrapper.text()).toContain('加载中')
    })

    it('should show empty state when no records', () => {
      const wrapper = mountUsageTable({ records: [] })
      expect(wrapper.text()).toContain('暂无用量记录')
    })
  })

  describe('Pagination', () => {
    it('should display total record count', () => {
      const wrapper = mountUsageTable({ total: 100 })
      expect(wrapper.text()).toContain('共 100 条记录')
    })

    it('should display page size selector', () => {
      const wrapper = mountUsageTable()
      const select = wrapper.find('select')
      expect(select.exists()).toBe(true)
    })

    it('should emit update:page when page button clicked', async () => {
      const wrapper = mountUsageTable({ total: 100, page: 1, pageSize: 10 })
      const pageButtons = wrapper.findAll('button')
      
      // Find page 2 button
      const page2Button = pageButtons.find(btn => btn.text() === '2')
      if (page2Button) {
        await page2Button.trigger('click')
        expect(wrapper.emitted('update:page')).toBeTruthy()
        expect(wrapper.emitted('update:page')![0]).toEqual([2])
      }
    })

    it('should emit update:pageSize when page size changed', async () => {
      const wrapper = mountUsageTable()
      const select = wrapper.find('select')
      
      await select.setValue('20')
      
      expect(wrapper.emitted('update:pageSize')).toBeTruthy()
      expect(wrapper.emitted('update:pageSize')![0]).toEqual([20])
    })

    it('should disable prev buttons on first page', () => {
      const wrapper = mountUsageTable({ page: 1, total: 100, pageSize: 10 })
      const buttons = wrapper.findAll('button')
      
      // First two buttons should be disabled (first page, prev page)
      expect((buttons[0]!.element as HTMLButtonElement).disabled).toBe(true)
      expect((buttons[1]!.element as HTMLButtonElement).disabled).toBe(true)
    })

    it('should disable next buttons on last page', () => {
      const wrapper = mountUsageTable({ page: 10, total: 100, pageSize: 10 })
      const buttons = wrapper.findAll('button')
      
      // Last two buttons should be disabled (next page, last page)
      const lastIndex = buttons.length - 1
      expect((buttons[lastIndex]!.element as HTMLButtonElement).disabled).toBe(true)
      expect((buttons[lastIndex - 1]!.element as HTMLButtonElement).disabled).toBe(true)
    })

    it('should highlight current page', () => {
      const wrapper = mountUsageTable({ page: 3, total: 100, pageSize: 10 })
      const buttons = wrapper.findAll('button')
      
      // Find page 3 button and check it has primary styling
      const page3Button = buttons.find(btn => btn.text() === '3')
      expect(page3Button?.classes()).toContain('bg-primary')
    })
  })
})
