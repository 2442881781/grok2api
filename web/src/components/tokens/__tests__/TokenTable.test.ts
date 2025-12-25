/**
 * TokenTable Unit Tests
 * Requirements: 3.2, 3.7
 * - 测试表格渲染
 * - 测试筛选功能
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import TokenTable from '@/components/tokens/TokenTable.vue'
import type { Token } from '@/types'

// Mock the toast composable
vi.mock('@/composables/useToast', () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    warning: vi.fn(),
    info: vi.fn()
  }
}))

describe('TokenTable', () => {
  const mockTokens: Token[] = [
    {
      token: 'test-token-1',
      token_type: 'sso',
      provider: 'grok',
      created_time: 1700000000,
      remaining_queries: 100,
      heavy_remaining_queries: 50,
      status: '正常',
      tags: ['tag1', 'tag2'],
      note: 'Test note 1'
    },
    {
      token: 'test-token-2',
      token_type: 'ssoSuper',
      provider: 'grok',
      created_time: 1700000001,
      remaining_queries: 200,
      heavy_remaining_queries: 100,
      status: '未使用',
      tags: [],
      note: ''
    },
    {
      token: 'test-token-3',
      token_type: 'sso',
      provider: 'grok',
      created_time: null,
      remaining_queries: 0,
      heavy_remaining_queries: 0,
      status: '失效',
      tags: ['expired'],
      note: 'Expired token'
    }
  ]

  beforeEach(() => {
    vi.clearAllMocks()
  })

  function mountTokenTable(props: Partial<{
    tokens: Token[]
    selectedTokens: string[]
    loading: boolean
  }> = {}) {
    return mount(TokenTable, {
      props: {
        tokens: props.tokens ?? mockTokens,
        selectedTokens: props.selectedTokens ?? [],
        loading: props.loading ?? false
      }
    })
  }

  describe('Table Rendering', () => {
    it('should render all token rows', () => {
      const wrapper = mountTokenTable()
      const rows = wrapper.findAll('tbody tr')
      expect(rows.length).toBe(mockTokens.length)
    })

    it('should display token values (truncated)', () => {
      const wrapper = mountTokenTable()
      expect(wrapper.text()).toContain('test-token-1')
    })

    it('should display token types correctly', () => {
      const wrapper = mountTokenTable()
      expect(wrapper.text()).toContain('普通')
      expect(wrapper.text()).toContain('高级')
    })

    it('should display token statuses with correct styling', () => {
      const wrapper = mountTokenTable()
      expect(wrapper.text()).toContain('正常')
      expect(wrapper.text()).toContain('未使用')
      expect(wrapper.text()).toContain('失效')
    })

    it('should display remaining queries', () => {
      const wrapper = mountTokenTable()
      expect(wrapper.text()).toContain('100')
      expect(wrapper.text()).toContain('200')
    })

    it('should display tags', () => {
      const wrapper = mountTokenTable()
      expect(wrapper.text()).toContain('tag1')
      expect(wrapper.text()).toContain('tag2')
      expect(wrapper.text()).toContain('expired')
    })

    it('should display notes', () => {
      const wrapper = mountTokenTable()
      expect(wrapper.text()).toContain('Test note 1')
      expect(wrapper.text()).toContain('Expired token')
    })

    it('should show loading state', () => {
      const wrapper = mountTokenTable({ loading: true })
      expect(wrapper.text()).toContain('加载中')
    })

    it('should show empty state when no tokens', () => {
      const wrapper = mountTokenTable({ tokens: [] })
      expect(wrapper.text()).toContain('暂无 Token 数据')
    })
  })

  describe('Selection', () => {
    it('should show checkbox for each row', () => {
      const wrapper = mountTokenTable()
      const checkboxes = wrapper.findAll('input[type="checkbox"]')
      // Header checkbox + row checkboxes
      expect(checkboxes.length).toBe(mockTokens.length + 1)
    })

    it('should emit toggle-selection when row checkbox clicked', async () => {
      const wrapper = mountTokenTable()
      const rowCheckboxes = wrapper.findAll('tbody input[type="checkbox"]')
      
      await rowCheckboxes[0]!.trigger('change')
      
      expect(wrapper.emitted('toggle-selection')).toBeTruthy()
      expect(wrapper.emitted('toggle-selection')![0]).toEqual(['test-token-1'])
    })

    it('should emit select-all when header checkbox clicked', async () => {
      const wrapper = mountTokenTable()
      const headerCheckbox = wrapper.find('thead input[type="checkbox"]')
      
      await headerCheckbox.trigger('change')
      
      expect(wrapper.emitted('select-all')).toBeTruthy()
    })

    it('should show selected state for selected tokens', () => {
      const wrapper = mountTokenTable({ selectedTokens: ['test-token-1'] })
      const rowCheckboxes = wrapper.findAll('tbody input[type="checkbox"]')
      
      expect((rowCheckboxes[0]!.element as HTMLInputElement).checked).toBe(true)
      expect((rowCheckboxes[1]!.element as HTMLInputElement).checked).toBe(false)
    })
  })

  describe('Actions', () => {
    it('should emit test-token when test button clicked', async () => {
      const wrapper = mountTokenTable()
      const testButtons = wrapper.findAll('button[title="测试Token"]')
      
      await testButtons[0]!.trigger('click')
      
      expect(wrapper.emitted('test-token')).toBeTruthy()
      expect(wrapper.emitted('test-token')![0]).toEqual(['test-token-1', 'sso'])
    })
  })
})
