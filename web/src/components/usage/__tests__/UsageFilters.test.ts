/**
 * UsageFilters Unit Tests
 * Requirements: 3.4, 3.5
 * - 测试日期范围筛选
 * - 测试模型筛选
 * - 测试供应商筛选
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import UsageFilters from '@/components/usage/UsageFilters.vue'
import type { UsageFilters as UsageFiltersType } from '@/types'

describe('UsageFilters', () => {
  const defaultFilters: UsageFiltersType = {
    startDate: null,
    endDate: null,
    model: null,
    provider: null
  }

  const availableModels = ['grok/grok-4', 'grok/grok-3', 'claude/claude-3', 'openai/gpt-4']
  const availableProviders = ['grok', 'claude', 'openai']

  beforeEach(() => {
    vi.clearAllMocks()
  })

  function mountUsageFilters(props: Partial<{
    modelValue: UsageFiltersType
    models: string[]
    providers: string[]
    disabled: boolean
  }> = {}) {
    return mount(UsageFilters, {
      props: {
        modelValue: props.modelValue ?? defaultFilters,
        models: props.models ?? availableModels,
        providers: props.providers ?? availableProviders,
        disabled: props.disabled ?? false
      }
    })
  }

  describe('Rendering', () => {
    it('should render start date input', () => {
      const wrapper = mountUsageFilters()
      expect(wrapper.text()).toContain('开始日期')
      expect(wrapper.find('input[type="date"]').exists()).toBe(true)
    })

    it('should render end date input', () => {
      const wrapper = mountUsageFilters()
      expect(wrapper.text()).toContain('结束日期')
      const dateInputs = wrapper.findAll('input[type="date"]')
      expect(dateInputs.length).toBe(2)
    })

    it('should render provider filter select', () => {
      const wrapper = mountUsageFilters()
      expect(wrapper.text()).toContain('供应商')
    })

    it('should render model filter select', () => {
      const wrapper = mountUsageFilters()
      expect(wrapper.text()).toContain('模型')
    })

    it('should render apply and reset buttons', () => {
      const wrapper = mountUsageFilters()
      expect(wrapper.text()).toContain('应用筛选')
      expect(wrapper.text()).toContain('重置')
    })

    it('should display available models in select', () => {
      const wrapper = mountUsageFilters()
      const selects = wrapper.findAll('select')
      
      // 应该有两个 select：供应商和模型
      expect(selects.length).toBe(2)
    })
  })

  describe('Filter Updates', () => {
    it('should emit update:modelValue when start date changed', async () => {
      const wrapper = mountUsageFilters()
      const startDateInput = wrapper.findAll('input[type="date"]')[0]
      
      await startDateInput?.setValue('2025-12-01')
      
      expect(wrapper.emitted('update:modelValue')).toBeTruthy()
      const emitted = wrapper.emitted('update:modelValue')![0][0] as UsageFiltersType
      expect(emitted.startDate).toBe('2025-12-01')
    })

    it('should emit update:modelValue when end date changed', async () => {
      const wrapper = mountUsageFilters()
      const endDateInput = wrapper.findAll('input[type="date"]')[1]
      
      await endDateInput?.setValue('2025-12-25')
      
      expect(wrapper.emitted('update:modelValue')).toBeTruthy()
      const emitted = wrapper.emitted('update:modelValue')![0][0] as UsageFiltersType
      expect(emitted.endDate).toBe('2025-12-25')
    })

    it('should emit update:modelValue when provider changed', async () => {
      const wrapper = mountUsageFilters()
      const providerSelect = wrapper.findAll('select')[0]
      
      await providerSelect?.setValue('openai')
      
      expect(wrapper.emitted('update:modelValue')).toBeTruthy()
      const emitted = wrapper.emitted('update:modelValue')![0][0] as UsageFiltersType
      expect(emitted.provider).toBe('openai')
    })

    it('should emit update:modelValue when model changed', async () => {
      const wrapper = mountUsageFilters()
      const modelSelect = wrapper.findAll('select')[1]
      
      await modelSelect?.setValue('grok/grok-4')
      
      expect(wrapper.emitted('update:modelValue')).toBeTruthy()
      const emitted = wrapper.emitted('update:modelValue')![0][0] as UsageFiltersType
      expect(emitted.model).toBe('grok/grok-4')
    })
  })

  describe('Button Actions', () => {
    it('should emit apply when apply button clicked', async () => {
      const wrapper = mountUsageFilters()
      const applyButton = wrapper.findAll('button')[0]
      
      await applyButton?.trigger('click')
      
      expect(wrapper.emitted('apply')).toBeTruthy()
    })

    it('should emit reset and update:modelValue when reset button clicked', async () => {
      const wrapper = mountUsageFilters({
        modelValue: {
          startDate: '2025-12-01',
          endDate: '2025-12-25',
          model: 'grok/grok-4',
          provider: 'grok'
        }
      })
      const resetButton = wrapper.findAll('button')[1]
      
      await resetButton?.trigger('click')
      
      expect(wrapper.emitted('reset')).toBeTruthy()
      expect(wrapper.emitted('update:modelValue')).toBeTruthy()
      const emitted = wrapper.emitted('update:modelValue')![0][0] as UsageFiltersType
      expect(emitted.startDate).toBeNull()
      expect(emitted.endDate).toBeNull()
      expect(emitted.model).toBeNull()
      expect(emitted.provider).toBeNull()
    })
  })

  describe('Disabled State', () => {
    it('should disable all inputs when disabled prop is true', () => {
      const wrapper = mountUsageFilters({ disabled: true })
      
      const dateInputs = wrapper.findAll('input[type="date"]')
      dateInputs.forEach(input => {
        expect((input.element as HTMLInputElement).disabled).toBe(true)
      })
      
      const selects = wrapper.findAll('select')
      selects.forEach(select => {
        expect((select.element as HTMLSelectElement).disabled).toBe(true)
      })
      
      const buttons = wrapper.findAll('button')
      buttons.forEach(button => {
        expect((button.element as HTMLButtonElement).disabled).toBe(true)
      })
    })
  })

  describe('Current Filter Display', () => {
    it('should show current start date value', () => {
      const wrapper = mountUsageFilters({
        modelValue: { ...defaultFilters, startDate: '2025-12-01' }
      })
      const startDateInput = wrapper.findAll('input[type="date"]')[0]
      
      expect((startDateInput?.element as HTMLInputElement).value).toBe('2025-12-01')
    })

    it('should show current end date value', () => {
      const wrapper = mountUsageFilters({
        modelValue: { ...defaultFilters, endDate: '2025-12-25' }
      })
      const endDateInput = wrapper.findAll('input[type="date"]')[1]
      
      expect((endDateInput?.element as HTMLInputElement).value).toBe('2025-12-25')
    })

    it('should show current provider value', () => {
      const wrapper = mountUsageFilters({
        modelValue: { ...defaultFilters, provider: 'openai' }
      })
      const providerSelect = wrapper.findAll('select')[0]
      
      expect((providerSelect?.element as HTMLSelectElement).value).toBe('openai')
    })

    it('should show current model value', () => {
      const wrapper = mountUsageFilters({
        modelValue: { ...defaultFilters, model: 'grok/grok-4' }
      })
      const modelSelect = wrapper.findAll('select')[1]
      
      expect((modelSelect?.element as HTMLSelectElement).value).toBe('grok/grok-4')
    })
  })
})
