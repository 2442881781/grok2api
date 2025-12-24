/**
 * Property Test: Request Authorization Header Injection
 * Feature: vue-web-frontend, Property 3: Request Authorization Header Injection
 * Validates: Requirements 1.6, 7.2
 * 
 * For any authenticated API request (when token exists in storage),
 * the request interceptor SHALL add an Authorization header with the format `Bearer {token}`.
 */

import { describe, it, expect, beforeEach, afterEach } from 'vitest'
import fc from 'fast-check'
import api, { setStoredToken, clearStoredToken, getStoredToken } from '../index'

describe('Property 3: Request Authorization Header Injection', () => {
  beforeEach(() => {
    clearStoredToken()
  })

  afterEach(() => {
    clearStoredToken()
  })

  /**
   * Property: For any non-empty token string stored in localStorage,
   * the request interceptor should add Authorization header with format "Bearer {token}"
   */
  it('should inject Authorization header for any valid token', () => {
    fc.assert(
      fc.property(
        // Generate non-empty strings as tokens
        fc.string({ minLength: 1, maxLength: 500 }).filter(s => s.trim().length > 0),
        (token) => {
          // Store the token
          setStoredToken(token)
          
          // Verify token is stored
          expect(getStoredToken()).toBe(token)
          
          // Create a mock request config
          const config = {
            headers: {} as Record<string, string>,
            url: '/test',
            method: 'get' as const
          }
          
          // Get the request interceptor (first one added)
          const interceptors = (api.interceptors.request as any).handlers
          const requestInterceptor = interceptors.find((h: any) => h !== null)
          
          if (requestInterceptor && requestInterceptor.fulfilled) {
            // Apply the interceptor
            const result = requestInterceptor.fulfilled(config)
            
            // Verify Authorization header is set correctly
            expect(result.headers.Authorization).toBe(`Bearer ${token}`)
          }
          
          return true
        }
      ),
      { numRuns: 20 }
    )
  })

  /**
   * Property: When no token is stored, no Authorization header should be added
   */
  it('should not inject Authorization header when no token exists', () => {
    // Ensure no token is stored
    clearStoredToken()
    expect(getStoredToken()).toBeNull()
    
    // Create a mock request config
    const config = {
      headers: {} as Record<string, string>,
      url: '/test',
      method: 'get' as const
    }
    
    // Get the request interceptor
    const interceptors = (api.interceptors.request as any).handlers
    const requestInterceptor = interceptors.find((h: any) => h !== null)
    
    if (requestInterceptor && requestInterceptor.fulfilled) {
      // Apply the interceptor
      const result = requestInterceptor.fulfilled(config)
      
      // Verify no Authorization header is set
      expect(result.headers.Authorization).toBeUndefined()
    }
  })

  /**
   * Property: Authorization header format is always "Bearer {token}"
   */
  it('should always use Bearer token format', () => {
    fc.assert(
      fc.property(
        fc.string({ minLength: 1, maxLength: 200 }).filter(s => s.trim().length > 0),
        (token) => {
          setStoredToken(token)
          
          const config = {
            headers: {} as Record<string, string>,
            url: '/api/test',
            method: 'post' as const
          }
          
          const interceptors = (api.interceptors.request as any).handlers
          const requestInterceptor = interceptors.find((h: any) => h !== null)
          
          if (requestInterceptor && requestInterceptor.fulfilled) {
            const result = requestInterceptor.fulfilled(config)
            
            // Verify format starts with "Bearer "
            expect(result.headers.Authorization).toMatch(/^Bearer .+$/)
            // Verify the token part matches exactly
            expect(result.headers.Authorization.substring(7)).toBe(token)
          }
          
          return true
        }
      ),
      { numRuns: 20 }
    )
  })
})
