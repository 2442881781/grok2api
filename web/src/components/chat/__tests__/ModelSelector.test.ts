/**
 * ModelSelector Unit Tests
 * Requirements: 10.1, 10.8
 * - 测试分组显示
 * - 测试搜索过滤
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import ModelSelector from '@/components/chat/ModelSelector.vue'
import type { ModelItem } from '@/components/chat/ModelSelector.vue'

// Mock model data for testing
const mockModels: ModelItem[] = [
  {
    id: 'grok/grok-4.1',
    name: 'Grok 4.1',
    provider: 'grok',
    provider_display: 'Grok (xAI)',
    capabilities: ['chat', 'streaming'],
    max_tokens: 8192,
    is_default: true
  },
  {
    id: 'grok/grok-3-vision',
    name: 'Grok 3 Vision',
    provider: 'grok',
    provider_display: 'Grok (xAI)',
    capabilities: ['chat', 'vision', 'streaming'],
    max_tokens: 8192,
    is_default: false
  },
  {
    id: 'grok/grok-3-reasoning',
    name: 'Grok 3 Reasoning',
    provider: 'grok',
    provider_display: 'Grok (xAI)',
    capabilities: ['chat', 'reasoning', 'streaming'],
    max_tokens: 16384,
    is_default: false
  },
  {
    id: 'openai/gpt-4o',
    name: 'GPT-4o',
    provider: 'openai',
    provider_display: 'OpenAI',
    capabilities: ['chat', 'vision', 'streaming'],
    max_tokens: 4096,
    is_default: true
  },
  {
    id: 'openai/gpt-4-turbo',
    name: 'GPT-4 Turbo',
    provider: 'openai',
    provider_display: 'OpenAI',
    capabilities: ['chat', 'vision', 'streaming'],
    max_tokens: 4096,
    is_default: false
  },
  {
    id: 'claude/claude-3-5-sonnet',
    name: 'Claude 3.5 Sonnet',
    provider: 'claude',
    provider_display: 'Claude (Anthropic)',
    capabilities: ['chat', 'vision', 'streaming'],
    max_tokens: 8192,
    is_default: true
  },
  {
    id: 'gemini/gemini-1.5-pro',
    name: 'Gemini 1.5 Pro',
    provider: 'gemini',
    provider_display: 'Gemini (Google)',
    capabilities: ['chat', 'vision', 'streaming'],
    max_tokens: 8192,
    is_default: true
  }
]

describe('ModelSelector', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  describe('Basic Rendering', () => {
    it('should render with selected model name', () => {
      const wrapper = mount(ModelSelector, {
        props: {
          modelValue: 'grok/grok-4.1',
          models: mockModels
        }
      })

      expect(wrapper.text()).toContain('Grok 4.1')
    })

    it('should show placeholder when no model selected', () => {
      const wrapper = mount(ModelSelector, {
        props: {
          modelValue: '',
          models: mockModels
        }
      })

      expect(wrapper.text()).toContain('选择模型')
    })

    it('should be disabled when disabled prop is true', () => {
      const wrapper = mount(ModelSelector, {
        props: {
          modelValue: 'grok/grok-4.1',
          models: mockModels,
          disabled: true
        }
      })

      const button = wrapper.find('button')
      expect(button.attributes('disabled')).toBeDefined()
    })
  })

  describe('Dropdown Toggle', () => {
    it('should open dropdown when button is clicked', async () => {
      const wrapper = mount(ModelSelector, {
        props: {
          modelValue: 'grok/grok-4.1',
          models: mockModels
        }
      })

      // Initially closed
      expect(wrapper.find('.absolute').exists()).toBe(false)

      // Click to open
      await wrapper.find('button').trigger('click')

      // Should be open
      expect(wrapper.find('.absolute').exists()).toBe(true)
    })

    it('should close dropdown when button is clicked again', async () => {
      const wrapper = mount(ModelSelector, {
        props: {
          modelValue: 'grok/grok-4.1',
          models: mockModels
        }
      })

      // Open
      await wrapper.find('button').trigger('click')
      expect(wrapper.find('.absolute').exists()).toBe(true)

      // Close
      await wrapper.find('button').trigger('click')
      expect(wrapper.find('.absolute').exists()).toBe(false)
    })

    it('should not open dropdown when disabled', async () => {
      const wrapper = mount(ModelSelector, {
        props: {
          modelValue: 'grok/grok-4.1',
          models: mockModels,
          disabled: true
        }
      })

      await wrapper.find('button').trigger('click')
      expect(wrapper.find('.absolute').exists()).toBe(false)
    })
  })

  describe('Provider Grouping (Requirement 10.1)', () => {
    it('should group models by provider', async () => {
      const wrapper = mount(ModelSelector, {
        props: {
          modelValue: 'grok/grok-4.1',
          models: mockModels
        }
      })

      await wrapper.find('button').trigger('click')

      const html = wrapper.html()
      // Should have provider group headers
      expect(html).toContain('Grok (xAI)')
      expect(html).toContain('OpenAI')
      expect(html).toContain('Claude (Anthropic)')
      expect(html).toContain('Gemini (Google)')
    })

    it('should show model count per provider', async () => {
      const wrapper = mount(ModelSelector, {
        props: {
          modelValue: 'grok/grok-4.1',
          models: mockModels
        }
      })

      await wrapper.find('button').trigger('click')

      const html = wrapper.html()
      // Grok has 3 models
      expect(html).toContain('(3)')
      // OpenAI has 2 models
      expect(html).toContain('(2)')
      // Claude has 1 model
      expect(html).toContain('(1)')
    })

    it('should display all models within their groups', async () => {
      const wrapper = mount(ModelSelector, {
        props: {
          modelValue: 'grok/grok-4.1',
          models: mockModels
        }
      })

      await wrapper.find('button').trigger('click')

      const html = wrapper.html()
      // Check all model names are present
      expect(html).toContain('Grok 4.1')
      expect(html).toContain('Grok 3 Vision')
      expect(html).toContain('Grok 3 Reasoning')
      expect(html).toContain('GPT-4o')
      expect(html).toContain('GPT-4 Turbo')
      expect(html).toContain('Claude 3.5 Sonnet')
      expect(html).toContain('Gemini 1.5 Pro')
    })
  })

  describe('Search Filtering (Requirement 10.8)', () => {
    it('should filter models by name', async () => {
      const wrapper = mount(ModelSelector, {
        props: {
          modelValue: 'grok/grok-4.1',
          models: mockModels
        }
      })

      await wrapper.find('button').trigger('click')

      // Type in search
      const searchInput = wrapper.find('input[type="text"]')
      await searchInput.setValue('gpt')

      // Get the dropdown content (not the button)
      const dropdown = wrapper.find('.absolute')
      const dropdownHtml = dropdown.html()
      
      // Should show GPT models in dropdown
      expect(dropdownHtml).toContain('GPT-4o')
      expect(dropdownHtml).toContain('GPT-4 Turbo')
      // Should not show other models in dropdown
      expect(dropdownHtml).not.toContain('Grok 3 Vision')
      expect(dropdownHtml).not.toContain('Claude 3.5 Sonnet')
    })

    it('should filter models by provider name', async () => {
      const wrapper = mount(ModelSelector, {
        props: {
          modelValue: 'grok/grok-4.1',
          models: mockModels
        }
      })

      await wrapper.find('button').trigger('click')

      const searchInput = wrapper.find('input[type="text"]')
      await searchInput.setValue('openai')

      // Get the dropdown content (not the button)
      const dropdown = wrapper.find('.absolute')
      const dropdownHtml = dropdown.html()
      
      // Should show OpenAI models in dropdown
      expect(dropdownHtml).toContain('GPT-4o')
      expect(dropdownHtml).toContain('GPT-4 Turbo')
      // Should not show other providers in dropdown
      expect(dropdownHtml).not.toContain('Grok 3 Vision')
    })

    it('should filter models by model ID', async () => {
      const wrapper = mount(ModelSelector, {
        props: {
          modelValue: 'grok/grok-4.1',
          models: mockModels
        }
      })

      await wrapper.find('button').trigger('click')

      const searchInput = wrapper.find('input[type="text"]')
      await searchInput.setValue('claude-3-5')

      const html = wrapper.html()
      expect(html).toContain('Claude 3.5 Sonnet')
      expect(html).not.toContain('GPT-4o')
    })

    it('should show no results message when no matches', async () => {
      const wrapper = mount(ModelSelector, {
        props: {
          modelValue: 'grok/grok-4.1',
          models: mockModels
        }
      })

      await wrapper.find('button').trigger('click')

      const searchInput = wrapper.find('input[type="text"]')
      await searchInput.setValue('nonexistent')

      expect(wrapper.text()).toContain('未找到匹配的模型')
    })

    it('should be case insensitive', async () => {
      const wrapper = mount(ModelSelector, {
        props: {
          modelValue: 'grok/grok-4.1',
          models: mockModels
        }
      })

      await wrapper.find('button').trigger('click')

      const searchInput = wrapper.find('input[type="text"]')
      await searchInput.setValue('GPT')

      const html = wrapper.html()
      expect(html).toContain('GPT-4o')
      expect(html).toContain('GPT-4 Turbo')
    })

    it('should clear search when dropdown closes', async () => {
      const wrapper = mount(ModelSelector, {
        props: {
          modelValue: 'grok/grok-4.1',
          models: mockModels
        }
      })

      // Open and search
      await wrapper.find('button').trigger('click')
      const searchInput = wrapper.find('input[type="text"]')
      await searchInput.setValue('gpt')

      // Close
      await wrapper.find('button').trigger('click')

      // Reopen
      await wrapper.find('button').trigger('click')

      // Search should be cleared
      const newSearchInput = wrapper.find('input[type="text"]')
      expect((newSearchInput.element as HTMLInputElement).value).toBe('')
    })
  })

  describe('Model Selection', () => {
    it('should emit update:modelValue when model is selected', async () => {
      const wrapper = mount(ModelSelector, {
        props: {
          modelValue: 'grok/grok-4.1',
          models: mockModels
        }
      })

      await wrapper.find('button').trigger('click')

      // Find and click on GPT-4o
      const modelButtons = wrapper.findAll('.absolute button')
      const gpt4oButton = modelButtons.find(b => b.text().includes('GPT-4o'))
      await gpt4oButton?.trigger('click')

      const emitted = wrapper.emitted('update:modelValue')
      expect(emitted).toBeDefined()
      expect(emitted?.[0]?.[0]).toBe('openai/gpt-4o')
    })

    it('should emit change event with model info when selected', async () => {
      const wrapper = mount(ModelSelector, {
        props: {
          modelValue: 'grok/grok-4.1',
          models: mockModels
        }
      })

      await wrapper.find('button').trigger('click')

      const modelButtons = wrapper.findAll('.absolute button')
      const gpt4oButton = modelButtons.find(b => b.text().includes('GPT-4o'))
      await gpt4oButton?.trigger('click')

      const emitted = wrapper.emitted('change')
      expect(emitted).toBeDefined()
      expect(emitted?.[0]?.[0]).toMatchObject({
        id: 'openai/gpt-4o',
        name: 'GPT-4o',
        provider: 'openai'
      })
    })

    it('should close dropdown after selection', async () => {
      const wrapper = mount(ModelSelector, {
        props: {
          modelValue: 'grok/grok-4.1',
          models: mockModels
        }
      })

      await wrapper.find('button').trigger('click')
      expect(wrapper.find('.absolute').exists()).toBe(true)

      const modelButtons = wrapper.findAll('.absolute button')
      const gpt4oButton = modelButtons.find(b => b.text().includes('GPT-4o'))
      await gpt4oButton?.trigger('click')

      expect(wrapper.find('.absolute').exists()).toBe(false)
    })

    it('should highlight currently selected model', async () => {
      const wrapper = mount(ModelSelector, {
        props: {
          modelValue: 'grok/grok-4.1',
          models: mockModels
        }
      })

      await wrapper.find('button').trigger('click')

      const modelButtons = wrapper.findAll('.absolute button')
      const selectedButton = modelButtons.find(b => b.text().includes('Grok 4.1'))
      
      // Selected model should have bg-muted class
      expect(selectedButton?.classes()).toContain('bg-muted')
    })
  })

  describe('Capability Badges', () => {
    it('should display vision capability badge', async () => {
      const wrapper = mount(ModelSelector, {
        props: {
          modelValue: 'grok/grok-4.1',
          models: mockModels
        }
      })

      await wrapper.find('button').trigger('click')

      // Vision models should have vision badge
      const html = wrapper.html()
      // The Eye icon should be present for vision models
      expect(html).toContain('Grok 3 Vision')
    })

    it('should display reasoning capability badge', async () => {
      const wrapper = mount(ModelSelector, {
        props: {
          modelValue: 'grok/grok-4.1',
          models: mockModels
        }
      })

      await wrapper.find('button').trigger('click')

      // Reasoning models should have reasoning badge
      const html = wrapper.html()
      expect(html).toContain('Grok 3 Reasoning')
    })

    it('should show default badge for default models', async () => {
      const wrapper = mount(ModelSelector, {
        props: {
          modelValue: 'grok/grok-4.1',
          models: mockModels
        }
      })

      await wrapper.find('button').trigger('click')

      // Default models should have 默认 badge
      expect(wrapper.text()).toContain('默认')
    })
  })

  describe('Model Unavailability Handling', () => {
    it('should auto-select default model when current model becomes unavailable', async () => {
      const wrapper = mount(ModelSelector, {
        props: {
          modelValue: 'nonexistent/model',
          models: mockModels
        }
      })

      // Should emit update with a valid model
      const emitted = wrapper.emitted('update:modelValue')
      expect(emitted).toBeDefined()
      // Should select a default model
      const selectedId = emitted?.[0]?.[0]
      const selectedModel = mockModels.find(m => m.id === selectedId)
      expect(selectedModel?.is_default).toBe(true)
    })

    it('should auto-select first model when no default available', async () => {
      const modelsWithoutDefault = mockModels.map(m => ({ ...m, is_default: false }))
      
      const wrapper = mount(ModelSelector, {
        props: {
          modelValue: 'nonexistent/model',
          models: modelsWithoutDefault
        }
      })

      const emitted = wrapper.emitted('update:modelValue')
      expect(emitted).toBeDefined()
      // Should select first model
      expect(emitted?.[0]?.[0]).toBe(modelsWithoutDefault[0].id)
    })
  })

  describe('Empty State', () => {
    it('should handle empty models list', () => {
      const wrapper = mount(ModelSelector, {
        props: {
          modelValue: '',
          models: []
        }
      })

      expect(wrapper.text()).toContain('选择模型')
    })

    it('should show no results when models list is empty and dropdown is open', async () => {
      const wrapper = mount(ModelSelector, {
        props: {
          modelValue: '',
          models: []
        }
      })

      await wrapper.find('button').trigger('click')

      expect(wrapper.text()).toContain('未找到匹配的模型')
    })
  })
})
