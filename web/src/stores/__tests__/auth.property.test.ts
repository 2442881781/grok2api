/**
 * Property Test: Session Persistence Round Trip
 * Feature: vue-web-frontend, Property 2: Session Persistence Round Trip
 * Validates: Requirements 2.6
 *
 * For any valid session token, storing it via the auth store and then
 * reloading the page SHALL recover the same token from localStorage
 * and maintain the authenticated state.
 */

import { describe, it, expect, beforeEach, afterEach } from 'vitest'
import fc from 'fast-check'
import { createPinia, setActivePinia } from 'pinia'
import { useAuthStore } from '../auth'

const STORAGE_KEY = 'adminToken'

describe('Property 2: Session Persistence Round Trip', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  afterEach(() => {
    localStorage.clear()
  })

  /**
   * Property: For any non-empty token string, storing it via setToken
   * and creating a new store instance should recover the same token
   */
  it('should persist and recover session token for any valid token', () => {
    fc.assert(
      fc.property(
        // Generate non-empty strings as tokens
        fc.string({ minLength: 1, maxLength: 500 }).filter(s => s.trim().length > 0),
        (token) => {
          // Create first store instance and set token
          setActivePinia(createPinia())
          const store1 = useAuthStore()

          // Store the token
          store1.setToken(token)

          // Verify token is stored in store
          expect(store1.token).toBe(token)
          expect(store1.isAuthenticated).toBe(true)

          // Verify token is persisted to localStorage
          expect(localStorage.getItem(STORAGE_KEY)).toBe(token)

          // Simulate page reload by creating new Pinia and store instance
          setActivePinia(createPinia())
          const store2 = useAuthStore()

          // Token should be recovered from localStorage
          expect(store2.token).toBe(token)
          expect(store2.isAuthenticated).toBe(true)

          return true
        }
      ),
      { numRuns: 100 }
    )
  })

  /**
   * Property: Logout should clear token from both store and localStorage
   */
  it('should clear token on logout and not recover after reload', () => {
    fc.assert(
      fc.property(
        fc.string({ minLength: 1, maxLength: 200 }).filter(s => s.trim().length > 0),
        (token) => {
          // Create store and set token
          setActivePinia(createPinia())
          const store1 = useAuthStore()
          store1.setToken(token)

          // Verify token is set
          expect(store1.token).toBe(token)
          expect(store1.isAuthenticated).toBe(true)

          // Logout
          store1.logout()

          // Verify token is cleared
          expect(store1.token).toBeNull()
          expect(store1.isAuthenticated).toBe(false)
          expect(localStorage.getItem(STORAGE_KEY)).toBeNull()

          // Simulate page reload
          setActivePinia(createPinia())
          const store2 = useAuthStore()

          // Token should not be recovered
          expect(store2.token).toBeNull()
          expect(store2.isAuthenticated).toBe(false)

          return true
        }
      ),
      { numRuns: 100 }
    )
  })

  /**
   * Property: isAuthenticated should be true iff token is non-null
   */
  it('should maintain isAuthenticated consistency with token state', () => {
    fc.assert(
      fc.property(
        fc.option(
          fc.string({ minLength: 1, maxLength: 200 }).filter(s => s.trim().length > 0),
          { nil: null }
        ),
        (tokenOrNull) => {
          setActivePinia(createPinia())
          const store = useAuthStore()

          store.setToken(tokenOrNull)

          // isAuthenticated should be true iff token is non-null
          expect(store.isAuthenticated).toBe(tokenOrNull !== null)

          return true
        }
      ),
      { numRuns: 100 }
    )
  })
})
