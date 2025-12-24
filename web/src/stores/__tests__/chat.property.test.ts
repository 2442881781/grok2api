/**
 * Property Test: Chat History Accumulation
 * Feature: vue-web-frontend, Property 6: Chat History Accumulation
 * Validates: Requirements 5.4
 *
 * For any sequence of sent messages in a chat session, the conversation
 * history SHALL contain all messages in chronological order until
 * explicitly cleared.
 */

import { describe, it, expect } from 'vitest'
import fc from 'fast-check'
import { createPinia, setActivePinia } from 'pinia'
import { useChatStore } from '../chat'

describe('Property 6: Chat History Accumulation', () => {
  /**
   * Property: For any sequence of messages added to the chat,
   * all messages should be present in chronological order
   */
  it('should accumulate all messages in chronological order', () => {
    fc.assert(
      fc.property(
        // Generate array of message objects with role and content
        fc.array(
          fc.record({
            role: fc.constantFrom('user', 'assistant') as fc.Arbitrary<'user' | 'assistant'>,
            content: fc.string({ minLength: 1, maxLength: 500 }).filter(s => s.trim().length > 0)
          }),
          { minLength: 1, maxLength: 20 }
        ),
        (messageInputs) => {
          // Create fresh pinia for each test iteration
          setActivePinia(createPinia())
          const store = useChatStore()

          // Add all messages
          messageInputs.forEach(input => {
            store.addMessage(input.role, input.content)
          })

          // Verify all messages are present
          expect(store.messages.length).toBe(messageInputs.length)

          // Verify messages are in chronological order (timestamps should be non-decreasing)
          for (let i = 1; i < store.messages.length; i++) {
            const currentMsg = store.messages[i]
            const prevMsg = store.messages[i - 1]
            if (currentMsg && prevMsg) {
              expect(currentMsg.timestamp).toBeGreaterThanOrEqual(prevMsg.timestamp)
            }
          }

          // Verify content matches
          for (let i = 0; i < messageInputs.length; i++) {
            const storeMsg = store.messages[i]
            const inputMsg = messageInputs[i]
            if (storeMsg && inputMsg) {
              expect(storeMsg.role).toBe(inputMsg.role)
              expect(storeMsg.content).toBe(inputMsg.content)
            }
          }

          // Verify hasMessages getter
          expect(store.hasMessages).toBe(true)

          return true
        }
      ),
      { numRuns: 100 }
    )
  })

  /**
   * Property: Clearing messages should remove all messages
   */
  it('should clear all messages when clearMessages is called', () => {
    fc.assert(
      fc.property(
        fc.array(
          fc.record({
            role: fc.constantFrom('user', 'assistant') as fc.Arbitrary<'user' | 'assistant'>,
            content: fc.string({ minLength: 1, maxLength: 200 }).filter(s => s.trim().length > 0)
          }),
          { minLength: 1, maxLength: 10 }
        ),
        (messageInputs) => {
          // Create fresh pinia for each test iteration
          setActivePinia(createPinia())
          const store = useChatStore()

          // Add messages
          messageInputs.forEach(input => {
            store.addMessage(input.role, input.content)
          })

          // Verify messages were added
          expect(store.messages.length).toBe(messageInputs.length)
          expect(store.hasMessages).toBe(true)

          // Clear messages
          store.clearMessages()

          // Verify all messages are cleared
          expect(store.messages.length).toBe(0)
          expect(store.hasMessages).toBe(false)

          return true
        }
      ),
      { numRuns: 100 }
    )
  })

  /**
   * Property: Message count should equal number of added messages
   */
  it('should maintain correct message count after additions', () => {
    fc.assert(
      fc.property(
        fc.integer({ min: 1, max: 50 }),
        (count) => {
          // Create fresh pinia for each test iteration
          setActivePinia(createPinia())
          const store = useChatStore()

          // Add specified number of messages
          for (let i = 0; i < count; i++) {
            const role = i % 2 === 0 ? 'user' : 'assistant'
            store.addMessage(role as 'user' | 'assistant', `Message ${i}`)
          }

          // Verify count matches
          expect(store.messages.length).toBe(count)

          return true
        }
      ),
      { numRuns: 100 }
    )
  })

  /**
   * Property: Each message should have a valid timestamp
   */
  it('should assign valid timestamps to all messages', () => {
    fc.assert(
      fc.property(
        fc.array(
          fc.string({ minLength: 1, maxLength: 100 }).filter(s => s.trim().length > 0),
          { minLength: 1, maxLength: 15 }
        ),
        (contents) => {
          // Create fresh pinia for each test iteration
          setActivePinia(createPinia())
          const store = useChatStore()
          const beforeTime = Date.now()

          // Add messages
          contents.forEach((content, i) => {
            const role = i % 2 === 0 ? 'user' : 'assistant'
            store.addMessage(role as 'user' | 'assistant', content)
          })

          const afterTime = Date.now()

          // Verify all timestamps are within valid range
          for (const message of store.messages) {
            expect(message.timestamp).toBeGreaterThanOrEqual(beforeTime)
            expect(message.timestamp).toBeLessThanOrEqual(afterTime)
          }

          return true
        }
      ),
      { numRuns: 100 }
    )
  })
})
