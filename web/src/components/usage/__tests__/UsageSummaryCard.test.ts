/**
 * UsageSummaryCard Unit Tests
 * Requirements: 3.2
 * - 测试汇总卡片渲染
 */

import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import UsageSummaryCard from '@/components/usage/UsageSummaryCard.vue'
import type { UsageSummary } from '@/types'

describe('UsageSummaryCard', () => {
  const mockSummary: UsageSummary = {
    total_prompt_tokens: 15000,
    total_completion_tokens: 25000,
    total_tokens: 40000,
    total_requests: 150,
    by_model: {
      'grok-4': {
        prompt_tokens: 10000,
        completion_tokens: 15000,
        total_tokens: 25000,
        requests: 100
      }
    },
    by_date: {
      '2025-12-25': {
        prompt_tokens: 5000,
        completion_tokens: 10000,
        total_tokens: 15000,
        requests: 50
      }
    }
  }

  function mountUsageSummaryCard(props: Partial<{
    summary: UsageSummary | null
    loading: boolean
  }> = {}) {
    return mount(UsageSummaryCard, {
      props: {
        summary: props.summary ?? mockSummary,
        loading: props.loading ?? false
      }
    })
  }

  describe('Rendering', () => {
    it('should render all stat cards', () => {
      const wrapper = mountUsageSummaryCard()
      expect(wrapper.text()).toContain('Prompt Tokens')
      expect(wrapper.text()).toContain('Completion Tokens')
      expect(wrapper.text()).toContain('Total Tokens')
      expect(wrapper.text()).toContain('请求次数')
    })

    it('should display correct token values', () => {
      const wrapper = mountUsageSummaryCard()
      expect(wrapper.text()).toContain('15.0K')  // 15000 formatted
      expect(wrapper.text()).toContain('25.0K')  // 25000 formatted
      expect(wrapper.text()).toContain('40.0K')  // 40000 formatted
      expect(wrapper.text()).toContain('150')  // requests
    })

    it('should display descriptions', () => {
      const wrapper = mountUsageSummaryCard()
      expect(wrapper.text()).toContain('输入 Token 总数')
      expect(wrapper.text()).toContain('输出 Token 总数')
      expect(wrapper.text()).toContain('Token 总计')
      expect(wrapper.text()).toContain('API 调用总次数')
    })
  })

  describe('Loading State', () => {
    it('should show loading skeleton when loading', () => {
      const wrapper = mountUsageSummaryCard({ loading: true })
      const skeletons = wrapper.findAll('.animate-pulse')
      expect(skeletons.length).toBeGreaterThan(0)
    })

    it('should not show values when loading', () => {
      const wrapper = mountUsageSummaryCard({ loading: true })
      // Values should not be visible during loading
      expect(wrapper.findAll('h3').length).toBe(0)
    })
  })

  describe('Null Summary', () => {
    it('should display zero values when summary is null', () => {
      const wrapper = mount(UsageSummaryCard, {
        props: {
          summary: null,
          loading: false
        }
      })
      // Should show 0 for all values
      const values = wrapper.findAll('h3')
      values.forEach(value => {
        expect(value.text()).toBe('0')
      })
    })
  })

  describe('Number Formatting', () => {
    it('should format large numbers with K suffix', () => {
      const wrapper = mountUsageSummaryCard({
        summary: {
          ...mockSummary,
          total_tokens: 5500
        }
      })
      expect(wrapper.text()).toContain('5.5K')
    })

    it('should format very large numbers with M suffix', () => {
      const wrapper = mountUsageSummaryCard({
        summary: {
          ...mockSummary,
          total_tokens: 1500000
        }
      })
      expect(wrapper.text()).toContain('1.50M')
    })

    it('should display small numbers without suffix', () => {
      const wrapper = mountUsageSummaryCard({
        summary: {
          ...mockSummary,
          total_requests: 50
        }
      })
      expect(wrapper.text()).toContain('50')
    })
  })
})
