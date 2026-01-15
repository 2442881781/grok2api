/**
 * Property Test: Missing Config Hides OAuth Option
 * Feature: gemini-oauth-credential, Property 13: Missing Config Hides OAuth Option
 * Validates: Requirements 6.3
 *
 * For any system state where OAuth client_id or client_secret is not configured,
 * the OAuth login option SHALL not be available in the UI.
 *
 * This test validates the logic that determines whether OAuth options should be shown
 * based on the configuration state.
 */

import { describe, it, expect } from 'vitest'
import fc from 'fast-check'

/**
 * Simulates the OAuth configuration check logic from the backend
 * Returns true if OAuth is properly configured
 */
function isOAuthConfigured(config: {
  clientId?: string | null
  clientSecret?: string | null
  redirectUri?: string | null
}): boolean {
  // OAuth is configured only if both client_id and client_secret are present and non-empty
  const hasClientId = config.clientId !== undefined && config.clientId !== null && config.clientId.trim() !== ''
  const hasClientSecret = config.clientSecret !== undefined && config.clientSecret !== null && config.clientSecret.trim() !== ''
  
  return hasClientId && hasClientSecret
}

/**
 * Simulates the frontend logic for generating Gemini mode options
 * Based on AddCredentialModal.vue geminiModeOptions computed property
 */
function getGeminiModeOptions(oauthConfigured: boolean): Array<{ value: string; label: string }> {
  const options: Array<{ value: string; label: string }> = [
    { value: 'keys', label: 'API Key' }
  ]
  
  // Only show OAuth option when OAuth is configured
  if (oauthConfigured) {
    options.push({ value: 'oauth', label: 'OAuth 登录' })
  }
  
  return options
}

/**
 * Checks if OAuth option is available in the mode options
 */
function hasOAuthOption(options: Array<{ value: string; label: string }>): boolean {
  return options.some(opt => opt.value === 'oauth')
}

describe('Property 13: Missing Config Hides OAuth Option', () => {
  /**
   * Property: When OAuth is not configured (missing client_id), OAuth option should be hidden
   */
  it('should hide OAuth option when client_id is missing', () => {
    fc.assert(
      fc.property(
        // Generate various missing client_id scenarios
        fc.oneof(
          fc.constant(undefined),
          fc.constant(null),
          fc.constant(''),
          fc.constant('   '), // whitespace only
          fc.constant('\t\n') // tabs and newlines
        ),
        // Generate any client_secret (even valid ones)
        fc.option(fc.string({ minLength: 1, maxLength: 100 }), { nil: undefined }),
        (clientId, clientSecret) => {
          const config = {
            clientId: clientId as string | null | undefined,
            clientSecret: clientSecret ?? undefined,
            redirectUri: 'http://localhost:8001/api/oauth/gemini/callback'
          }
          
          const configured = isOAuthConfigured(config)
          const options = getGeminiModeOptions(configured)
          
          // OAuth should NOT be configured when client_id is missing
          expect(configured).toBe(false)
          // OAuth option should NOT be available
          expect(hasOAuthOption(options)).toBe(false)
          
          return !configured && !hasOAuthOption(options)
        }
      ),
      { numRuns: 100 }
    )
  })

  /**
   * Property: When OAuth is not configured (missing client_secret), OAuth option should be hidden
   */
  it('should hide OAuth option when client_secret is missing', () => {
    fc.assert(
      fc.property(
        // Generate any client_id (even valid ones)
        fc.option(fc.string({ minLength: 1, maxLength: 100 }), { nil: undefined }),
        // Generate various missing client_secret scenarios
        fc.oneof(
          fc.constant(undefined),
          fc.constant(null),
          fc.constant(''),
          fc.constant('   '),
          fc.constant('\t\n')
        ),
        (clientId, clientSecret) => {
          const config = {
            clientId: clientId ?? undefined,
            clientSecret: clientSecret as string | null | undefined,
            redirectUri: 'http://localhost:8001/api/oauth/gemini/callback'
          }
          
          const configured = isOAuthConfigured(config)
          const options = getGeminiModeOptions(configured)
          
          // OAuth should NOT be configured when client_secret is missing
          expect(configured).toBe(false)
          // OAuth option should NOT be available
          expect(hasOAuthOption(options)).toBe(false)
          
          return !configured && !hasOAuthOption(options)
        }
      ),
      { numRuns: 100 }
    )
  })

  /**
   * Property: When both client_id and client_secret are missing, OAuth option should be hidden
   */
  it('should hide OAuth option when both client_id and client_secret are missing', () => {
    fc.assert(
      fc.property(
        // Generate various missing value combinations
        fc.oneof(
          fc.constant(undefined),
          fc.constant(null),
          fc.constant(''),
          fc.constant('   ')
        ),
        fc.oneof(
          fc.constant(undefined),
          fc.constant(null),
          fc.constant(''),
          fc.constant('   ')
        ),
        (clientId, clientSecret) => {
          const config = {
            clientId: clientId as string | null | undefined,
            clientSecret: clientSecret as string | null | undefined,
            redirectUri: undefined
          }
          
          const configured = isOAuthConfigured(config)
          const options = getGeminiModeOptions(configured)
          
          expect(configured).toBe(false)
          expect(hasOAuthOption(options)).toBe(false)
          
          return !configured && !hasOAuthOption(options)
        }
      ),
      { numRuns: 100 }
    )
  })

  /**
   * Property: When OAuth is properly configured, OAuth option should be available
   */
  it('should show OAuth option when both client_id and client_secret are configured', () => {
    fc.assert(
      fc.property(
        // Generate valid non-empty client_id
        fc.string({ minLength: 1, maxLength: 100 }).filter(s => s.trim().length > 0),
        // Generate valid non-empty client_secret
        fc.string({ minLength: 1, maxLength: 100 }).filter(s => s.trim().length > 0),
        // Generate optional redirect_uri
        fc.option(fc.webUrl(), { nil: undefined }),
        (clientId, clientSecret, redirectUri) => {
          const config = {
            clientId,
            clientSecret,
            redirectUri: redirectUri ?? undefined
          }
          
          const configured = isOAuthConfigured(config)
          const options = getGeminiModeOptions(configured)
          
          // OAuth should be configured
          expect(configured).toBe(true)
          // OAuth option should be available
          expect(hasOAuthOption(options)).toBe(true)
          
          return configured && hasOAuthOption(options)
        }
      ),
      { numRuns: 100 }
    )
  })

  /**
   * Property: API Key option should always be available regardless of OAuth config
   */
  it('should always show API Key option regardless of OAuth configuration', () => {
    fc.assert(
      fc.property(
        // Generate any configuration state
        fc.boolean(),
        (oauthConfigured) => {
          const options = getGeminiModeOptions(oauthConfigured)
          
          // API Key option should always be present
          const hasApiKeyOption = options.some(opt => opt.value === 'keys')
          expect(hasApiKeyOption).toBe(true)
          
          return hasApiKeyOption
        }
      ),
      { numRuns: 100 }
    )
  })

  /**
   * Property: OAuth visibility is deterministic based on configuration
   * Same configuration should always produce the same visibility result
   */
  it('should produce deterministic OAuth visibility for same configuration', () => {
    fc.assert(
      fc.property(
        // Generate any configuration
        fc.record({
          clientId: fc.option(fc.string(), { nil: undefined }),
          clientSecret: fc.option(fc.string(), { nil: undefined }),
          redirectUri: fc.option(fc.string(), { nil: undefined })
        }),
        (config) => {
          // Check configuration twice
          const configured1 = isOAuthConfigured(config)
          const configured2 = isOAuthConfigured(config)
          
          const options1 = getGeminiModeOptions(configured1)
          const options2 = getGeminiModeOptions(configured2)
          
          // Results should be identical
          expect(configured1).toBe(configured2)
          expect(hasOAuthOption(options1)).toBe(hasOAuthOption(options2))
          
          return configured1 === configured2 && hasOAuthOption(options1) === hasOAuthOption(options2)
        }
      ),
      { numRuns: 100 }
    )
  })

  /**
   * Property: Number of options is correct based on OAuth configuration
   */
  it('should have correct number of options based on OAuth configuration', () => {
    fc.assert(
      fc.property(
        fc.boolean(),
        (oauthConfigured) => {
          const options = getGeminiModeOptions(oauthConfigured)
          
          // Should have 1 option (API Key) when not configured, 2 options when configured
          const expectedCount = oauthConfigured ? 2 : 1
          expect(options.length).toBe(expectedCount)
          
          return options.length === expectedCount
        }
      ),
      { numRuns: 100 }
    )
  })
})
