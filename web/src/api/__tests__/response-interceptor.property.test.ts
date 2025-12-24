/**
 * Property Test: Unauthorized Response Handling
 * Feature: vue-web-frontend, Property 4: Unauthorized Response Handling
 * Validates: Requirements 2.5, 7.3
 * 
 * For any API response with status code 401, the response interceptor
 * SHALL clear the auth store token and trigger navigation to the login page.
 */

import { describe, it, expect, beforeEach, afterEach } from 'vitest'
import fc from 'fast-check'
import api, { setStoredToken, clearStoredToken, getStoredToken, setNavigateToLogin } from '../index'
import { AxiosError, type AxiosResponse } from 'axios'

describe('Property 4: Unauthorized Response Handling', () => {
  let navigateCalled: boolean
  let mockNavigate: () => void

  beforeEach(() => {
    navigateCalled = false
    mockNavigate = () => { navigateCalled = true }
    setNavigateToLogin(mockNavigate)
    clearStoredToken()
  })

  afterEach(() => {
    clearStoredToken()
  })

  /**
   * Property: For any 401 response, token should be cleared and navigation triggered
   */
  it('should clear token and navigate on 401 response', async () => {
    await fc.assert(
      fc.asyncProperty(
        fc.string({ minLength: 1, maxLength: 100 }).filter(s => s.trim().length > 0),
        async (token) => {
          // Reset state
          navigateCalled = false
          setStoredToken(token)
          expect(getStoredToken()).toBe(token)

          // Get the response interceptor (error handler)
          const interceptors = (api.interceptors.response as any).handlers
          const responseInterceptor = interceptors.find((h: any) => h !== null)

          if (responseInterceptor && responseInterceptor.rejected) {
            // Create a 401 error
            const error = new AxiosError('Unauthorized', '401', undefined, undefined, {
              status: 401,
              statusText: 'Unauthorized',
              headers: {},
              config: {} as any,
              data: {}
            } as AxiosResponse)

            // Apply the interceptor (it returns a rejected promise)
            try {
              await responseInterceptor.rejected(error)
            } catch {
              // Expected to throw
            }

            // Verify token is cleared
            expect(getStoredToken()).toBeNull()
            // Verify navigation was triggered
            expect(navigateCalled).toBe(true)
          }

          return true
        }
      ),
      { numRuns: 20 }
    )
  })

  /**
   * Property: Non-401 errors should not clear token or navigate
   */
  it('should not clear token for non-401 errors', async () => {
    await fc.assert(
      fc.asyncProperty(
        fc.string({ minLength: 1, maxLength: 100 }).filter(s => s.trim().length > 0),
        fc.integer({ min: 400, max: 599 }).filter(code => code !== 401),
        async (token, statusCode) => {
          // Reset state
          navigateCalled = false
          setStoredToken(token)
          expect(getStoredToken()).toBe(token)

          // Get the response interceptor
          const interceptors = (api.interceptors.response as any).handlers
          const responseInterceptor = interceptors.find((h: any) => h !== null)

          if (responseInterceptor && responseInterceptor.rejected) {
            // Create a non-401 error
            const error = new AxiosError('Error', String(statusCode), undefined, undefined, {
              status: statusCode,
              statusText: 'Error',
              headers: {},
              config: {} as any,
              data: {}
            } as AxiosResponse)

            // Apply the interceptor
            try {
              await responseInterceptor.rejected(error)
            } catch {
              // Expected to throw
            }

            // Token should NOT be cleared for non-401 errors
            expect(getStoredToken()).toBe(token)
            // Navigation should NOT be triggered
            expect(navigateCalled).toBe(false)
          }

          return true
        }
      ),
      { numRuns: 20 }
    )
  })
})
