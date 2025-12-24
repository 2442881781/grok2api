/**
 * ChatView Unit Tests
 * Requirements: 5.2, 5.5
 * - 测试消息发送
 * - 测试清空功能
 */

import { describe, it, expect, beforeEach, vi, afterEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import ChatView from '@/views/ChatView.vue'
import { useChatStore } from '@/stores/chat'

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

// Mock the chat API
vi.mock('@/api/chat', () => ({
  getModels: vi.fn().mockResolvedValue(['grok-3', 'grok-3-mini']),
  sendChatMessage: vi.fn(),
  sendChatMessageStream: vi.fn()
}))

describe('ChatView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  afterEach(() => {
    vi.clearAllMocks()
  })

  /**
   * Helper to mount ChatView with required plugins
   */
  function mountChatView() {
    return mount(ChatView, {
      global: {
        stubs: {
          // Stub lucide icons to avoid rendering issues
          Send: { template: '<span>Send</span>' },
          Trash2: { template: '<span>Trash</span>' },
          Bot: { template: '<span>Bot</span>' },
          User: { template: '<span>User</span>' },
          Loader2: { template: '<span>Loading</span>' }
        }
      }
    })
  }

  describe('Initial Render', () => {
    it('should render chat interface with input area', () => {
      const wrapper = mountChatView()

      // Check for textarea input
      expect(wrapper.find('textarea').exists()).toBe(true)
      
      // Check for send button
      expect(wrapper.find('button').exists()).toBe(true)
    })

    it('should show empty state when no messages', () => {
      const wrapper = mountChatView()

      // Check for empty state text
      expect(wrapper.text()).toContain('开始一段新对话')
    })

    it('should render model selector', () => {
      const wrapper = mountChatView()

      // Check for model label
      expect(wrapper.text()).toContain('模型')
    })

    it('should render clear button', () => {
      const wrapper = mountChatView()

      // Check for clear button text
      expect(wrapper.text()).toContain('清空对话')
    })
  })

  describe('Message Sending', () => {
    it('should call sendMessage when form is submitted via Enter key', async () => {
      const wrapper = mountChatView()
      const chatStore = useChatStore()

      // Mock sendMessage
      const sendMessageSpy = vi.spyOn(chatStore, 'sendMessage').mockImplementation(async () => {
        // Do nothing - just track the call
      })

      // Type a message and press Enter
      const textarea = wrapper.find('textarea')
      await textarea.setValue('Hello, world!')
      await textarea.trigger('keydown', { key: 'Enter', shiftKey: false })
      await flushPromises()

      // Verify sendMessage was called with the content
      expect(sendMessageSpy).toHaveBeenCalledWith('Hello, world!')
    })

    it('should not send empty messages', async () => {
      const wrapper = mountChatView()
      const chatStore = useChatStore()

      const sendMessageSpy = vi.spyOn(chatStore, 'sendMessage')

      // Try to send with empty input
      const textarea = wrapper.find('textarea')
      await textarea.setValue('')
      await textarea.trigger('keydown', { key: 'Enter', shiftKey: false })
      await flushPromises()

      // sendMessage should not be called
      expect(sendMessageSpy).not.toHaveBeenCalled()
    })

    it('should not send on Shift+Enter (allows newline)', async () => {
      const wrapper = mountChatView()
      const chatStore = useChatStore()

      const sendMessageSpy = vi.spyOn(chatStore, 'sendMessage')

      // Type a message
      const textarea = wrapper.find('textarea')
      await textarea.setValue('Multiline test')

      // Press Shift+Enter
      await textarea.trigger('keydown', { key: 'Enter', shiftKey: true })
      await flushPromises()

      // Message should NOT be sent
      expect(sendMessageSpy).not.toHaveBeenCalled()
    })

    it('should not send whitespace-only messages', async () => {
      const wrapper = mountChatView()
      const chatStore = useChatStore()

      const sendMessageSpy = vi.spyOn(chatStore, 'sendMessage')

      // Try to send whitespace only
      const textarea = wrapper.find('textarea')
      await textarea.setValue('   ')
      await textarea.trigger('keydown', { key: 'Enter', shiftKey: false })
      await flushPromises()

      // sendMessage should not be called
      expect(sendMessageSpy).not.toHaveBeenCalled()
    })
  })

  describe('Clear Messages', () => {
    it('should clear all messages when clear button is clicked', async () => {
      const wrapper = mountChatView()
      const chatStore = useChatStore()

      // Add some messages first
      chatStore.addMessage('user', 'Hello')
      chatStore.addMessage('assistant', 'Hi there!')
      await flushPromises()

      expect(chatStore.messages.length).toBe(2)

      // Find and click clear button
      const buttons = wrapper.findAll('button')
      const clearButton = buttons.find(btn => btn.text().includes('清空对话'))
      if (clearButton) {
        await clearButton.trigger('click')
      }
      await flushPromises()

      // Messages should be cleared
      expect(chatStore.messages.length).toBe(0)
    })

    it('should show success toast after clearing', async () => {
      const { toast } = await import('@/composables/useToast')
      const wrapper = mountChatView()
      const chatStore = useChatStore()

      // Add a message
      chatStore.addMessage('user', 'Test')
      await flushPromises()

      // Click clear button
      const buttons = wrapper.findAll('button')
      const clearButton = buttons.find(btn => btn.text().includes('清空对话'))
      if (clearButton) {
        await clearButton.trigger('click')
      }
      await flushPromises()

      expect(toast.success).toHaveBeenCalledWith('对话已清空')
    })
  })

  describe('Message Display', () => {
    it('should display user messages', async () => {
      const wrapper = mountChatView()
      const chatStore = useChatStore()

      // Add a user message
      chatStore.addMessage('user', 'User message content')
      await flushPromises()

      // Re-render to see the message
      await wrapper.vm.$nextTick()

      // Check message is displayed
      expect(wrapper.text()).toContain('User message content')
    })

    it('should display assistant messages', async () => {
      const wrapper = mountChatView()
      const chatStore = useChatStore()

      // Add an assistant message
      chatStore.addMessage('assistant', 'Assistant response')
      await flushPromises()

      await wrapper.vm.$nextTick()

      // Check message is displayed
      expect(wrapper.text()).toContain('Assistant response')
    })

    it('should display messages in chronological order', async () => {
      const wrapper = mountChatView()
      const chatStore = useChatStore()

      // Add messages in order
      chatStore.addMessage('user', 'First message')
      chatStore.addMessage('assistant', 'Second message')
      chatStore.addMessage('user', 'Third message')
      await flushPromises()

      await wrapper.vm.$nextTick()

      const text = wrapper.text()
      const firstIndex = text.indexOf('First message')
      const secondIndex = text.indexOf('Second message')
      const thirdIndex = text.indexOf('Third message')

      // Messages should appear in order
      expect(firstIndex).toBeLessThan(secondIndex)
      expect(secondIndex).toBeLessThan(thirdIndex)
    })
  })

  describe('Model Selection', () => {
    it('should show model info toast when model is changed', async () => {
      const { toast } = await import('@/composables/useToast')
      const wrapper = mountChatView()

      // Manually trigger the handler to simulate UI interaction
      const vm = wrapper.vm as unknown as { handleModelChange: (model: string) => void }
      vm.handleModelChange('grok-3-mini')

      expect(toast.info).toHaveBeenCalledWith('已切换到模型: grok-3-mini')
    })
  })
})
