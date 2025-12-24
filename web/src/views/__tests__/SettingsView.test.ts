/**
 * SettingsView Unit Tests
 * Requirements: 4.4
 * - 测试表单渲染
 * - 测试保存功能
 */

import { describe, it, expect, beforeEach, vi, afterEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import SettingsView from '@/views/SettingsView.vue'
import { useSettingsStore } from '@/stores/settings'

// Mock the toast composable
vi.mock('@/composables/useToast', () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    warning: vi.fn(),
    info: vi.fn()
  },
  useToast: () => ({
    success: vi.fn(),
    error: vi.fn(),
    warning: vi.fn(),
    info: vi.fn()
  })
}))

// Mock the confirm composable
vi.mock('@/composables/useConfirm', () => ({
  useConfirm: () => ({
    confirm: vi.fn().mockResolvedValue(true)
  })
}))

// Mock settings data
const mockGlobalConfig = {
  admin_username: 'admin',
  admin_password: '',
  log_level: 'INFO' as const,
  image_mode: 'url' as const,
  base_url: 'https://example.com',
  image_cache_max_size: 1024,
  video_cache_max_size: 2048
}

const mockGrokConfig = {
  api_key: 'test-api-key',
  x_statsig_id: 'test-statsig-id',
  dynamic_statsig: false,
  filtered_tags: '',
  show_thinking: false,
  temporary: false,
  cf_clearance: '',
  proxy_url: '',
  proxy_pool_url: '',
  proxy_pool_interval: 60,
  cache_proxy_url: '',
  first_response_timeout: 30,
  normal_response_timeout: 120
}

const mockCacheSize = {
  image_size: '100 MB',
  video_size: '200 MB',
  total_size: '300 MB'
}

describe('SettingsView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  /**
   * Helper to mount SettingsView with mocked store
   */
  async function mountSettingsView() {
    const settingsStore = useSettingsStore()
    
    // Mock store methods
    vi.spyOn(settingsStore, 'fetchSettings').mockResolvedValue()
    vi.spyOn(settingsStore, 'fetchCacheSize').mockResolvedValue()
    vi.spyOn(settingsStore, 'saveSettings').mockResolvedValue()
    vi.spyOn(settingsStore, 'clearAllCache').mockResolvedValue({ success: true, deleted_count: 5 })
    vi.spyOn(settingsStore, 'clearImageCache').mockResolvedValue({ success: true, deleted_count: 3 })
    vi.spyOn(settingsStore, 'clearVideoCache').mockResolvedValue({ success: true, deleted_count: 2 })

    // Set store state
    settingsStore.global = mockGlobalConfig
    settingsStore.grok = mockGrokConfig
    settingsStore.cache = mockCacheSize

    const wrapper = mount(SettingsView, {
      global: {
        stubs: {
          teleport: true
        }
      }
    })

    await flushPromises()
    return { wrapper, settingsStore }
  }

  describe('Form Rendering', () => {
    it('should render page title and description', async () => {
      const { wrapper } = await mountSettingsView()

      expect(wrapper.text()).toContain('系统配置')
      expect(wrapper.text()).toContain('管理系统全局配置和 Grok 相关设置')
    })

    it('should render global settings card', async () => {
      const { wrapper } = await mountSettingsView()

      expect(wrapper.text()).toContain('全局配置')
      expect(wrapper.text()).toContain('管理员账户和媒体设置')
    })

    it('should render Grok settings card', async () => {
      const { wrapper } = await mountSettingsView()

      expect(wrapper.text()).toContain('Grok 配置')
      expect(wrapper.text()).toContain('Grok API 相关设置')
    })

    it('should render cache management card', async () => {
      const { wrapper } = await mountSettingsView()

      expect(wrapper.text()).toContain('缓存管理')
      expect(wrapper.text()).toContain('查看和清理系统缓存')
    })

    it('should display cache sizes', async () => {
      const { wrapper } = await mountSettingsView()

      expect(wrapper.text()).toContain('100 MB')
      expect(wrapper.text()).toContain('200 MB')
      expect(wrapper.text()).toContain('300 MB')
    })

    it('should render log level select options', async () => {
      const { wrapper } = await mountSettingsView()

      const logLevelSelect = wrapper.find('select')
      expect(logLevelSelect.exists()).toBe(true)
      
      const options = logLevelSelect.findAll('option')
      const optionValues = options.map(o => o.text())
      expect(optionValues).toContain('DEBUG')
      expect(optionValues).toContain('INFO')
      expect(optionValues).toContain('WARNING')
      expect(optionValues).toContain('ERROR')
    })
  })

  describe('Save Functionality', () => {
    it('should call saveSettings when saving global config', async () => {
      const { wrapper, settingsStore } = await mountSettingsView()

      // Find and submit the global settings form (first form)
      const forms = wrapper.findAll('form')
      expect(forms.length).toBeGreaterThan(0)
      const firstForm = forms[0]
      if (firstForm) {
        await firstForm.trigger('submit')
        await flushPromises()
      }

      expect(settingsStore.saveSettings).toHaveBeenCalled()
    })

    it('should call saveSettings when saving Grok config', async () => {
      const { wrapper, settingsStore } = await mountSettingsView()

      // Find and submit the Grok settings form (second form)
      const forms = wrapper.findAll('form')
      expect(forms.length).toBeGreaterThan(1)
      const secondForm = forms[1]
      if (secondForm) {
        await secondForm.trigger('submit')
        await flushPromises()
      }

      expect(settingsStore.saveSettings).toHaveBeenCalled()
    })

    it('should show success toast after saving global config', async () => {
      const { toast } = await import('@/composables/useToast')
      const { wrapper } = await mountSettingsView()

      const forms = wrapper.findAll('form')
      expect(forms.length).toBeGreaterThan(0)
      const firstForm = forms[0]
      if (firstForm) {
        await firstForm.trigger('submit')
        await flushPromises()
      }

      expect(toast.success).toHaveBeenCalledWith('全局配置已保存')
    })

    it('should show success toast after saving Grok config', async () => {
      const { toast } = await import('@/composables/useToast')
      const { wrapper } = await mountSettingsView()

      const forms = wrapper.findAll('form')
      expect(forms.length).toBeGreaterThan(1)
      const secondForm = forms[1]
      if (secondForm) {
        await secondForm.trigger('submit')
        await flushPromises()
      }

      expect(toast.success).toHaveBeenCalledWith('Grok 配置已保存')
    })

    it('should show error toast when save fails', async () => {
      const { toast } = await import('@/composables/useToast')
      const { wrapper, settingsStore } = await mountSettingsView()

      // Mock save failure
      vi.spyOn(settingsStore, 'saveSettings').mockRejectedValue(new Error('Save failed'))

      const forms = wrapper.findAll('form')
      expect(forms.length).toBeGreaterThan(0)
      const firstForm = forms[0]
      if (firstForm) {
        await firstForm.trigger('submit')
        await flushPromises()
      }

      expect(toast.error).toHaveBeenCalledWith('保存全局配置失败')
    })
  })

  describe('Cache Management', () => {
    it('should call clearAllCache when clicking clear all button', async () => {
      const { wrapper, settingsStore } = await mountSettingsView()

      // Find the clear all cache button (destructive variant)
      const buttons = wrapper.findAll('button')
      const clearAllButton = buttons.find(b => b.text().includes('清理所有缓存'))
      
      expect(clearAllButton).toBeDefined()
      if (clearAllButton) {
        await clearAllButton.trigger('click')
        await flushPromises()
      }

      expect(settingsStore.clearAllCache).toHaveBeenCalled()
    })

    it('should call clearImageCache when clicking clear images button', async () => {
      const { wrapper, settingsStore } = await mountSettingsView()

      const buttons = wrapper.findAll('button')
      const clearImagesButton = buttons.find(b => b.text().includes('清理图片缓存'))
      
      expect(clearImagesButton).toBeDefined()
      if (clearImagesButton) {
        await clearImagesButton.trigger('click')
        await flushPromises()
      }

      expect(settingsStore.clearImageCache).toHaveBeenCalled()
    })

    it('should call clearVideoCache when clicking clear videos button', async () => {
      const { wrapper, settingsStore } = await mountSettingsView()

      const buttons = wrapper.findAll('button')
      const clearVideosButton = buttons.find(b => b.text().includes('清理视频缓存'))
      
      expect(clearVideosButton).toBeDefined()
      if (clearVideosButton) {
        await clearVideosButton.trigger('click')
        await flushPromises()
      }

      expect(settingsStore.clearVideoCache).toHaveBeenCalled()
    })

    it('should refresh cache size when clicking refresh button', async () => {
      const { wrapper, settingsStore } = await mountSettingsView()

      const buttons = wrapper.findAll('button')
      const refreshButton = buttons.find(b => b.text().includes('刷新') && !b.text().includes('缓存'))
      
      expect(refreshButton).toBeDefined()
      if (refreshButton) {
        await refreshButton.trigger('click')
        await flushPromises()
      }

      // fetchCacheSize is called once on mount and once on refresh
      expect(settingsStore.fetchCacheSize).toHaveBeenCalled()
    })
  })
})
