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
    it('should render page title', async () => {
      const { wrapper } = await mountSettingsView()

      expect(wrapper.text()).toContain('全局配置')
    })

    it('should render global settings card', async () => {
      const { wrapper } = await mountSettingsView()

      expect(wrapper.text()).toContain('全局配置')
      expect(wrapper.text()).toContain('系统设置')
    })

    it('should render Grok settings card', async () => {
      const { wrapper } = await mountSettingsView()

      expect(wrapper.text()).toContain('Grok 配置')
      expect(wrapper.text()).toContain('基础设置')
    })

    it('should render cache management card', async () => {
      const { wrapper } = await mountSettingsView()

      expect(wrapper.text()).toContain('缓存管理')
      expect(wrapper.text()).toContain('图片缓存')
      expect(wrapper.text()).toContain('视频缓存')
    })

    it('should display cache size labels', async () => {
      const { wrapper } = await mountSettingsView()

      // Check that cache labels are present
      expect(wrapper.text()).toContain('图片缓存')
      expect(wrapper.text()).toContain('视频缓存')
      expect(wrapper.text()).toContain('所有缓存')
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
    it('should call saveSettings when clicking save global config button', async () => {
      const { wrapper, settingsStore } = await mountSettingsView()

      // Find the save button for global config
      const buttons = wrapper.findAll('button')
      const saveGlobalButton = buttons.find(b => b.text().includes('保存配置'))
      
      expect(saveGlobalButton).toBeDefined()
      if (saveGlobalButton) {
        await saveGlobalButton.trigger('click')
        await flushPromises()
      }

      expect(settingsStore.saveSettings).toHaveBeenCalled()
    })

    it('should show success toast after saving global config', async () => {
      const { toast } = await import('@/composables/useToast')
      const { wrapper } = await mountSettingsView()

      const buttons = wrapper.findAll('button')
      const saveGlobalButton = buttons.find(b => b.text().includes('保存配置'))
      
      if (saveGlobalButton) {
        await saveGlobalButton.trigger('click')
        await flushPromises()
      }

      expect(toast.success).toHaveBeenCalledWith('全局配置已保存')
    })

    it('should show error toast when save fails', async () => {
      const { toast } = await import('@/composables/useToast')
      const { wrapper, settingsStore } = await mountSettingsView()

      // Mock save failure
      vi.spyOn(settingsStore, 'saveSettings').mockRejectedValue(new Error('Save failed'))

      const buttons = wrapper.findAll('button')
      const saveGlobalButton = buttons.find(b => b.text().includes('保存配置'))
      
      if (saveGlobalButton) {
        await saveGlobalButton.trigger('click')
        await flushPromises()
      }

      expect(toast.error).toHaveBeenCalledWith('保存全局配置失败')
    })
  })

  describe('Cache Management', () => {
    it('should call clearImageCache when clicking clear images button', async () => {
      const { wrapper, settingsStore } = await mountSettingsView()

      // Find the trash buttons (icon buttons for cache clearing)
      // The buttons are in order: image cache, video cache, all cache
      const trashButtons = wrapper.findAll('button').filter(b => {
        const html = b.html()
        return html.includes('Trash') || html.includes('trash')
      })
      
      // First trash button is for image cache
      if (trashButtons.length > 0) {
        await trashButtons[0].trigger('click')
        await flushPromises()
      }

      expect(settingsStore.clearImageCache).toHaveBeenCalled()
    })

    it('should call clearVideoCache when clicking clear videos button', async () => {
      const { wrapper, settingsStore } = await mountSettingsView()

      const trashButtons = wrapper.findAll('button').filter(b => {
        const html = b.html()
        return html.includes('Trash') || html.includes('trash')
      })
      
      // Second trash button is for video cache
      if (trashButtons.length > 1) {
        await trashButtons[1].trigger('click')
        await flushPromises()
      }

      expect(settingsStore.clearVideoCache).toHaveBeenCalled()
    })

    it('should call clearAllCache when clicking clear all button', async () => {
      const { wrapper, settingsStore } = await mountSettingsView()

      const trashButtons = wrapper.findAll('button').filter(b => {
        const html = b.html()
        return html.includes('Trash') || html.includes('trash')
      })
      
      // Third trash button is for all cache
      if (trashButtons.length > 2) {
        await trashButtons[2].trigger('click')
        await flushPromises()
      }

      expect(settingsStore.clearAllCache).toHaveBeenCalled()
    })

    it('should call fetchCacheSize on mount', async () => {
      const { settingsStore } = await mountSettingsView()

      // fetchCacheSize is called on mount
      expect(settingsStore.fetchCacheSize).toHaveBeenCalled()
    })
  })
})
