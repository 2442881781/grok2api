/**
 * TokenFilters Unit Tests
 * Requirements: 3.7
 * - 测试筛选功能
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import TokenFilters from '@/components/tokens/TokenFilters.vue'
import type { TokenFilters as TokenFiltersType } from '@/types'

describe('TokenFilters', () => {
  const defaultFilters: TokenFiltersType = {
    type: 'all',
    status: 'all',
    tag: '',
    provider: 'all'
  }

  const availableTags = ['tag1', 'tag2', 'production', 'test']

  beforeEach(() => {
    vi.clearAllMocks()
  })

  function mountTokenFilters(props: Partial<{
    filters: TokenFiltersType
    availableTags: string[]
  }> = {}) {
    return mount(TokenFilters, {
      props: {
        filters: props.filters ?? defaultFilters,
        availableTags: props.availableTags ?? availableTags
      }
    })
  }

  describe('Rendering', () => {
    it('should render type filter select', () => {
      const wrapper = mountTokenFilters()
      expect(wrapper.text()).toContain('类型')
    })

    it('should render status filter select', () => {
      const wrapper = mountTokenFilters()
      expect(wrapper.text()).toContain('状态')
    })

    it('should render tag filter select', () => {
      const wrapper = mountTokenFilters()
      expect(wrapper.text()).toContain('标签')
    })

    it('should display available tags in tag select', () => {
      const wrapper = mountTokenFilters()
      const tagSelect = wrapper.findAll('select')[2]
      const options = tagSelect!.findAll('option')
      
      // placeholder + "全部标签" + available tags
      expect(options.length).toBeGreaterThanOrEqual(availableTags.length + 1)
    })
  })

  describe('Filter Updates', () => {
    it('should emit update:filters when type changed', async () => {
      const wrapper = mountTokenFilters()
      const typeSelect = wrapper.findAll('select')[0]!
      
      await typeSelect.setValue('sso')
      
      expect(wrapper.emitted('update:filters')).toBeTruthy()
      expect(wrapper.emitted('update:filters')![0]).toEqual([{ type: 'sso' }])
    })

    it('should emit update:filters when status changed', async () => {
      const wrapper = mountTokenFilters()
      const statusSelect = wrapper.findAll('select')[1]!
      
      await statusSelect.setValue('正常')
      
      expect(wrapper.emitted('update:filters')).toBeTruthy()
      expect(wrapper.emitted('update:filters')![0]).toEqual([{ status: '正常' }])
    })

    it('should emit update:filters when tag changed', async () => {
      const wrapper = mountTokenFilters()
      const tagSelect = wrapper.findAll('select')[2]!
      
      await tagSelect.setValue('tag1')
      
      expect(wrapper.emitted('update:filters')).toBeTruthy()
      expect(wrapper.emitted('update:filters')![0]).toEqual([{ tag: 'tag1' }])
    })
  })

  describe('Current Filter Display', () => {
    it('should show current type filter value', () => {
      const wrapper = mountTokenFilters({
        filters: { ...defaultFilters, type: 'ssoSuper' }
      })
      const typeSelect = wrapper.findAll('select')[0]!
      
      expect((typeSelect.element as HTMLSelectElement).value).toBe('ssoSuper')
    })

    it('should show current status filter value', () => {
      const wrapper = mountTokenFilters({
        filters: { ...defaultFilters, status: '限流中' }
      })
      const statusSelect = wrapper.findAll('select')[1]!
      
      expect((statusSelect.element as HTMLSelectElement).value).toBe('限流中')
    })

    it('should show current tag filter value', () => {
      const wrapper = mountTokenFilters({
        filters: { ...defaultFilters, tag: 'production' }
      })
      const tagSelect = wrapper.findAll('select')[2]!
      
      expect((tagSelect.element as HTMLSelectElement).value).toBe('production')
    })
  })
})
