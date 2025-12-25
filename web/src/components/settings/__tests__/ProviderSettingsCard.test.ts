/**
 * ProviderSettingsCard Unit Tests
 * Requirements: 9.2, 9.6
 * - 测试动态表单渲染
 * - 测试保存和验证
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import ProviderSettingsCard from '@/components/settings/ProviderSettingsCard.vue'
import type { ProviderConfigDetail } from '@/types'

// Mock provider config for testing
const mockOpenAIProvider: ProviderConfigDetail = {
  name: 'openai',
  display_name: 'OpenAI',
  enabled: true,
  config_schema: {
    type: 'object',
    properties: {
      enabled: { type: 'boolean', title: '启用', default: false },
      api_key: { type: 'string', title: 'API Key', format: 'password' },
      base_url: { type: 'string', title: 'Base URL', default: 'https://api.openai.com/v1' },
      timeout: { type: 'integer', title: '超时(秒)', default: 120 },
      max_retries: { type: 'integer', title: '最大重试', default: 3 }
    },
    required: ['api_key']
  },
  current_config: {
    enabled: true,
    api_key: '***1234',
    base_url: 'https://api.openai.com/v1',
    timeout: 120,
    max_retries: 3
  }
}

const mockClaudeProvider: ProviderConfigDetail = {
  name: 'claude',
  display_name: 'Claude (Anthropic)',
  enabled: false,
  config_schema: {
    type: 'object',
    properties: {
      enabled: { type: 'boolean', title: '启用', default: false },
      api_key: { type: 'string', title: 'API Key', format: 'password' },
      base_url: { type: 'string', title: 'Base URL', default: 'https://api.anthropic.com' },
      max_tokens: { type: 'integer', title: '默认 Max Tokens', default: 4096 },
      proxy_url: { type: 'string', title: '代理' }
    },
    required: ['api_key']
  },
  current_config: {
    enabled: false,
    api_key: '',
    base_url: 'https://api.anthropic.com',
    max_tokens: 4096,
    proxy_url: ''
  }
}

const mockGrokProvider: ProviderConfigDetail = {
  name: 'grok',
  display_name: 'Grok (xAI)',
  enabled: true,
  config_schema: {
    type: 'object',
    properties: {
      enabled: { type: 'boolean', title: '启用', default: true },
      dynamic_statsig: { type: 'boolean', title: '动态 Statsig', default: true },
      show_thinking: { type: 'boolean', title: '显示思考', default: true },
      timeout: { type: 'integer', title: '超时(秒)', default: 120 }
    }
  },
  current_config: {
    enabled: true,
    dynamic_statsig: true,
    show_thinking: true,
    timeout: 120
  }
}

describe('ProviderSettingsCard', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  describe('Dynamic Form Rendering', () => {
    it('should render provider display name', () => {
      const wrapper = mount(ProviderSettingsCard, {
        props: { provider: mockOpenAIProvider }
      })

      expect(wrapper.text()).toContain('OpenAI')
    })

    it('should render enabled status badge for enabled provider', () => {
      const wrapper = mount(ProviderSettingsCard, {
        props: { provider: mockOpenAIProvider }
      })

      expect(wrapper.text()).toContain('已启用')
    })

    it('should render disabled status badge for disabled provider', () => {
      const wrapper = mount(ProviderSettingsCard, {
        props: { provider: mockClaudeProvider }
      })

      expect(wrapper.text()).toContain('已禁用')
    })

    it('should render string input fields from schema', () => {
      const wrapper = mount(ProviderSettingsCard, {
        props: { provider: mockOpenAIProvider }
      })

      // Should have inputs for api_key and base_url
      const inputs = wrapper.findAll('input[type="text"], input[type="password"]')
      expect(inputs.length).toBeGreaterThanOrEqual(2)
    })

    it('should render password input for api_key field', () => {
      const wrapper = mount(ProviderSettingsCard, {
        props: { provider: mockOpenAIProvider }
      })

      const passwordInput = wrapper.find('input[type="password"]')
      expect(passwordInput.exists()).toBe(true)
    })

    it('should render number input fields from schema', () => {
      const wrapper = mount(ProviderSettingsCard, {
        props: { provider: mockOpenAIProvider }
      })

      // Should have inputs for timeout and max_retries
      const numberInputs = wrapper.findAll('input[type="number"]')
      expect(numberInputs.length).toBeGreaterThanOrEqual(2)
    })

    it('should render boolean toggle fields from schema', () => {
      const wrapper = mount(ProviderSettingsCard, {
        props: { provider: mockGrokProvider }
      })

      // Should have checkboxes for dynamic_statsig and show_thinking
      const checkboxes = wrapper.findAll('input[type="checkbox"]')
      expect(checkboxes.length).toBeGreaterThanOrEqual(2)
    })

    it('should render field labels from schema titles', () => {
      const wrapper = mount(ProviderSettingsCard, {
        props: { provider: mockOpenAIProvider }
      })

      expect(wrapper.text()).toContain('API Key')
      expect(wrapper.text()).toContain('Base URL')
      expect(wrapper.text()).toContain('超时(秒)')
    })

    it('should mark required fields with asterisk', () => {
      const wrapper = mount(ProviderSettingsCard, {
        props: { provider: mockOpenAIProvider }
      })

      // API Key is required, should have asterisk
      const labels = wrapper.findAll('label')
      const apiKeyLabel = labels.find(l => l.text().includes('API Key'))
      expect(apiKeyLabel?.text()).toContain('*')
    })

    it('should not render enabled field in form (handled by toggle)', () => {
      const wrapper = mount(ProviderSettingsCard, {
        props: { provider: mockOpenAIProvider }
      })

      // The 'enabled' field should not appear as a form field
      const labels = wrapper.findAll('label')
      const enabledLabel = labels.find(l => l.text() === '启用')
      expect(enabledLabel).toBeUndefined()
    })
  })

  describe('Form Values', () => {
    it('should initialize form with current config values', () => {
      const wrapper = mount(ProviderSettingsCard, {
        props: { provider: mockOpenAIProvider }
      })

      const baseUrlInput = wrapper.find('input[type="text"]')
      expect(baseUrlInput.element.value).toBe('https://api.openai.com/v1')
    })

    it('should initialize number fields with current config values', () => {
      const wrapper = mount(ProviderSettingsCard, {
        props: { provider: mockOpenAIProvider }
      })

      const numberInputs = wrapper.findAll('input[type="number"]')
      const timeoutInput = numberInputs.find(i => (i.element as HTMLInputElement).value === '120')
      expect(timeoutInput).toBeDefined()
    })

    it('should initialize boolean fields with current config values', () => {
      const wrapper = mount(ProviderSettingsCard, {
        props: { provider: mockGrokProvider }
      })

      const checkboxes = wrapper.findAll('input[type="checkbox"]')
      // At least one should be checked (dynamic_statsig or show_thinking)
      const checkedBoxes = checkboxes.filter(c => (c.element as HTMLInputElement).checked)
      expect(checkedBoxes.length).toBeGreaterThan(0)
    })

    it('should use default values when current config is empty', () => {
      const wrapper = mount(ProviderSettingsCard, {
        props: { provider: mockClaudeProvider }
      })

      // base_url should have default value
      const textInputs = wrapper.findAll('input[type="text"]')
      const baseUrlInput = textInputs.find(i => 
        (i.element as HTMLInputElement).value === 'https://api.anthropic.com'
      )
      expect(baseUrlInput).toBeDefined()
    })
  })

  describe('Save and Toggle Events', () => {
    it('should emit save event with provider name and config when save button clicked', async () => {
      const wrapper = mount(ProviderSettingsCard, {
        props: { provider: mockOpenAIProvider }
      })

      // Find and click save button
      const buttons = wrapper.findAll('button')
      const saveButton = buttons.find(b => b.text().includes('保存'))
      expect(saveButton).toBeDefined()
      
      await saveButton?.trigger('click')

      const emitted = wrapper.emitted('save')
      expect(emitted).toBeDefined()
      expect(emitted?.[0]?.[0]).toBe('openai')
      expect(emitted?.[0]?.[1]).toBeDefined()
    })

    it('should emit toggle event when toggle button clicked', async () => {
      const wrapper = mount(ProviderSettingsCard, {
        props: { provider: mockOpenAIProvider }
      })

      // Find toggle button (Power icon button)
      const buttons = wrapper.findAll('button')
      // Toggle button is the first small button
      const toggleButton = buttons[0]
      
      await toggleButton?.trigger('click')

      const emitted = wrapper.emitted('toggle')
      expect(emitted).toBeDefined()
      expect(emitted?.[0]?.[0]).toBe('openai')
      expect(emitted?.[0]?.[1]).toBe(false) // Toggle from enabled to disabled
    })

    it('should emit toggle with true when enabling disabled provider', async () => {
      const wrapper = mount(ProviderSettingsCard, {
        props: { provider: mockClaudeProvider }
      })

      const buttons = wrapper.findAll('button')
      const toggleButton = buttons[0]
      
      await toggleButton?.trigger('click')

      const emitted = wrapper.emitted('toggle')
      expect(emitted?.[0]?.[1]).toBe(true) // Toggle from disabled to enabled
    })

    it('should show loading state when saving prop is true', () => {
      const wrapper = mount(ProviderSettingsCard, {
        props: { 
          provider: mockOpenAIProvider,
          saving: true
        }
      })

      // Save button should have loading state
      const buttons = wrapper.findAll('button')
      const saveButton = buttons.find(b => b.text().includes('保存'))
      expect(saveButton?.attributes('disabled')).toBeDefined()
    })
  })

  describe('Expand/Collapse', () => {
    it('should be expanded by default', () => {
      const wrapper = mount(ProviderSettingsCard, {
        props: { provider: mockOpenAIProvider }
      })

      // Form fields should be visible
      const inputs = wrapper.findAll('input')
      expect(inputs.length).toBeGreaterThan(0)
    })

    it('should toggle expanded state when header is clicked', async () => {
      const wrapper = mount(ProviderSettingsCard, {
        props: { provider: mockOpenAIProvider }
      })

      // Initially expanded - form container should not have display: none
      let html = wrapper.html()
      expect(html).not.toContain('style="display: none;"')

      // Click on header to collapse
      const header = wrapper.find('.cursor-pointer')
      await header.trigger('click')

      // After collapse, the form container should have display: none
      html = wrapper.html()
      expect(html).toContain('display: none')
    })

    it('should expand when collapsed header is clicked', async () => {
      const wrapper = mount(ProviderSettingsCard, {
        props: { provider: mockOpenAIProvider }
      })

      // Click twice to collapse then expand
      const header = wrapper.find('.cursor-pointer')
      await header.trigger('click')
      await header.trigger('click')

      const formContainer = wrapper.find('.p-4')
      expect(formContainer.isVisible()).toBe(true)
    })
  })

  describe('Provider Icons', () => {
    it('should display correct icon for OpenAI', () => {
      const wrapper = mount(ProviderSettingsCard, {
        props: { provider: mockOpenAIProvider }
      })

      expect(wrapper.text()).toContain('🧠')
    })

    it('should display correct icon for Claude', () => {
      const wrapper = mount(ProviderSettingsCard, {
        props: { provider: mockClaudeProvider }
      })

      expect(wrapper.text()).toContain('🎭')
    })

    it('should display correct icon for Grok', () => {
      const wrapper = mount(ProviderSettingsCard, {
        props: { provider: mockGrokProvider }
      })

      expect(wrapper.text()).toContain('🤖')
    })
  })
})
